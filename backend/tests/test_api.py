import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from fixtures.generate import generate

from productdna.bootstrap import create_app

API = "/api/v1/audits"
BODY = {"url": "https://shop.example/", "mode": "basic"}
KEY = {"Idempotency-Key": "test-000000000001"}


class Shop:
    def __init__(self, path: Path):
        self.path = path
        self.fetched: list[str] = []

    def validate(self, url: str, *, image: bool = False) -> str:
        if not url.startswith("https://shop.example/"):
            raise ValueError("unsupported_store")
        return url

    def fetch(self, url: str, *, image: bool = False) -> bytes:
        path = urlsplit(self.validate(url)).path
        self.fetched.append(path)
        if image:
            return (self.path / path[1:]).read_bytes()
        if path == "/":
            return b'<a href="/collections/a">A</a><a href="/collections/b">B</a>'
        return "".join(
            f'<a href="/products/{i}"><img src="/p{i}.png"></a>' for i in range(1, 9)
        ).encode()


def wait(
    c: TestClient, url: str, headers: dict[str, str], state: str
) -> dict[str, Any]:
    deadline = time.monotonic() + 100
    while time.monotonic() < deadline:
        data: dict[str, Any] = c.get(url, headers=headers).json()
        if data["state"] == state:
            return data
        assert data["state"] not in {"failed", "partial", "insufficient_evidence"}, data
        time.sleep(0.2)
    pytest.fail(str(data))


def test_audit(tmp_path: Path) -> None:
    generate(tmp_path)
    shop = Shop(tmp_path)
    with TestClient(create_app(tmp_path, lambda url: shop)) as c:
        assert c.get("/health/ready").status_code == 200
        response = c.post(API, json=BODY, headers=KEY)
        assert response.status_code == 202, response.text
        audit = response.json()
        url = API + "/" + audit["id"]
        auth = {"Authorization": "Bearer " + audit["token"]}
        replay = c.post(API, json=BODY, headers=KEY).json()
        assert replay["replayed"] and "token" not in replay
        assert (
            c.post(API, json={**BODY, "mode": "assisted"}, headers=KEY).status_code
            == 409
        )
        assert c.get(url).status_code == 404
        assert c.get(url + "/report", headers=auth).status_code == 409
        status = wait(c, url, auth, "awaiting_selection")
        assert len(status["options"]) == 2
        choice = {
            "group_id": status["options"][1]["group_id"],
            "revision": status["revision"],
        }
        assert (
            c.post(
                url + "/selection", headers=auth, json={**choice, "group_id": "evil"}
            ).status_code
            == 409
        )
        assert c.post(url + "/selection", headers=auth, json=choice).status_code == 202
        assert c.post(url + "/selection", headers=auth, json=choice).status_code == 409
        final = wait(c, url, auth, "completed")
        assert final["counts"]["valid"] == 8
        report = c.get(url + "/report", headers=auth)
        assert report.headers["cache-control"] == "no-store"
        assert report.json()["category"] == "B"
        assert report.json()["score"] > 99
        asset = url + "/assets/" + report.json()["measurements"][0]["asset_id"]
        assert c.get(asset, headers=auth).content.startswith(b"\xff\xd8")
        assert c.get(asset).status_code == 404
        events = c.get(url + "/events", headers={**auth, "Last-Event-ID": "1"}).text
        assert "id: 1\n" not in events and "event: terminal" in events
        assert c.delete(url, headers=auth).status_code == 204
        for route in ("", "/report", "/events", asset[len(url) :]):
            assert c.get(url + route, headers=auth).status_code == 404


def test_cancel(tmp_path: Path) -> None:
    shop = Shop(tmp_path)
    with TestClient(create_app(tmp_path, lambda url: shop)) as c:
        audit = c.post(API, json=BODY, headers=KEY).json()
        url = API + "/" + audit["id"]
        auth = {"Authorization": "Bearer " + audit["token"]}
        wait(c, url, auth, "awaiting_selection")
        assert c.post(url + "/cancel", headers=auth).status_code == 202
        assert c.post(url + "/cancel", headers=auth).status_code == 200
        assert c.get(url, headers=auth).json()["state"] == "cancelled"
        assert not any(path.endswith(".png") for path in shop.fetched)


