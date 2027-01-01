from dataclasses import replace

from productdna.application.diagnostics import diagnose, reference_ids
from productdna.domain.profiles import Photo
from productdna.domain.scoring import Measurement


def samples(n: int) -> list[Photo]:
    return [
        Photo(
            f"p{i}",
            f"sku{i:02}",
            "full",
            Measurement(
                f"sku{i:02}", 1000, 1500, (200, 150, 800, 1350), (100, 0, 0), 0
            ),
        )
        for i in range(n)
    ]


def test_holdout_cannot_train_itself() -> None:
    rows = samples(20)
    ids = reference_ids([p.product_id for p in rows])
    assert len(ids) == 10 and ids == reference_ids([p.product_id for p in rows[::-1]])
    baseline = diagnose(rows, None, lambda: False)
    shifted = [
        p
        if p.product_id in ids
        else replace(
            p,
            result=Measurement(
                p.product_id, 1000, 1500, (300, 420, 700, 1080), (100, 0, 0), 0
            ),
        )
        for p in rows
    ]
    report = diagnose(shifted, None, lambda: False)
    assert report["profiles"] == baseline["profiles"]
    assert report["compliance"]["score"] == 60
    assert baseline["compliance"]["score"] == 100
    for p in report["photos"]:
        if p["product_id"] in ids:
            assert p["status"] == "reference" and not p["checks"]
        else:
            assert p["status"] == "deviation"


def test_small_group_has_no_holdout_score() -> None:
    result = diagnose(samples(8), None, lambda: False)
    assert result["compliance"]["selected"] == 0
    assert result["compliance"]["score"] is None
    assert all(p["partition"] == "reference" for p in result["photos"])
