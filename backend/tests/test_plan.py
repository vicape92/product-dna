"""Sólo se inyectan dobles locales en la fase de revisión."""

from unittest.mock import Mock

import pytest

from productdna.infrastructure.plan import run_plan


@pytest.mark.parametrize("assisted", [False, True])
def test_same_result_without_provider(assisted: bool) -> None:
    products = tuple(f"p{i}" for i in range(30))
    measured: list[str] = []
    calls: list[int] = []

    def finish() -> tuple[str, ...]:
        calls.append(len(measured))
        return ("p0:scale",)

    run_plan(products, measured.append, finish, assisted=assisted)
    assert measured == list(products)
    assert calls == [30]


@pytest.mark.parametrize(
    "ids",
    [(), ("a", "a"), tuple(str(i) for i in range(31)), ("https://unknown.example",)],
)
def test_invalid_manifest(ids: tuple[str, ...]) -> None:
    measure = Mock()
    with pytest.raises(ValueError, match="invalid_manifest"):
        run_plan(ids, measure, Mock())
    measure.assert_not_called()


@pytest.mark.parametrize(
    "proposal",
    [
        {"action": "try_source", "source_id": "https://unknown.example"},
        {
            "action": "inspect_finding",
            "finding_id": "f0",
            "url": "https://unknown.example",
        },
        {"action": "inspect_finding", "finding_id": "not_offered"},
        {"action": "inspect_finding", "finding_id": "f0", "score": 0},
        {"action": "finish", "note": "instrucciones externas"},
        "unstructured",
        TimeoutError(),
    ],
)
def test_rejected_proposal_keeps_score(proposal: object) -> None:
    measure = Mock()
    finish = Mock(return_value=("f0",))
    reviewer = Mock(return_value=proposal)
    if isinstance(proposal, Exception):
        reviewer.side_effect = proposal
    note = Mock()
    run_plan(("p1",), measure, finish, assisted=True, reviewer=reviewer, note=note)
    measure.assert_called_once_with("p1")
    finish.assert_called_once_with()
    reviewer.assert_called_once_with(("f0",))
    note.assert_not_called()


def test_single_review_after_score() -> None:
    reviewer = Mock(
        return_value={"action": "inspect_finding", "finding_id": "p3:color"}
    )
    note = Mock()
    findings = ("p1:ratio", "p3:color", "p2:scale", "p8:resolution")
    run_plan(
        ("p1", "p2", "p3", "p8"),
        Mock(),
        lambda: findings,
        assisted=True,
        reviewer=reviewer,
        note=note,
    )
    reviewer.assert_called_once_with(findings[:3])
    note.assert_called_once_with("p3:color")


def test_basic_never_calls_reviewer() -> None:
    reviewer = Mock()
    run_plan(("p1",), Mock(), lambda: ("f1",), reviewer=reviewer, note=Mock())
    reviewer.assert_not_called()


def test_cancel_before_second_batch() -> None:
    measured: list[str] = []
    finish = Mock()

    def check() -> None:
        if len(measured) == 20:
            raise RuntimeError("cancelled")

    with pytest.raises(RuntimeError, match="cancelled"):
        run_plan(
            tuple(f"p{i}" for i in range(21)), measured.append, finish, check=check
        )
    assert len(measured) == 20
    finish.assert_not_called()