def test_closed_by_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STORE_HOSTS", raising=False)
    with TestClient(create_app(tmp_path)) as c:
        assert c.post(API, json=BODY, headers=KEY).status_code == 422


def test_rate_and_validation(tmp_path: Path) -> None:
    shop = Shop(tmp_path)
    with TestClient(create_app(tmp_path, lambda url: shop)) as c:
        bad = c.post(API, json=BODY | {"tool": "untrusted"}, headers=KEY)
        assert bad.status_code == 422 and "untrusted" not in bad.text
        for i in range(3):
            assert (
                c.post(
                    API, json=BODY, headers={"Idempotency-Key": f"synthetic-{i}"}
                ).status_code
                == 202
            )
        limited = c.post(API, json=BODY, headers=KEY)
        assert limited.status_code == 429
        assert int(limited.headers["Retry-After"]) > 0


def test_extended_choices_and_consent(tmp_path: Path) -> None:
    shop = Shop(tmp_path)
    with TestClient(create_app(tmp_path, lambda _: shop)) as c:
        for option in ("dynamic", "allow_external_images"):
            assert (
                c.post(API, json=BODY | {option: True}, headers=KEY).status_code == 422
            )
        body = BODY | {
            "mode": "assisted",
            "extended": True,
            "allow_external_images": True,
        }
        audit = c.post(API, json=body, headers=KEY).json()
        auth = {"Authorization": "Bearer " + audit["token"]}
        url = API + "/" + audit["id"]
        status = wait(c, url, auth, "awaiting_selection")
        assert status["flags"]["allow_external_images"] is True
        ids = [o["group_id"] for o in status["options"]]
        choice = {"revision": status["revision"], "group_ids": ids}
        assert (
            c.post(
                url + "/selection", headers=auth, json=choice | {"group_id": ids[0]}
            ).status_code
            == 422
        )
        assert c.post(url + "/selection", headers=auth, json=choice).status_code == 202
        assert c.post(url + "/cancel", headers=auth).status_code == 202


def test_request_id_and_sanitized_telemetry(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    import json
    import logging

    shop = Shop(tmp_path)
    with caplog.at_level(logging.INFO, logger="productdna"):
        with TestClient(create_app(tmp_path, lambda _: shop)) as c:
            missing = c.get(API + "/unknown")
            assert missing.status_code == 404
            req_id = missing.headers["x-request-id"]
            assert req_id.startswith("req_")
            err = missing.json()["error"]
            assert err["code"] == "not_found"
            assert err["request_id"] == req_id
            assert isinstance(err["message"], str) and err["message"]
            assert err["retryable"] is False

            created = c.post(API, json=BODY, headers=KEY)
            assert created.status_code == 202
            audit = created.json()
            url = API + "/" + audit["id"]
            auth = {"Authorization": "Bearer " + audit["token"]}
            wait(c, url, auth, "awaiting_selection")
            assert c.post(url + "/cancel", headers=auth).status_code == 202

    records = [json.loads(r.message) for r in caplog.records if r.name == "productdna"]
    assert any(
        r.get("event") == "http_request" and r.get("request_id") == req_id
        for r in records
    )
    assert any(
        r.get("event") == "audit_stage" and r.get("audit_id") == audit["id"]
        for r in records
    )
    serialized = "\n".join(r.message for r in caplog.records)
    assert audit["token"] not in serialized
    assert BODY["url"] not in serialized


def test_invalid_report_ttl_hours_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("REPORT_TTL_HOURS", "0")
    with pytest.raises(ValueError, match="invalid_report_ttl"):
        create_app(tmp_path)
    monkeypatch.setenv("REPORT_TTL_HOURS", "abc")
    with pytest.raises(ValueError, match="invalid_report_ttl"):
        create_app(tmp_path)
