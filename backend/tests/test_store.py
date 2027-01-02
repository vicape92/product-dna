import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import Barrier

import pytest

from productdna.application.jobs import Capacity, Conflict, Data, Missing
from productdna.infrastructure.store import Store, digest


@dataclass
class Clock:
    now: float = 1_800_000_000

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def store(tmp_path: Path, clock: Clock) -> Iterator[Store]:
    db = Store(tmp_path / "audits.db", clock)
    try:
        yield db
    finally:
        db.db.close()


def create(store: Store, key: str = "first", client: str = "client") -> Data:
    return store.create(client, key, "hash", "https://shop.example/", "basic")


def awaiting(store: Store, key: str = "first") -> tuple[str, str]:
    job = create(store, key)
    claim = store.claim()
    assert claim and claim["id"] == job["id"]
    store.advance(
        job["id"],
        2,
        "awaiting_selection",
        {"options": [{"group_id": "a"}, {"group_id": "b"}]},
    )
    return job["id"], job["token"]


def test_replay_does_not_consume_quota_or_reveal_token(
    store: Store, clock: Clock
) -> None:
    first = create(store)
    for key in ["second", "third"]:
        create(store, key)
    clock.now += 599
    replay = create(store)
    assert replay["replayed"] and replay["id"] == first["id"]
    assert "token" not in replay
    with pytest.raises(Conflict):
        store.create("client", "first", "other", "https://shop.example/", "basic")
    with pytest.raises(Capacity):
        create(store, "fourth")
    clock.now += 1
    assert create(store)["id"] != first["id"]


def test_selection_cannot_overfill_queue(store: Store) -> None:
    job, token = awaiting(store)
    for i in range(5):
        create(store, client=str(i))
    with pytest.raises(Capacity):
        create(store, client="overflow")
    with pytest.raises(Capacity):
        store.select(job, token, "a", 3)
    assert store.claim()
    assert store.select(job, token, "a", 3)["state"] == "queued"


def test_claims_are_exclusive(store: Store) -> None:
    one, two = create(store), create(store, "second")
    barrier = Barrier(2)

    def claim() -> Data | None:
        barrier.wait(timeout=5)
        return store.claim()

    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(claim) for _ in range(2)]
        results = [f.result() for f in futures]
    assert [r["id"] for r in results if r] == [one["id"]]
    store.cancel(one["id"], one["token"])
    next_job = store.claim()
    assert next_job and next_job["id"] == two["id"]


def test_same_revision_cannot_select_twice(store: Store) -> None:
    job, token = awaiting(store)
    barrier = Barrier(2)

    def select(group: str) -> str | None:
        barrier.wait(timeout=5)
        try:
            store.select(job, token, group, 3)
        except Conflict:
            return None
        return group

    with ThreadPoolExecutor(2) as pool:
        winners = [r for r in pool.map(select, ["a", "b"]) if r]
    claim = store.claim()
    assert claim and winners == [claim["group_id"]]
    assert claim["state"] == "processing" and "options" not in claim
    assert [seq for seq, _, _ in store.events(job, token, 2)] == [3, 4, 5]


def test_selection_deadline(store: Store, clock: Clock) -> None:
    job, token = awaiting(store)
    clock.now += 300
    with pytest.raises(Conflict):
        store.select(job, token, "a", 3)
    store.maintain()
    status = store.status(job, token)
    assert (
        status["state"] == "failed" and status["error"]["code"] == "selection_expired"
    )
    assert "options" not in status and store.claim() is None


def test_restart_only_reclaims_untouched_jobs(tmp_path: Path, clock: Clock) -> None:
    path = tmp_path / "restart.db"
    db = Store(path, clock)
    waiting = awaiting(db)
    selected = awaiting(db, "second")
    active = create(db, "third")
    assert db.claim()
    db.advance(active["id"], 2, "processing", {}, asset=("image", b"jpeg"))
    db.select(*selected, "a", 3)
    queued = create(db, client="other")
    db.db.close()
    db = Store(path, clock)
    try:
        for job, token in (waiting, selected, (active["id"], active["token"])):
            status = db.status(job, token)
            assert (
                status["state"] == "failed" and status["error"]["code"] == "interrupted"
            )
            assert db.events(job, token, 0)[-1][1] == "terminal"
        with pytest.raises(Missing):
            db.asset(active["id"], active["token"], "image")
        claim = db.claim()
        assert claim and claim["id"] == queued["id"]
    finally:
        db.db.close()


