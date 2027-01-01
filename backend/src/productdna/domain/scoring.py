"""Coherencia visual de un manifiesto fijo, con medidas ya segmentadas."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from math import dist, fsum, isclose, isfinite, log
from statistics import median
from typing import Literal

type Point = tuple[float, float]
type Lab = tuple[float, float, float]
type Value = float | tuple[float, ...]
type State = Literal["completed", "partial", "insufficient_evidence"]


@dataclass(frozen=True)
class Geometry:
    size: Point
    center: Point
    margins: tuple[float, float, float, float]


@dataclass(frozen=True)
class Measurement:
    product_id: str
    width_px: int
    height_px: int
    box_px: tuple[int, int, int, int]
    background: Lab
    uniformity: float

    @property
    def geometry(self) -> Geometry:
        x0, y0, x1, y1 = self.box_px
        w, h = self.width_px, self.height_px
        return Geometry(
            ((x1 - x0) / w, (y1 - y0) / h),
            ((x0 + x1) / (2 * w), (y0 + y1) / (2 * h)),
            (x0 / w, y0 / h, (w - x1) / w, (h - y1) / h),
        )

    def rejection(self) -> str | None:
        x0, y0, x1, y1 = self.box_px
        if not (
            all(
                isfinite(v)
                for v in (
                    self.width_px,
                    self.height_px,
                    *self.box_px,
                    *self.background,
                    self.uniformity,
                )
            )
            and 0 <= x0 < x1 <= self.width_px
            and 0 <= y0 < y1 <= self.height_px
            and self.uniformity >= 0
        ):
            return "invalid_measurement"
        return "complex_background" if self.uniformity > 15 else None


@dataclass(frozen=True)
class Exclusion:
    product_id: str
    reason: str


@dataclass(frozen=True)
class Finding:
    id: str
    product_id: str
    metric: str
    observed: Value
    reference: Value
    delta: Value
    severity: Literal["warning", "high"]
    weighted_loss: float


@dataclass(frozen=True)
class Report:
    state: State
    selected: int
    valid: int
    coverage: float
    exclusions: tuple[Exclusion, ...]
    limitations: tuple[str, ...]
    score: float | None
    dimensions: dict[str, float]
    scale_mad: float | None
    findings: tuple[Finding, ...]
    method_version: str = "visual-v0.1"

    @property
    def excluded_by_reason(self) -> dict[str, int]:
        return dict(Counter(e.reason for e in self.exclusions))


def display_score(value: float) -> int:
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


# Peso y distancia que agota la puntuación individual.
RULES = {
    "scale": (25, 0.15),
    "alignment": (20, 0.10),
    "uniformity": (15, 12),
    "margin": (15, 0.08),
    "color": (10, 10),
    "ratio": (10, 0.15),
    "resolution": (5, 1),
}


def _values(photo: Measurement) -> dict[str, Value]:
    geometry = photo.geometry
    return {
        "scale": max(geometry.size),
        "alignment": geometry.center,
        "uniformity": photo.uniformity,
        "margin": min(geometry.margins),
        "color": photo.background,
        "ratio": photo.width_px / photo.height_px,
        "resolution": max(photo.width_px, photo.height_px),
    }


def _reference(metric: str, values: list[Value]) -> Value:
    if metric == "uniformity":
        return 0
    if metric == "resolution":
        return 1200
    if isinstance(values[0], tuple):
        components = zip(*(v for v in values if isinstance(v, tuple)), strict=True)
        return tuple(median(column) for column in components)
    return median(v for v in values if not isinstance(v, tuple))


def _difference(metric: str, value: Value, reference: Value) -> tuple[Value, float]:
    if isinstance(value, tuple):
        assert isinstance(reference, tuple)
        delta = tuple(a - b for a, b in zip(value, reference, strict=True))
        return delta, dist(value, reference)
    assert not isinstance(reference, tuple)
    if metric == "ratio":
        distance = abs(log(value / reference))
    elif metric == "resolution":
        distance = max(0, 1 - value / reference)
    else:
        distance = abs(value - reference)
    return value - reference, distance


def _loss(distance: float, tolerance: float) -> float:
    fraction = distance / tolerance
    # La resta de coordenadas normalizadas puede dejar 0.10 en 0.09999999999999998.
    for boundary in (0.5, 1.0):
        if isclose(fraction, boundary, rel_tol=1e-14):
            return boundary
    return min(1.0, fraction)


def score(
    manifest: Iterable[Measurement | Exclusion],
    *,
    limitations: tuple[str, ...] = (),
    baseline: tuple[Measurement, ...] | None = None,
) -> Report:
    seen: set[str] = set()
    excluded: list[Exclusion] = []
    rows: dict[str, dict[str, Value]] = {}
    for item in manifest:
        if item.product_id in seen:
            raise ValueError("duplicate_product_id")
        seen.add(item.product_id)
        if isinstance(item, Exclusion):
            excluded.append(item)
        elif reason := item.rejection():
            excluded.append(Exclusion(item.product_id, reason))
        else:
            rows[item.product_id] = _values(item)

    selected, valid = len(seen), len(rows)
    coverage = valid / selected if selected else 0
    exclusions = tuple(sorted(excluded, key=lambda e: e.product_id))
    references = list(rows.values())
    if baseline is not None:
        baseline_ids = {p.product_id for p in baseline}
        if baseline_ids & seen or len(baseline_ids) != len(baseline):
            raise ValueError("overlapping_baseline")
        references = [_values(p) for p in baseline if not p.rejection()]
    if valid < 8 or coverage < 0.5 or len(references) < 8:
        return Report(
            "insufficient_evidence",
            selected,
            valid,
            coverage,
            exclusions,
            limitations,
            None,
            {},
            None,
            (),
        )

    dimensions: dict[str, float] = {}
    findings: list[Finding] = []
    scale_mad = None
    for metric, (weight, tolerance) in RULES.items():
        reference = _reference(metric, [row[metric] for row in references])
        distances = []
        points = []
        for product_id, row in rows.items():
            value = row[metric]
            delta, distance = _difference(metric, value, reference)
            distances.append(distance)
            loss = _loss(distance, tolerance)
            points.append(100 * (1 - loss))
            if loss >= 0.5:
                findings.append(
                    Finding(
                        f"{product_id}:{metric}",
                        product_id,
                        metric,
                        value,
                        reference,
                        delta,
                        "high" if loss == 1 else "warning",
                        weight * loss,
                    )
                )
        if metric == "scale":
            scale_mad = median(distances)
        dimensions[metric] = fsum(points) / valid

    total = fsum(dimensions[key] * weight for key, (weight, _) in RULES.items()) / 100
    findings.sort(key=lambda f: (-f.weighted_loss, f.id))
    return Report(
        "partial" if limitations else "completed",
        selected,
        valid,
        coverage,
        exclusions,
        limitations,
        total,
        dimensions,
        scale_mad,
        tuple(findings),
    )
