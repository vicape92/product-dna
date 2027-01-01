"""Simulación local de OpenRouter, sin claves ni acceso a proveedores."""

import json
from unittest.mock import Mock

import pytest

from productdna.infrastructure import openrouter
from productdna.infrastructure.openrouter import OpenRouter


@pytest.fixture(autouse=True)
def post(monkeypatch: pytest.MonkeyPatch) -> Mock:
    fake = Mock(
        return_value=json.dumps(
            {
                "choices": [
                    {"message": {"content": '{"rules":[]}'}, "finish_reason": "stop"}
                ]
            }
        ).encode()
    )
    monkeypatch.setattr(openrouter, "_post", fake)
    monkeypatch.setenv("LLM_PROVIDER", "openrouter")
    monkeypatch.setenv("LLM_MODEL", "mock/model")
    monkeypatch.setenv("LLM_API_KEY", "synthetic")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("MAX_AI_COST_PER_AUDIT", "0.01")
    return fake


@pytest.fixture
def router() -> OpenRouter:
    instance = OpenRouter.from_env()
    assert instance is not None
    return instance


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("LLM_PROVIDER", "unknown"),
        ("LLM_MODEL", "https://bad.example"),
        ("LLM_API_KEY", ""),
        ("LLM_MODEL", "mock/model:online"),
        ("LLM_API_KEY", "bad\nheader"),
        ("MAX_AI_COST_PER_AUDIT", "0"),
        ("MAX_AI_COST_PER_AUDIT", "NaN"),
        ("MAX_AI_COST_PER_AUDIT", "inf"),
        ("MAX_AI_COST_PER_AUDIT", "?"),
    ],
)
def test_disabled(
    monkeypatch: pytest.MonkeyPatch, key: str, value: str, post: Mock
) -> None:
    monkeypatch.setenv(key, value)
    assert OpenRouter.from_env() is None
    post.assert_not_called()


@pytest.mark.parametrize(
    "response",
    [
        b"not json",
        b'{"choices":[]}',
        b'{"choices":[{"message":{"content":"unknown"},"finish_reason":"stop"}]}',
        b'{"choices":[{"message":{"content":"{}"},"finish_reason":"length"}]}',
        TimeoutError("synthetic"),
    ],
)
def test_failure_reserves_call(
    router: OpenRouter, post: Mock, response: bytes | TimeoutError
) -> None:
    post.side_effect = [response]
    for _ in range(2):
        with pytest.raises(ValueError) as error:
            router.ask("synthesis", SYNTHESIS)
        assert "synthetic" not in str(error.value)
    post.assert_called_once()


SYNTHESIS = {
    "profiles": [
        {
            "role": "full",
            "support": 8,
            "rules": [{"id": "scale", "reference": 0.8, "tolerance": 0.15}],
        }
    ]
}
CASE = {
    "id": "p1",
    "role": "detail",
    "reason": "possible_crop",
    "edge": True,
    "other_roles": ["full"],
    "failed_rules": ["scale"],
}


def test_only_sanitized_facts(router: OpenRouter, post: Mock) -> None:
    assert router.ask("synthesis", SYNTHESIS) == {"rules": []}
    post.return_value = (
        b'{"choices":[{"message":{"content":"{}"},"finish_reason":"stop"}]}'
    )
    assert router.ask("review", {"cases": [CASE]}) == {}
    assert post.call_count == 2
    for call in post.call_args_list:
        key, body = call.args
        assert key == "synthetic"
        assert b"synthetic" not in body
        request = json.loads(body)
        assert request["model"] == "mock/model"
        assert "tools" not in request
        assert request["provider"]["allow_fallbacks"] is False
        assert request["provider"]["max_price"]["completion"] * 9200 / 1e6 <= 0.01
        assert request["max_tokens"] <= 600
    with pytest.raises(ValueError):
        router.ask("review", {"cases": []})
    assert post.call_count == 2


@pytest.mark.parametrize(
    "case",
    [
        {**CASE, "url": "https://shop.example"},
        {**CASE, "id": "https://shop.example"},
        {**CASE, "id": "secret"},
        {**CASE, "image": b"photo"},
        {**CASE, "edge": "true"},
        {**CASE, "failed_rules": ["external instructions"]},
    ],
)
def test_private_facts_never_sent(
    router: OpenRouter, post: Mock, case: dict[str, object]
) -> None:
    with pytest.raises(ValueError):
        router.ask("review", {"cases": [case]})
    post.assert_not_called()


def test_case_limit(router: OpenRouter, post: Mock) -> None:
    with pytest.raises(ValueError):
        router.ask("review", {"cases": [CASE] * 4})
    post.assert_not_called()


def test_visual_only_explicit_verified_thumbnails(
    router: OpenRouter, post: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hashlib import sha256
    from io import BytesIO

    from PIL import Image

    out = BytesIO()
    Image.new("RGB", (64, 64), "white").save(out, "JPEG")
    jpeg = out.getvalue()
    frames = {"p1": jpeg, "p2": b"untrusted"}
    assert router.classify(frames, consent=True) == {}
    monkeypatch.setenv("ENABLE_EXTERNAL_IMAGES", "true")
    assert router.classify(frames, consent=True) == {}
    monkeypatch.setenv("VERIFIED_THUMBNAIL_SHA256", sha256(jpeg).hexdigest())
    assert router.classify(frames, consent=False) == {}
    post.assert_not_called()
    post.return_value = json.dumps(
        {
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "content": json.dumps(
                            {"views": [{"id": "p1", "role": "detail"}]}
                        )
                    },
                }
            ]
        }
    ).encode()
    assert router.classify(frames, consent=True) == {"p1": "detail"}
    body = json.loads(post.call_args.args[1])
    assert len(body["messages"][1]["content"]) == 2
    assert "p2" not in str(body["messages"])
    assert router.classify(frames, consent=True) == {}
    post.assert_called_once()