def test_cancel_rejects_late_evidence(store: Store) -> None:
    first = create(store)
    job, token = first["id"], first["token"]
    assert store.claim()
    store.advance(job, 2, "processing", {}, asset=("one", b"jpeg"))
    cancelled = store.cancel(job, token)
    assert store.cancel(job, token) == cancelled
    with pytest.raises(Conflict):
        store.advance(job, 3, "processing", {}, asset=("two", b"jpeg"))
    assert store.current(job) == "cancelled"
    assert store.db.execute("SELECT COUNT(*) FROM assets").fetchone()[0] == 0


def test_report_and_event_commit_together(store: Store) -> None:
    first = create(store)
    job, token = first["id"], first["token"]
    assert store.claim()
    store.advance(job, 2, "processing", {})
    with pytest.raises(ValueError):
        store.advance(
            job, 3, "completed", {}, {"score": float("nan")}, ("asset", b"jpeg")
        )
    assert store.current(job) == "processing" and not store.events(job, token, 3)
    with pytest.raises(Missing):
        store.asset(job, token, "asset")
    with pytest.raises(Conflict):
        store.report(job, token)


def assert_private(store: Store, job: str, token: str) -> None:
    with pytest.raises(Missing):
        store.status(job, token)
    with pytest.raises(Missing):
        store.events(job, token, 0)
    with pytest.raises(Missing):
        store.asset(job, token, "asset")
    with pytest.raises(Missing):
        store.report(job, token)
    with pytest.raises(Missing):
        store.delete(job, token)


@pytest.mark.parametrize("expire", [True, False])
def test_private_report_and_purge(store: Store, clock: Clock, expire: bool) -> None:
    first = create(store)
    job, token = first["id"], first["token"]
    assert store.claim()
    store.advance(job, 2, "processing", {}, asset=("asset", b"jpeg"))
    store.advance(job, 3, "completed", {}, {"score": 100})
    assert store.db.execute("SELECT token FROM jobs").fetchone()[0] == digest(token)
    for seq, _, payload in store.events(job, token, 0):
        assert json.loads(payload)["seq"] == seq and token not in payload
    assert_private(store, job, "wrong-token")
    if expire:
        clock.now += 86399
        store.maintain()
        assert store.asset(job, token, "asset") == b"jpeg"
        assert store.report(job, token) == {"score": 100}
        clock.now += 1
        assert_private(store, job, token)
        store.maintain()
    else:
        store.delete(job, token)
        assert_private(store, job, token)
    assert store.current(job) is None
    for table in ("jobs", "events", "assets"):
        assert not store.db.execute(f"SELECT 1 FROM {table}").fetchall()
    assert not store.db.execute("SELECT 1 FROM requests WHERE job=?", (job,)).fetchall()


def test_delete_does_not_reset_creation_quota(store: Store) -> None:
    for key in ["one", "two", "three"]:
        job = create(store, key)
        store.delete(job["id"], job["token"])
    with pytest.raises(Capacity):
        create(store, "four")


def test_multiple_groups_are_validated_atomically(store: Store) -> None:
    job, token = awaiting(store)
    for ids in (["a", "a"], ["a", "unknown"], []):
        with pytest.raises(Conflict):
            store.select(job, token, ids, 3)
    store.select(job, token, ["b", "a"], 3)
    task = store.claim()
    assert task and task["group_ids"] == ["b", "a"]


def test_configurable_report_ttl(tmp_path: Path, clock: Clock) -> None:
    with pytest.raises(ValueError):
        Store(tmp_path / "bad.db", clock, report_ttl_seconds=0)
    db = Store(tmp_path / "ttl.db", clock, report_ttl_seconds=3600)
    try:
        first = create(db)
        job, token = first["id"], first["token"]
        assert db.claim()
        db.advance(job, 2, "completed", {}, {"score": 100})
        clock.now += 3599
        assert db.report(job, token) == {"score": 100}
        clock.now += 1
        with pytest.raises(Missing):
            db.report(job, token)
    finally:
        db.db.close()


def test_cancel_job_reports_whether_state_changed(store: Store) -> None:
    first = create(store)
    job, token = first["id"], first["token"]
    status, accepted = store.cancel_job(job, token)
    assert accepted is True and status["state"] == "cancelled"
    again, accepted_again = store.cancel_job(job, token)
    assert accepted_again is False and again == status
