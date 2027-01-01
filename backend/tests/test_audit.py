from pathlib import Path

import pytest

from productdna.application.audit import Auditor, Result
from productdna.application.catalog import Group, Product, Reader
from productdna.domain.scoring import Measurement, Point
from productdna.infrastructure.plan import run_plan
from productdna.infrastructure.store import Store


class Catalog:
    def __init__(self) -> None:
        self.reads = 0

    def validate(self, url: str, *, image: bool = False) -> str:
        return url

    def fetch(self, url: str, *, image: bool = False) -> bytes:
        self.reads += 1
        # Dos fichas comparten exactamente la primera imagen.
        return bytes([max(2, self.reads)])


def discover(reader: Reader, url: str) -> tuple[Group, ...]:
    products = tuple(
        Product(f"p{i:02}", f"{url}products/{i}", f"{url}{i}.jpg") for i in range(12)
    )
    return (Group("g", "Prueba", "collection_html", products),)


@pytest.mark.parametrize("scenario", ["cancel", "deadline", "assisted", "basic"])
def test_processing(tmp_path: Path, scenario: str) -> None:
    db = Store(tmp_path / "audit.db")
    mode = "assisted" if scenario == "assisted" else "basic"
    created = db.create("client", "key", "hash", "https://shop.example/", mode)
    job, token = created["id"], created["token"]
    reader = Catalog()
    now = 0

    def segment(pid: str, data: bytes) -> tuple[Result, bytes, list[Point]]:
        nonlocal now
        if scenario == "cancel":
            db.cancel(job, token)
        if scenario == "deadline" and reader.reads == 9:
            now = 180
        return (
            Measurement(pid, 1000, 1500, (200, 150, 800, 1350), (100, 0, 0), 0),
            b"jpeg",
            [],
        )

    auditor = Auditor(db, lambda _: reader, discover, segment, run_plan, lambda: now)
    try:
        task = db.claim()
        assert task
        auditor.execute(task)
        if scenario == "cancel":
            assert db.current(job) == "cancelled"
            assert reader.reads == 1
            assert db.db.execute("SELECT COUNT(*) FROM assets").fetchone()[0] == 0
            return
        report = db.report(job, token)
        assert report["score"] == 100 and report["mode"] == "basic"
        assert report["warnings"] == (
            ["basic_fallback"] if scenario == "assisted" else []
        )
        assert report["exclusions"][0] == {"product_id": "p01", "reason": "duplicate"}
        assert report["counts"]["processed"] == 12
        if scenario == "deadline":
            assert reader.reads == 9
            assert report["state"] == "partial"
            assert report["excluded_by_reason"] == {
                "duplicate": 1,
                "budget_exhausted": 3,
            }
        else:
            assert reader.reads == 12
            assert report["state"] == "completed"
            assert report["counts"]["valid"] == 11
    finally:
        db.db.close()


def test_gallery_keeps_primary_and_diagnoses_details(tmp_path: Path) -> None:
    from productdna.application.catalog import View
    from productdna.domain.profiles import FrameExclusion

    db = Store(tmp_path / "audit.db")
    created = db.create("client", "key", "hash", "https://shop.example/", "basic")

    class Gallery(Catalog):
        def fetch(self, url: str, *, image: bool = False) -> bytes:
            self.reads += 1
            return url.encode()

    reader = Gallery()

    def listing(reader: Reader, url: str) -> tuple[Group, ...]:
        items = tuple(
            Product(
                f"p{i:02}",
                f"{url}products/{i}",
                f"{url}{i}.jpg",
                "full",
                (View(f"{url}detail{i}", "detail"),),
            )
            for i in range(60)
        )
        return (Group("g", "Prueba", "collection_html", items),)

    def segment(pid: str, data: bytes) -> tuple[Result, bytes, list[Point]]:
        if b"detail" in data:
            return FrameExclusion(pid, "edge_contact", 1000, 1500), b"", []
        return (
            Measurement(pid, 1000, 1500, (200, 150, 800, 1350), (100, 0, 0), 0),
            b"jpeg",
            [],
        )

    try:
        auditor = Auditor(db, lambda _: reader, listing, segment, run_plan)
        task = db.claim()
        assert task
        auditor.execute(task)
        result = db.report(created["id"], created["token"])
        assert result["score"] == 100
        assert reader.reads == 30 and result["counts"]["valid"] == 16
        photos = result["diagnostics"]["photos"]
        assert sum(p["reason"] == "expected_detail_crop" for p in photos) == 6
        assert {p["product_id"] for p in photos} >= {"p00", "p59"}
    finally:
        db.db.close()


def test_multi_category_keeps_references_private(tmp_path: Path) -> None:
    from dataclasses import replace

    db = Store(tmp_path / "multi.db")
    job = db.create(
        "client", "key", "hash", "https://shop.example/", "basic", {"extended": True}
    )
    reader = Catalog()

    def listing(reader: Reader, url: str) -> tuple[Group, ...]:
        base = discover(reader, url)[0]
        return tuple(replace(base, group_id=g, title=g) for g in ("a", "b", "c"))

    def segment(pid: str, data: bytes) -> tuple[Result, bytes, list[Point]]:
        return (
            Measurement(pid, 1000, 1500, (200, 150, 800, 1350), (100, 0, 0), 0),
            b"jpeg",
            [],
        )

    try:
        auditor = Auditor(db, lambda _: reader, listing, segment, run_plan)
        task = db.claim()
        assert task
        auditor.execute(task)
        status = db.status(job["id"], job["token"])
        db.select(job["id"], job["token"], ["b", "a", "c"], status["revision"])
        task = db.claim()
        assert task
        auditor.execute(task)
        report = db.report(job["id"], job["token"])
        reports = [report, *report["additional_reports"]]
        assert [r["category"] for r in reports] == ["b", "a", "c"]
        assert reader.reads == 30
        assert all(r["diagnostics"]["compliance"]["selected"] == 2 for r in reports)
    finally:
        db.db.close()


def test_dynamic_unavailable_keeps_static_catalog(tmp_path: Path) -> None:
    db = Store(tmp_path / "fallback.db")
    job = db.create(
        "client",
        "key",
        "hash",
        "https://shop.example/",
        "basic",
        {"extended": True, "dynamic": True},
    )

    class Static(Catalog):
        def fetch(self, url: str, *, image: bool = False) -> bytes:
            return url.encode() if image else b"<html>static</html>"

    def render(reader: Reader, url: str, html: bytes) -> bytes:
        raise ValueError("render_unavailable")

    def listing(reader: Reader, url: str) -> tuple[Group, ...]:
        assert reader.fetch(url) == b"<html>static</html>"
        return discover(reader, url)

    def segment(pid: str, data: bytes) -> tuple[Result, bytes, list[Point]]:
        return (
            Measurement(pid, 1000, 1500, (200, 150, 800, 1350), (100, 0, 0), 0),
            b"jpeg",
            [],
        )

    try:
        auditor = Auditor(
            db,
            lambda _: Static(),
            discover,
            segment,
            run_plan,
            extended=listing,
            renderer=render,
        )
        task = db.claim()
        assert task
        auditor.execute(task)
        report = db.report(job["id"], job["token"])
        assert report["warnings"] == ["dynamic_unavailable"]
        assert report["counts"]["valid"] == 12
    finally:
        db.db.close()
