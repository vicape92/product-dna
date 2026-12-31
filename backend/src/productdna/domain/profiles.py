"""Reglas de encuadre por categoría y vista. No cambian el índice visual."""

from collections.abc import Sequence
from dataclasses import dataclass
from math import dist
from statistics import median

from .scoring import Exclusion, Measurement


@dataclass(frozen=True)
class FrameExclusion(Exclusion):
    width_px: int
    height_px: int


@dataclass(frozen=True)
class Photo:
    id: str
    product_id: str
    role: str
    result: Measurement | Exclusion
    inferred: bool = False

    @property
    def edge(self) -> bool:
        return (
            isinstance(self.result, Exclusion) and self.result.reason == "edge_contact"
        )

    def signals(self) -> dict[str, float]:
        r = self.result
        if not isinstance(r, (Measurement, FrameExclusion)):
            return {}
        values: dict[str, float] = {
            "resolution": max(r.width_px, r.height_px),
            "ratio": r.width_px / r.height_px,
        }
        if self.edge or isinstance(r, Measurement):
            values["edge_frequency"] = float(self.edge)
        if isinstance(r, Measurement) and self.role == "full":
            g = r.geometry
            values.update(
                scale=max(g.size),
                alignment=dist(g.center, (0.5, 0.5)),
                margin=min(g.margins),
            )
        return values


@dataclass(frozen=True)
class Rule:
    id: str
    reference: float
    tolerance: float


@dataclass(frozen=True)
class Profile:
    role: str
    support: int
    sample_ids: tuple[str, ...]
    rules: tuple[Rule, ...]


@dataclass(frozen=True)
class Check:
    id: str
    observed: float
    delta: float
    passed: bool


@dataclass(frozen=True)
class Assessment:
    status: str
    reason: str
    checks: tuple[Check, ...] = ()


def calibrate(rows: Sequence[Photo]) -> list[Profile]:
    profiles = []
    for role in ("full", "detail", "model"):
        unique: dict[str, Photo] = {}
        for row in sorted(rows, key=lambda r: (r.product_id, r.id)):
            if row.role == role and row.signals():
                unique.setdefault(row.product_id, row)
        pool = list(unique.values())
        if len(pool) < 8:
            continue
        n = min(12, len(pool))
        sample = [pool[i * (len(pool) - 1) // (n - 1)] for i in range(n)]
        signals = [p.signals() for p in sample]
        rules = []
        floors = {
            "resolution": 120.0,
            "ratio": 0.05,
            "scale": 0.075,
            "alignment": 0.05,
            "margin": 0.04,
        }
        for key in ("edge_frequency", *floors):
            values = [s[key] for s in signals if key in s]
            if len(values) < 8:
                continue
            if key == "edge_frequency":
                ref = sum(values) / len(values)
                # Sólo tratar como habitual un patrón con al menos 75 % de apoyo.
                rules.append(Rule(key, ref, 0.25))
            else:
                center = median(values)
                mad = median(abs(v - center) for v in values)
                rules.append(Rule(key, center, max(floors[key], 3 * mad)))
        profiles.append(Profile(role, n, tuple(p.id for p in sample), tuple(rules)))
    return profiles


def evaluate(photo: Photo, profiles: Sequence[Profile]) -> Assessment:
    signals = photo.signals()
    if not signals:
        return Assessment("unavailable", "unavailable")
    if photo.role == "unknown":
        return Assessment("uncertain", "unknown_view")
    profile = next((p for p in profiles if p.role == photo.role), None)
    checks = []
    for rule in profile.rules if profile else ():
        if rule.id in signals:
            value = signals[rule.id]
            delta = value - rule.reference
            passed = (
                delta >= -rule.tolerance
                if rule.id == "resolution"
                else abs(delta) <= rule.tolerance
            )
            checks.append(Check(rule.id, value, delta, passed))
    evidence = tuple(checks)
    if photo.edge and photo.role == "full":
        return Assessment("uncertain", "possible_crop", evidence)
    if "edge_frequency" not in signals:
        return Assessment("uncertain", "ambiguous_mask", evidence)
    if not profile:
        return Assessment("insufficient_evidence", "insufficient_sample")
    if any(not c.passed and c.id != "edge_frequency" for c in checks):
        return Assessment("deviation", "outside_rules", evidence)
    edge = next((c for c in checks if c.id == "edge_frequency"), None)
    if edge is None or not edge.passed:
        return Assessment(
            "uncertain", "possible_crop" if photo.edge else "outside_rules", evidence
        )
    reason = (
        "expected_detail_crop"
        if photo.edge and photo.role == "detail"
        else "within_rules"
    )
    return Assessment("consistent", reason, evidence)
