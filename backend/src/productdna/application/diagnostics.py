"""Herramientas locales y decisiones acotadas del agente."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from productdna.domain.profiles import Photo, Profile, calibrate, evaluate
from productdna.domain.scoring import Exclusion, Measurement, score

from .catalog import reference_ids as reference_ids
from .jobs import Data


class Agent(Protocol):
    def ask(self, stage: Literal["synthesis", "review"], facts: Data) -> object: ...


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Priority(Decision):
    role: str
    rule_ids: list[str] = Field(min_length=1, max_length=6)


class Synthesis(Decision):
    rules: list[Priority] = Field(min_length=1, max_length=3)


class Review(Decision):
    id: str
    verdict: Literal["likely_detail", "possible_crop", "uncertain"]


class Reviews(Decision):
    reviews: list[Review] = Field(min_length=1, max_length=3)


def synthesize(agent: Agent, profiles: list[Data]) -> dict[str, list[str]]:
    facts = [
        dict(role=p["role"], support=p["support"], rules=list(p["rules"]))
        for p in profiles
    ]
    answer = Synthesis.model_validate(agent.ask("synthesis", {"profiles": facts}))
    allowed = {p["role"]: {r["id"] for r in p["rules"]} for p in profiles}
    priorities: dict[str, list[str]] = {}
    for proposal in answer.rules:
        ids = proposal.rule_ids
        if (
            proposal.role in priorities
            or len(set(ids)) != len(ids)
            or not set(ids) <= allowed.get(proposal.role, set())
        ):
            raise ValueError("unapproved_rule")
        priorities[proposal.role] = ids
    return priorities


def inspect_case(row: Photo, photos: list[Photo], assessment: Data) -> Data:
    return {
        "id": row.id,
        "role": row.role,
        "reason": assessment["reason"],
        "edge": row.edge,
        "other_roles": sorted(
            {
                p.role
                for p in photos
                if p.product_id == row.product_id and p.id != row.id
            }
        ),
        "failed_rules": [c["id"] for c in assessment["checks"] if not c["passed"]],
    }


@dataclass(frozen=True)
class Baseline:
    ids: frozenset[str]
    profiles: tuple[Profile, ...]
    priorities: tuple[tuple[str, tuple[str, ...]], ...]
    failed: bool


def learn(
    photos: list[Photo],
    ids: frozenset[str],
    agent: Agent | None,
    allowed: Callable[[], bool],
) -> Baseline:
    frozen = calibrate([p for p in photos if p.product_id in ids])
    profiles = [asdict(p) for p in frozen]
    priorities: dict[str, list[str]] = {}
    failed = False
    if agent and profiles and allowed():
        try:
            priorities = synthesize(agent, profiles)
        except (ValueError, OSError):
            failed = True
    return Baseline(
        ids, tuple(frozen), tuple((k, tuple(v)) for k, v in priorities.items()), failed
    )


def compliance(photos: list[Photo], ids: frozenset[str]) -> Data:
    primary: dict[str, Measurement | Exclusion] = {}
    for p in photos:
        primary.setdefault(
            p.product_id,
            p.result if p.role == "full" else Exclusion(p.product_id, p.role),
        )
    baseline = tuple(
        m for pid, m in primary.items() if pid in ids and isinstance(m, Measurement)
    )
    held = [m for pid, m in primary.items() if pid not in ids]
    report = score(held, baseline=baseline)
    return dict(
        valid=report.valid,
        selected=report.selected,
        coverage=report.coverage if held else None,
        score=report.score if len(baseline) * 2 >= len(ids) else None,
        reference_valid=len(baseline),
    )


def diagnose(
    photos: list[Photo],
    agent: Agent | None,
    allowed: Callable[[], bool],
    *,
    baseline: Baseline | None = None,
) -> Data:
    if baseline is None:
        ids = reference_ids([p.product_id for p in photos])
        baseline = learn(photos, ids, agent, allowed)
    frozen = baseline.profiles
    profiles = [asdict(p) for p in frozen]
    priorities = {k: list(v) for k, v in baseline.priorities}
    failed = baseline.failed
    for p in profiles:
        p["priorities"] = priorities.get(p["role"], [])
    rows: list[Data] = []
    cases: list[Data] = []
    for photo in photos:
        if photo.product_id in baseline.ids:
            rows.append(
                dict(
                    id=photo.id,
                    product_id=photo.product_id,
                    role=photo.role,
                    inferred=photo.inferred,
                    partition="reference",
                    status="reference",
                    reason="reference",
                    checks=[],
                )
            )
            continue
        assessment = asdict(evaluate(photo, frozen))
        rows.append(
            dict(
                id=photo.id,
                product_id=photo.product_id,
                role=photo.role,
                inferred=photo.inferred,
                partition="evaluation",
                **assessment,
            )
        )
        selected = priorities.get(photo.role, [])
        if selected:
            checks = {c["id"]: c["passed"] for c in assessment["checks"]}
            if not set(selected) <= checks.keys():
                status = "insufficient_evidence"
            elif assessment["status"] == "uncertain":
                status = "uncertain"
            elif all(checks[k] for k in selected):
                status = "consistent"
            else:
                status = "deviation"
            rows[-1]["policy_status"] = status
        if assessment["status"] == "uncertain":
            cases.append(inspect_case(photo, photos, assessment))
    verdicts: dict[str, str] = {}
    if agent and cases and allowed():
        try:
            cases.sort(
                key=lambda c: (
                    c["reason"] != "possible_crop",
                    not set(c["failed_rules"]).intersection(
                        priorities.get(c["role"], [])
                    ),
                )
            )
            offered = cases[:3]
            answer = Reviews.model_validate(agent.ask("review", {"cases": offered}))
            proposed: dict[str, str] = {r.id: r.verdict for r in answer.reviews}
            if len(proposed) != len(answer.reviews) or not proposed.keys() <= {
                c["id"] for c in offered
            }:
                raise ValueError("unapproved_case")
            verdicts = proposed
        except (ValueError, OSError):
            failed = True
    for row in rows:
        if row["id"] in verdicts:
            row["review"] = verdicts[row["id"]]
    return dict(
        version="views-v0.3",
        compliance=compliance(photos, baseline.ids),
        sampled=len(photos),
        profiles=profiles,
        photos=rows,
        assisted=bool(priorities or verdicts),
        review_unavailable=failed,
    )
