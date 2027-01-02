"""Una conexión por proceso. Las transacciones nunca incluyen E/S de catálogo."""

import json
import secrets
import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from hashlib import sha256
from math import isfinite
from pathlib import Path
from threading import RLock

from productdna.application.jobs import TERMINAL, Capacity, Conflict, Data, Missing


def digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


def iso(at: float) -> str:
    return datetime.fromtimestamp(at, UTC).isoformat()


class Store:
    def __init__(
        self,
        path: Path,
        clock: Callable[[], float] = time.time,
        *,
        report_ttl_seconds: float = 86400,
    ):
        if not isfinite(report_ttl_seconds) or report_ttl_seconds <= 0:
            raise ValueError("invalid_report_ttl")
        self._report_ttl = report_ttl_seconds
        self.clock = clock
        self.lock = RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        PRAGMA foreign_keys=ON;
        PRAGMA secure_delete=ON;
        CREATE TABLE IF NOT EXISTS jobs(
          id TEXT PRIMARY KEY, token TEXT, url TEXT, mode TEXT,
          state TEXT, revision INTEGER, status TEXT, report TEXT, expires REAL);
        CREATE TABLE IF NOT EXISTS events(
          job TEXT REFERENCES jobs ON DELETE CASCADE,
          seq INTEGER, kind TEXT, payload TEXT, PRIMARY KEY(job,seq));
        CREATE TABLE IF NOT EXISTS assets(
          job TEXT REFERENCES jobs ON DELETE CASCADE,
          id TEXT, jpeg BLOB, PRIMARY KEY(job,id));
        CREATE TABLE IF NOT EXISTS requests(
          client TEXT, key TEXT, body TEXT, job TEXT, created REAL,
          PRIMARY KEY(client,key));
        """)
        self.maintain()
        with self.transaction():
            for row in self.db.execute(
                "SELECT * FROM jobs WHERE expires IS NULL OR state='awaiting_selection'"
            ).fetchall():
                if row["state"] != "queued" or "group_id" in json.loads(row["status"]):
                    self._change(row, "failed", {"error": {"code": "interrupted"}})

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self.lock, self.db:
            # Reservar la escritura antes de leer la revisión o elegir trabajo.
            self.db.execute("BEGIN IMMEDIATE")
            yield

    def _row(self, job: str, token: str | None = None) -> sqlite3.Row:
        row: sqlite3.Row | None = self.db.execute(
            "SELECT * FROM jobs WHERE id=?", (job,)
        ).fetchone()
        if (
            row is None
            or token is not None
            and not secrets.compare_digest(row["token"], digest(token))
        ):
            raise Missing
        if row["state"] in TERMINAL and row["expires"] <= self.clock():
            raise Missing
        return row

    def _change(
        self, row: sqlite3.Row, state: str, patch: Data, report: Data | None = None
    ) -> Data:
        job = row["id"]
        revision = row["revision"] + 1
        status: Data = (
            json.loads(row["status"])
            | patch
            | dict(state=state, revision=revision, last_seq=revision)
        )
        kind = "stage"
        expires = None
        if state in {"cancelled", "failed"}:
            self.db.execute("DELETE FROM assets WHERE job=?", (job,))
        if state in TERMINAL:
            kind = "terminal"
            expires = self.clock() + self._report_ttl
        elif state == "awaiting_selection":
            kind = "selection_required"
            expires = self.clock() + 300
            status["selection_expires_at"] = iso(expires)
        elif state == "processing" and row["state"] == "processing":
            kind = "progress"
        if state != "awaiting_selection":
            status.pop("options", None)
            status.pop("selection_expires_at", None)
        self.db.execute(
            """UPDATE jobs SET state=?,revision=?,status=?,expires=?,
            report=? WHERE id=?""",
            (
                state,
                revision,
                json.dumps(status),
                expires,
                json.dumps(report, allow_nan=False) if report is not None else None,
                job,
            ),
        )
        self.db.execute(
            "INSERT INTO events VALUES(?,?,?,?)",
            (
                job,
                revision,
                kind,
                json.dumps({"seq": revision, "at": iso(self.clock()), **status}),
            ),
        )
        return status

    def _check_queue(self) -> None:
        count = self.db.execute(
            "SELECT count(*) FROM jobs WHERE state='queued'"
        ).fetchone()[0]
        if count >= 5:
            raise Capacity

    def create(
        self,
        client: str,
        key: str,
        body: str,
        url: str,
        mode: str,
        flags: dict[str, bool] | None = None,
    ) -> Data:
        now = self.clock()
        with self.transaction():
            self.db.execute("DELETE FROM requests WHERE created<=?", (now - 600,))
            old = self.db.execute(
                "SELECT * FROM requests WHERE client=? AND key=?", (client, key)
            ).fetchone()
            if old:
                if old["job"] is None:
                    raise Missing
                if old["body"] != body:
                    raise Conflict
                row = self._row(old["job"])
                return {
                    "id": row["id"],
                    "state": row["state"],
                    "revision": row["revision"],
                    "replayed": True,
                }
            if (
                self.db.execute(
                    "SELECT count(*) FROM requests WHERE client=?", (client,)
                ).fetchone()[0]
                >= 3
            ):
                raise Capacity
            self._check_queue()
            job = secrets.token_urlsafe(16)
            token = secrets.token_urlsafe(32)
            self.db.execute(
                "INSERT INTO jobs VALUES(?,?,?,?,?,0,?,NULL,NULL)",
                (
                    job,
                    digest(token),
                    url,
                    mode,
                    "queued",
                    json.dumps(
                        {"id": job, "created_at": iso(now), "flags": flags or {}}
                    ),
                ),
            )
            self.db.execute(
                "INSERT INTO requests VALUES(?,?,?,?,?)", (client, key, body, job, now)
            )
            return self._change(self._row(job), "queued", {}) | {
                "token": token,
                "replayed": False,
            }

    def maintain(self) -> None:
        with self.transaction():
            now = self.clock()
            self.db.execute("DELETE FROM requests WHERE created<=?", (now - 600,))
            self.db.execute(
                "DELETE FROM jobs WHERE expires<=? AND state!='awaiting_selection'",
                (now,),
            )
            for row in self.db.execute(
                "SELECT * FROM jobs WHERE expires<=?", (now,)
            ).fetchall():
                self._change(row, "failed", {"error": {"code": "selection_expired"}})

    def claim(self) -> Data | None:
        with self.transaction():
            row = self.db.execute(
                """SELECT * FROM jobs WHERE state='queued'
                AND NOT EXISTS (
                    SELECT 1 FROM jobs
                    WHERE state IN ('discovering','processing','reviewing')
                ) ORDER BY rowid LIMIT 1"""
            ).fetchone()
            if row is None:
                return None
            state = (
                "processing"
                if "group_id" in json.loads(row["status"])
                else "discovering"
            )
            return self._change(row, state, {}) | {
                "url": row["url"],
                "mode": row["mode"],
            }

    def advance(
        self,
        job: str,
        revision: int,
        state: str,
        patch: Data,
        report: Data | None = None,
        asset: tuple[str, bytes] | None = None,
    ) -> Data:
        with self.transaction():
            row = self._row(job)
            if row["revision"] != revision or row["state"] in TERMINAL:
                raise Conflict
            if asset:
                self.db.execute("INSERT INTO assets VALUES(?,?,?)", (job, *asset))
            return self._change(row, state, patch, report)

    def status(self, job: str, token: str) -> Data:
        with self.lock:
            return dict(json.loads(self._row(job, token)["status"]))

    def select(
        self, job: str, token: str, group_id: str | list[str], revision: int
    ) -> Data:
        with self.transaction():
            row = self._row(job, token)
            ids = [group_id] if isinstance(group_id, str) else group_id
            offered = {
                o["group_id"] for o in json.loads(row["status"]).get("options", [])
            }
            if (
                row["state"] != "awaiting_selection"
                or row["revision"] != revision
                or row["expires"] <= self.clock()
                or not 1 <= len(ids) <= 3
                or len(set(ids)) != len(ids)
                or not set(ids) <= offered
            ):
                raise Conflict
            self._check_queue()
            return self._change(row, "queued", {"group_id": ids[0], "group_ids": ids})

    def cancel(self, job: str, token: str) -> Data:
        return self.cancel_job(job, token)[0]

    def cancel_job(self, job: str, token: str) -> tuple[Data, bool]:
        with self.transaction():
            row = self._row(job, token)
            if row["state"] == "cancelled":
                return dict(json.loads(row["status"])), False
            if row["state"] in TERMINAL:
                raise Conflict
            return self._change(row, "cancelled", {}), True

    def delete(self, job: str, token: str) -> None:
        with self.transaction():
            self._row(job, token)
            # Conservar sólo la reserva de cuota e idempotencia hasta los 10 min.
            self.db.execute(
                "UPDATE requests SET job=NULL, body=NULL WHERE job=?", (job,)
            )
            self.db.execute("DELETE FROM jobs WHERE id=?", (job,))

    def report(self, job: str, token: str) -> Data:
        with self.lock:
            raw = self._row(job, token)["report"]
            if not raw:
                raise Conflict
            return dict(json.loads(raw))

    def asset(self, job: str, token: str, asset_id: str) -> bytes:
        with self.lock:
            self._row(job, token)
            row = self.db.execute(
                "SELECT jpeg FROM assets WHERE job=? AND id=?", (job, asset_id)
            ).fetchone()
            if not row:
                raise Missing
            return bytes(row[0])

    def events(self, job: str, token: str, cursor: int) -> list[tuple[int, str, str]]:
        with self.lock:
            self._row(job, token)
            return [
                (r[0], r[1], r[2])
                for r in self.db.execute(
                    "SELECT seq,kind,payload FROM events "
                    "WHERE job=? AND seq>? ORDER BY seq",
                    (job, cursor),
                )
            ]

    def current(self, job: str) -> str | None:
        with self.lock:
            row = self.db.execute(
                "SELECT state FROM jobs WHERE id=?", (job,)
            ).fetchone()
            return row[0] if row else None
