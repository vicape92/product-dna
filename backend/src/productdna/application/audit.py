"""Caso de uso de la auditoría. El plan recibe identificadores, nunca imágenes."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from hashlib import sha256
from secrets import token_urlsafe
from time import monotonic
from typing import Protocol

from productdna.application.catalog import Group, Reader, sample
from productdna.application.jobs import Conflict, Data, Missing
from productdna.domain.scoring import Exclusion, Measurement, Point, score

type Result = Measurement | Exclusion
type Segmenter = Callable[[str, bytes], tuple[Result, bytes, list[Point]]]
type ReaderFactory = Callable[[str], Reader]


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


@dataclass
class Guard:
    reader: Reader
    check: Callable[[], None]

    def validate(self, url: str, *, image: bool = False) -> str:
        return self.reader.validate(url, image=image)

    def fetch(self, url: str, *, image: bool = False) -> bytes:
        self.check()
        return self.reader.fetch(url, image=image)


class Auditor:
    def __init__(
        self,
        store: Repository,
        factory: ReaderFactory,
        discover: Callable[[Reader, str], tuple[Group, ...]],
        segment: Segmenter,
        plan: Plan,
        clock: Callable[[], float] = monotonic,
    ):
        self.store = store
        self.factory = factory
        self.discover = discover
        self.segment = segment
        self.plan = plan
        self.clock = clock
        self.waiting: dict[str, Session] = {}

    def clean(self) -> None:
        for job in list(self.waiting):
            if self.store.current(job) not in ("awaiting_selection", "queued"):
                del self.waiting[job]

    def execute(self, task: Data) -> None:
        job = task["id"]
        revision = task["revision"]
        deadline = self.clock() + 180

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

        def run() -> None:
            nonlocal deadline
            if "group_id" in task:
                session = self.waiting.pop(job)
                reader = session.reader
                deadline = self.clock() + session.remaining
                group = next(
                    g for g in session.groups if g.group_id == task["group_id"]
                )
            else:
                reader = self.factory(task["url"])
                groups = self.discover(Guard(reader, check), task["url"])
                check()
                if len(groups) > 1:
                    self.waiting[job] = Session(reader, groups, deadline - self.clock())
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
                group = groups[0]
            items = {p.product_id: p for p in sample(group.items)}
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
            warnings = ["basic_fallback"] if assisted else []
            advance(
                "processing", {"counts": counts, "mode": "basic", "warnings": warnings}
            )

            def process(pid: str) -> tuple[Result, bytes, list[Point]]:
                if limits:
                    return Exclusion(pid, limits[0]), b"", []
                try:
                    check()
                    data = reader.fetch(items[pid].image_url, image=True)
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

            def measure(pid: str) -> None:
                result, jpeg, contour = process(pid)
                asset = None
                if isinstance(result, Measurement) and (reason := result.rejection()):
                    result = Exclusion(pid, reason)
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
                    mode="basic",
                    counts=counts,
                    measurements=measurements,
                    findings=findings,
                    excluded_by_reason=report.excluded_by_reason,
                    warnings=warnings,
                )
                advance(report.state, {}, payload)
                return tuple(f.id for f in report.findings)

            self.plan(tuple(items), measure, finish, assisted=assisted)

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
