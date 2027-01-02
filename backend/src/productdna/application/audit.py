"""Caso de uso de la auditoría. El plan recibe identificadores, nunca imágenes."""

from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from hashlib import sha256
from secrets import token_urlsafe
from time import monotonic
from typing import Protocol, runtime_checkable

from productdna.application.catalog import Group, Reader, gallery
from productdna.application.diagnostics import (
    Agent,
    Baseline,
    diagnose,
    learn,
    reference_ids,
)
from productdna.application.jobs import Conflict, Data, Missing
from productdna.domain.profiles import FrameExclusion, Photo
from productdna.domain.scoring import Exclusion, Measurement, Point, score

type Result = Measurement | Exclusion
type Segmenter = Callable[[str, bytes], tuple[Result, bytes, list[Point]]]
type ReaderFactory = Callable[[str], Reader]


@runtime_checkable
class VisualReviewer(Protocol):
    def classify(
        self, frames: dict[str, bytes], *, consent: bool
    ) -> dict[str, str]: ...


class Repository(Protocol):
    def current(self, job: str) -> str | None: ...
    def advance(
        self,
        job: str,
        revision: int,
        state: str,
        patch: Data,
        report: Data | None = None,
        asset: tuple[str, bytes] | None = None,
    ) -> Data: ...


class Plan(Protocol):
    def __call__(
        self,
        ids: tuple[str, ...],
        measure: Callable[[str], None],
        finish: Callable[[], tuple[str, ...]],
        *,
        assisted: bool = False,
    ) -> None: ...


@dataclass
class Session:
    reader: Reader
    groups: tuple[Group, ...]
    remaining: float
    warnings: list[str] = field(default_factory=list)


@dataclass
class Guard:
    reader: Reader
    check: Callable[[], None]
    renderer: Callable[[Reader, str, bytes], bytes] | None = None
    warnings: list[str] = field(default_factory=list)
    remaining: int = 3

    def validate(self, url: str, *, image: bool = False) -> str:
        return self.reader.validate(url, image=image)

    def fetch(self, url: str, *, image: bool = False) -> bytes:
        self.check()
        data = self.reader.fetch(url, image=image)
        if self.renderer and not image and b"<html" in data[:4096].lower():
            try:
                if self.remaining <= 0:
                    raise ValueError("render_unavailable")
                self.remaining -= 1
                return self.renderer(Guard(self.reader, self.check), url, data)
            except ValueError as exc:
                if str(exc) != "render_unavailable":
                    raise
                self.warnings.append("dynamic_unavailable")
                self.renderer = None
        return data


