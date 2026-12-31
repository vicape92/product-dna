from dataclasses import replace
from math import inf, nan

import pytest

from productdna.domain.scoring import Exclusion, Measurement, display_score, score


def sample(n: int = 8) -> list[Measurement]:
    return [
        Measurement(f"p{i}", 1000, 1500, (200, 150, 800, 1350), (100, 0, 0), 0)
        for i in range(n)
    ]


def test_identical_geometry() -> None:
    report = score(sample())
    assert report.method_version == "visual-v0.1"
    assert report.score == 100
    assert len(report.dimensions) == 7
    assert set(report.dimensions.values()) == {100}
    assert report.scale_mad == 0
    assert not report.findings
    geometry = replace(sample()[0], box_px=(100, 150, 900, 1350)).geometry
    assert geometry.size == (0.8, 0.8)
    assert geometry.center == (0.5, 0.5)
    assert geometry.margins == (0.1,) * 4


def test_alignment_at_high_threshold() -> None:
    photos = sample()
    photos[0] = replace(photos[0], box_px=(300, 150, 900, 1350))
    report = score(photos)
    assert report.dimensions["alignment"] == 87.5
    assert report.score == 97.5
    assert display_score(report.score) == 98
    assert display_score(88.5) == 89
    (finding,) = report.findings
    assert finding.severity == "high"
    assert finding.metric == "alignment"
    assert score(photos[::-1]) == report


def test_scale_delta_and_order() -> None:
    photos = [replace(p, box_px=(300, 165, 700, 1335)) for p in sample()]
    for i in (0, 1):
        photos[i] = replace(photos[i], box_px=(300, 390, 700, 1110))
    report = score(photos)
    assert report.dimensions["scale"] == 75
    assert [f.product_id for f in report.findings] == ["p0", "p1", "p0", "p1"]
    first = report.findings[0]
    assert first.metric == "scale"
    assert first.delta == pytest.approx(-0.30)
    assert first.observed == 0.48
    assert first.reference == 0.78


@pytest.mark.parametrize(
    ("valid", "total", "expected"),
    [(0, 0, None), (7, 7, None), (8, 17, None), (8, 16, 100), (18, 24, 100)],
)
def test_coverage(valid: int, total: int, expected: int | None) -> None:
    rejected = [Exclusion(f"x{i}", "duplicate") for i in range(total - valid)]
    report = score([*sample(valid), *rejected])
    assert report.score == expected
    assert report.state == ("completed" if expected else "insufficient_evidence")
    assert report.coverage == (valid / total if total else 0)
    assert report.valid == valid
    assert report.selected == total
    assert report.excluded_by_reason.get("duplicate", 0) == total - valid


def test_invalid_and_partial() -> None:
    photos = sample(12)
    photos[0] = replace(photos[0], background=(nan, 0, 0))
    photos[1] = replace(photos[1], uniformity=inf)
    photos[2] = replace(photos[2], box_px=(10, 0, 5, 50))
    photos[3] = replace(photos[3], uniformity=15.1)
    report = score(photos, limitations=("time_limit",))
    assert report.excluded_by_reason == {
        "invalid_measurement": 3,
        "complex_background": 1,
    }
    assert report.score == 100
    assert report.state == "partial"
    assert report.limitations == ("time_limit",)
    assert (
        score(photos[:7], limitations=("time_limit",)).state == "insufficient_evidence"
    )


def test_repeated_id() -> None:
    with pytest.raises(ValueError):
        score(sample() + sample())


def test_background_and_delivery() -> None:
    photos = sample()
    photos[0] = replace(
        photos[0],
        background=(97, 4, 0),
        uniformity=6,
        width_px=600,
        height_px=600,
        box_px=(120, 60, 480, 540),
    )
    report = score(photos)
    assert report.dimensions["color"] == report.dimensions["uniformity"] == 93.75
    assert report.dimensions["ratio"] == 87.5
    assert report.dimensions["resolution"] == 93.75
    assert report.score == 96.875
    assert [f.metric for f in report.findings] == [
        "ratio",
        "uniformity",
        "color",
        "resolution",
    ]
    assert [f.severity for f in report.findings] == ["high"] + ["warning"] * 3


def test_component_medians_and_nonzero_mad() -> None:
    photos = sample()
    for i in range(8):
        inset = 150 if i < 4 else 300
        photos[i] = replace(
            photos[i],
            box_px=(200, inset, 800, 1500 - inset),
            background=(80 + i, i % 2, -2 * i),
        )
    report = score(photos)
    assert report.scale_mad == pytest.approx(0.1)
    color = next(
        f for f in report.findings if f.metric == "color" and f.product_id == "p0"
    )
    assert color.reference == (83.5, 0.5, -7)
    assert color.delta == (-3.5, -0.5, 7)


def test_bounded_and_stable_across_permutations() -> None:
    from random import Random

    rng = Random(42)
    for n in range(8, 31):
        photos = [
            replace(
                p,
                box_px=(
                    rng.randrange(500),
                    rng.randrange(750),
                    rng.randrange(501, 1000),
                    rng.randrange(751, 1500),
                ),
                uniformity=rng.uniform(0, 15),
                background=(rng.uniform(0, 100), 0, 0),
            )
            for p in sample(n)
        ]
        report = score(photos)
        assert report.score is not None and 0 <= report.score <= 100
        assert all(0 <= v <= 100 for v in report.dimensions.values())
        rng.shuffle(photos)
        assert score(photos) == report
