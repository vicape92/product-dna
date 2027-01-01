from typing import Any, Literal

import pytest

from productdna.application.diagnostics import diagnose, reference_ids
from productdna.domain.profiles import FrameExclusion, Photo, calibrate, evaluate
from productdna.domain.scoring import Measurement


def photo(i: int, role: str = "full", edge: bool = False, height: int = 1500) -> Photo:
    pid = f"sku{i:02}"
    result = (
        FrameExclusion(pid, "edge_contact", 1000, height)
        if edge
        else Measurement(
            pid, 1000, height, (200, 150, 800, height - 150), (100, 0, 0), 0
        )
    )
    return Photo(f"p{i}", pid, role, result)


def test_same_border_three_intents() -> None:
    details = [photo(i, "detail", True) for i in range(8)]
    full = [photo(i) for i in range(8, 16)]
    profiles = calibrate(details + full)
    assert profiles == calibrate((full + details)[::-1])
    assert evaluate(details[0], profiles).reason == "expected_detail_crop"
    assert evaluate(details[0], profiles).status == "consistent"
    assert evaluate(photo(18, "full", True), profiles).reason == "possible_crop"
    assert evaluate(photo(18, "unknown", True), profiles).reason == "unknown_view"
    atypical = evaluate(photo(18, "detail", True, 600), profiles)
    assert atypical.status == "deviation"
    assert "resolution" in [c.id for c in atypical.checks if not c.passed]


def test_detail_not_automatically_normal() -> None:
    details = [photo(i, "detail") for i in range(8)]
    assert evaluate(photo(9, "detail", True), calibrate(details)).status == "uncertain"
    assert (
        evaluate(photo(9, "detail", True), calibrate(details[:7])).status
        == "insufficient_evidence"
    )
    assert not calibrate([details[0]] * 10)


def test_sample_is_bounded_and_frozen() -> None:
    rows = [photo(i) for i in range(30)]
    (profile,) = calibrate(rows)
    assert profile.support == 12
    assert profile.sample_ids[0] == "p0" and profile.sample_ids[-1] == "p29"
    assert len(set(profile.sample_ids)) == 12
    assert evaluate(photo(31, "full", False, 600), [profile]).status == "deviation"


class Agent:
    def __init__(self, bad: bool = False):
        self.stages: list[str] = []
        self.bad = bad

    def ask(
        self, stage: Literal["synthesis", "review"], facts: dict[str, Any]
    ) -> object:
        self.stages.append(stage)
        assert "sku" not in str(facts)
        if self.bad:
            return {"score": 100, "url": "https://other.example"}
        if stage == "synthesis":
            return {"rules": [{"role": "full", "rule_ids": ["scale", "resolution"]}]}
        assert len(facts["cases"]) == 3
        return {
            "reviews": [{"id": facts["cases"][0]["id"], "verdict": "possible_crop"}]
        }


@pytest.mark.parametrize("bad", [True, False])
def test_agent_tools_cannot_change_compliance(bad: bool) -> None:
    ids = reference_ids([f"sku{i:02}" for i in range(16)])
    rows = [photo(i, "full", f"sku{i:02}" not in ids) for i in range(16)]
    agent = Agent(bad)
    report = diagnose(rows, agent, lambda: True)
    baseline = diagnose(rows, None, lambda: True)
    assert [r["checks"] for r in report["photos"]] == [
        r["checks"] for r in baseline["photos"]
    ]
    if bad:
        assert not report["assisted"]
        assert not any("review" in row for row in report["photos"])
    else:
        assert agent.stages == ["synthesis", "review"]
        assert report["profiles"][0]["priorities"] == ["scale", "resolution"]
        assert (
            next(r for r in report["photos"] if r["partition"] == "evaluation")[
                "review"
            ]
            == "possible_crop"
        )


def test_no_budget_no_calls() -> None:
    agent = Agent()
    report = diagnose([photo(i) for i in range(8)], agent, lambda: False)
    assert not report["assisted"] and agent.stages == []


def test_provider_boundary_receives_strict_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    from productdna.infrastructure import openrouter

    def post(key: str, body: bytes) -> bytes:
        facts = json.loads(json.loads(body)["messages"][1]["content"])
        assert len(facts["profiles"]) == 1
        return json.dumps(
            {
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps(
                                {"rules": [{"role": "full", "rule_ids": ["scale"]}]}
                            )
                        },
                    }
                ]
            }
        ).encode()

    monkeypatch.setattr(openrouter, "_post", post)
    report = diagnose(
        [photo(i) for i in range(8)],
        openrouter.OpenRouter("fake", "mock/model", 1),
        lambda: True,
    )
    assert report["assisted"]


def test_selected_rules_form_a_reproducible_checklist() -> None:
    rows = [photo(i) for i in range(16)]
    rows[13] = photo(13, "full", False, 600)
    agent = Agent()
    report = diagnose(rows, agent, lambda: True)
    assert report["photos"][1]["policy_status"] == "consistent"
    assert report["photos"][13]["policy_status"] == "deviation"
    assert "policy_status" not in diagnose(rows, None, lambda: True)["photos"][1]