class Auditor:
    def __init__(
        self,
        store: Repository,
        factory: ReaderFactory,
        discover: Callable[[Reader, str], tuple[Group, ...]],
        segment: Segmenter,
        plan: Plan,
        clock: Callable[[], float] = monotonic,
        agent_factory: Callable[[], Agent | None] = lambda: None,
        extended: Callable[[Reader, str], tuple[Group, ...]] | None = None,
        enrich: Callable[[Reader, Group], Group] | None = None,
        renderer: Callable[[Reader, str, bytes], bytes] | None = None,
        on_event: Callable[[str, Data], None] | None = None,
    ):
        self.extended = extended or discover
        self.enrich = enrich
        self.renderer = renderer
        self.on_event = on_event
        self.store = store
        self.factory = factory
        self.discover = discover
        self.segment = segment
        self.plan = plan
        self.clock = clock
        self.agent_factory = agent_factory
        self.waiting: dict[str, Session] = {}

    def clean(self) -> None:
        for job in list(self.waiting):
            if self.store.current(job) not in ("awaiting_selection", "queued"):
                del self.waiting[job]

    def execute(self, task: Data) -> None:
        job = task["id"]
        revision = task["revision"]
        started = self.clock()
        deadline = started + 180

        def check() -> None:
            if self.store.current(job) not in ("discovering", "processing"):
                raise Conflict
            if self.clock() >= deadline:
                raise ValueError("budget_exhausted")

        def advance(
            state: str,
            patch: Data,
            report: Data | None = None,
            asset: tuple[str, bytes] | None = None,
        ) -> None:
            nonlocal revision
            revision = self.store.advance(job, revision, state, patch, report, asset)[
                "revision"
            ]
            if self.on_event and (
                state != "processing"
                or "phase" in patch
                or state in ("completed", "partial", "insufficient_evidence", "failed")
            ):
                fields: Data = {
                    "audit_id": job,
                    "state": state,
                    "elapsed_ms": round(max(0.0, (self.clock() - started) * 1000), 1),
                }
                if "phase" in patch:
                    fields["phase"] = patch["phase"]
                if "mode" in patch:
                    fields["mode"] = patch["mode"]
                if "warnings" in patch:
                    fields["warnings"] = list(patch["warnings"])
                if "error" in patch and isinstance(patch["error"], dict):
                    fields["error_code"] = patch["error"].get("code")
                if report is not None:
                    fields["counts"] = report.get("counts")
                    fields["excluded_by_reason"] = report.get("excluded_by_reason")
                self.on_event("audit_stage", fields)

        def run() -> None:
            nonlocal deadline
            flags = task.get("flags", {})
            extended = flags.get("extended", False)
            notices: list[str] = []
            if "group_id" in task:
                session = self.waiting.pop(job)
                reader = session.reader
                deadline = self.clock() + session.remaining
                notices = session.warnings
                by_id = {g.group_id: g for g in session.groups}
                groups = tuple(
                    by_id[g] for g in task.get("group_ids", [task["group_id"]])
                )
            else:
                reader = self.factory(task["url"])
                guard = Guard(
                    reader,
                    check,
                    self.renderer if flags.get("dynamic") else None,
                    notices,
                )
                discovery = self.extended if extended else self.discover
                groups = discovery(guard, task["url"])
                check()
                if len(groups) > 1:
                    self.waiting[job] = Session(
                        reader, groups, deadline - self.clock(), notices
                    )
                    advance(
                        "awaiting_selection",
                        {
                            "options": [
                                dict(
                                    group_id=g.group_id,
                                    title=g.title,
                                    count=len(g.items),
                                )
                                for g in groups
                            ]
                        },
                    )
                    return
            reports: list[Data] = []
            agent = self.agent_factory() if task["mode"] == "assisted" else None
            for group in groups:
                if extended and self.enrich and self.clock() < deadline:
                    advance(
                        "processing",
                        {
                            "phase": "discovering_views",
                            "category": group.title,
                            "counts": {},
                        },
                    )
                    try:
                        group = self.enrich(Guard(reader, check), group)
                    except ValueError as exc:
                        if str(exc) != "budget_exhausted":
                            raise
                reports.append(
                    analyze(reader, group, 30 // len(groups), agent, notices)
                )
            report = reports[0]
            if len(reports) > 1:
                report["additional_reports"] = reports[1:]
            state = report["state"]
            if any(r["state"] != state for r in reports):
                state = "partial"
            advance(
                state,
                {
                    "mode": report["mode"],
                    "warnings": report["warnings"],
                    "phase": "finished",
                },
                report,
            )

        def analyze(
            reader: Reader,
            group: Group,
            limit: int,
            agent: Agent | None,
            notices: list[str],
        ) -> Data:
            manifest = gallery(group.items, limit)
            ids = reference_ids([p.product_id for p, _, primary in manifest if primary])
            manifest.sort(key=lambda slot: slot[0].product_id not in ids)
            baseline: Baseline | None = None
            payload: Data = {}
            slots = {f"p{i}": entry for i, entry in enumerate(manifest, 1)}
            items = {p.product_id: p for p, _, primary in manifest if primary}
            consent = (
                task["mode"] == "assisted"
                and task.get("flags", {}).get("allow_external_images") is True
            )
            frames: dict[str, bytes] = {}
            photos: list[Photo] = []
            results: list[Result] = []
            measurements: list[Data] = []
            fingerprints: set[bytes] = set()
            limits: list[str] = []
            counts = dict(
                discovered=len(group.items),
                selected=len(items),
                processed=0,
                valid=0,
                excluded=0,
            )
            assisted = task["mode"] == "assisted"
            warnings = ["basic_fallback"] if assisted and not agent else []
            advance(
                "processing",
                {
                    "counts": counts,
                    "category": group.title,
                    "phase": "learning",
                    "mode": "basic",
                    "warnings": warnings,
                },
            )

            def process(pid: str, image_url: str) -> tuple[Result, bytes, list[Point]]:
                if limits:
                    return Exclusion(pid, limits[0]), b"", []
                try:
                    check()
                    data = reader.fetch(image_url, image=True)
                    check()
                except ValueError as exc:
                    code = str(exc)
                    if code in ("budget_exhausted", "access_denied", "robots_denied"):
                        limits.append(code)
                    elif code not in ("resource_timeout", "resource_too_large"):
                        code = "unavailable"
                    return Exclusion(pid, code), b"", []
                key = sha256(data).digest()
                if key in fingerprints:
                    return Exclusion(pid, "duplicate"), b"", []
                fingerprints.add(key)
                return self.segment(pid, data)

            def can_call() -> bool:
                if self.store.current(job) != "processing":
                    raise Conflict
                return self.clock() + 10 <= deadline and not limits

            def freeze() -> Baseline:
                advance("processing", {"phase": "calibrating"})
                return learn(photos, ids, agent, can_call)

            def measure(slot: str) -> None:
                nonlocal baseline
                product, view, primary = slots[slot]
                pid = product.product_id
                if pid not in ids and baseline is None:
                    baseline = freeze()
                    advance("processing", {"phase": "evaluating"})
                result, jpeg, contour = process(pid, view.image_url)
                asset = None
                if isinstance(result, Measurement) and (reason := result.rejection()):
                    result = Exclusion(pid, reason)
                role = view.role
                inferred = role == "unknown" and isinstance(result, Measurement)
                if inferred:
                    role = "full"
                if consent and pid not in ids and jpeg and role != "model":
                    frames[slot] = jpeg
                photos.append(Photo(slot, pid, role, result, inferred))
                counts.update(photos_processed=len(photos), photos_selected=len(slots))
                if not primary:
                    advance("processing", {"counts": counts})
                    return
                if role in ("detail", "model") and (
                    isinstance(result, Measurement)
                    or isinstance(result, FrameExclusion)
                ):
                    result = Exclusion(pid, role)
                if isinstance(result, Measurement):
                    x, y, right, bottom = result.geometry.margins
                    asset_id = token_urlsafe(16)
                    asset = (asset_id, jpeg)
                    measurements.append(
                        asdict(result)
                        | dict(
                            product_url=items[pid].product_url,
                            asset_id=asset_id,
                            box=[x, y, 1 - right, 1 - bottom],
                            contour=contour,
                        )
                    )
                results.append(result)
                counts.update(
                    processed=len(results),
                    valid=len(measurements),
                    excluded=len(results) - len(measurements),
                )
                advance("processing", {"counts": counts}, asset=asset)

            def finish() -> tuple[str, ...]:
                if [r.product_id for r in results] != list(items):
                    raise ValueError("invalid_manifest")

                nonlocal payload
                diagnostics = diagnose(
                    photos, agent, can_call, baseline=baseline or freeze()
                )
                hints: dict[str, str] = {}
                if consent and isinstance(agent, VisualReviewer) and can_call():
                    candidates = {
                        r["id"]: frames[r["id"]]
                        for r in diagnostics["photos"]
                        if r["id"] in frames
                        and (r["status"] == "uncertain" or r["inferred"])
                    }
                    hints = agent.classify(candidates, consent=consent)
                    for row in diagnostics["photos"]:
                        if row["id"] in hints:
                            row["visual_hint"] = hints[row["id"]]
                            diagnostics["assisted"] = True
                if assisted and not diagnostics["assisted"]:
                    warnings = ["basic_fallback"]
                elif diagnostics["review_unavailable"]:
                    warnings = ["review_unavailable"]
                else:
                    warnings = []
                if consent and not hints:
                    warnings.append("visual_review_unavailable")
                warnings.extend(notices)
                mode = "assisted" if diagnostics["assisted"] else "basic"
                report = score(results, limitations=tuple(limits))
                findings = [
                    asdict(f) | {"product_url": items[f.product_id].product_url}
                    for f in report.findings
                ]
                payload = asdict(report) | dict(
                    id=job,
                    category=group.title,
                    source=group.source,
                    created_at=task["created_at"],
                    mode=mode,
                    diagnostics=diagnostics,
                    counts=counts,
                    measurements=measurements,
                    findings=findings,
                    excluded_by_reason=report.excluded_by_reason,
                    warnings=warnings,
                )
                return tuple(f.id for f in report.findings)

            self.plan(tuple(slots), measure, finish, assisted=assisted)
            return payload

        try:
            run()
        except (Conflict, Missing):
            return
        except Exception as exc:
            code = str(exc) if isinstance(exc, ValueError) else ""
            if code not in (
                "access_denied",
                "unsupported_store",
                "budget_exhausted",
                "robots_denied",
                "resource_timeout",
            ):
                code = "audit_failed"
            try:
                advance("failed", {"error": {"code": code}})
            except (Conflict, Missing):
                pass
