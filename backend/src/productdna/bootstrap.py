"""Composición de una instancia con un único consumidor local."""

import json
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial
from math import isfinite
from pathlib import Path
from secrets import token_urlsafe
from threading import Event, Thread
from time import monotonic

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import RequestResponseEndpoint

from productdna.api.routes import install
from productdna.application.audit import Auditor, ReaderFactory
from productdna.application.jobs import Data
from productdna.infrastructure.catalog import discover, discover_extended, enrich
from productdna.infrastructure.network import Network
from productdna.infrastructure.openrouter import OpenRouter
from productdna.infrastructure.plan import run_plan
from productdna.infrastructure.render import render
from productdna.infrastructure.store import Store
from productdna.infrastructure.vision import segment_evidence

_LOG = logging.getLogger("productdna")


def _emit(event: str, fields: Data) -> None:
    _LOG.info(
        json.dumps(
            {"event": event, **fields},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
    )


def hosts(name: str) -> set[str]:
    return {h.strip() for h in os.getenv(name, "").split(",") if h.strip()}


def report_ttl_seconds() -> float:
    raw = os.getenv("REPORT_TTL_HOURS", "24").strip()
    try:
        hours = float(raw)
    except ValueError:
        raise ValueError("invalid_report_ttl") from None
    if not isfinite(hours) or not 0 < hours <= 168:
        raise ValueError("invalid_report_ttl")
    return hours * 3600


def reader(url: str) -> Network:
    return Network(hosts("STORE_HOSTS"), hosts("IMAGE_HOSTS"), url)


def create_app(
    directory: Path | None = None, factory: ReaderFactory = reader
) -> FastAPI:
    ttl_seconds = report_ttl_seconds()
    root = directory or Path(os.getenv("DATA_DIR", ".productdna"))
    root.mkdir(exist_ok=True, parents=True, mode=0o700)
    store = Store(root / "audits.sqlite3", report_ttl_seconds=ttl_seconds)
    auditor = Auditor(
        store,
        factory,
        discover,
        partial(segment_evidence, include_review=True),
        run_plan,
        agent_factory=OpenRouter.from_env,
        extended=discover_extended,
        enrich=enrich,
        renderer=render,
        on_event=_emit,
    )
    stopping = Event()

    def consume() -> None:
        while not stopping.is_set():
            store.maintain()
            auditor.clean()
            task = store.claim()
            if task:
                auditor.execute(task)
            else:
                stopping.wait(0.15)

    worker = Thread(target=consume, name="auditor", daemon=True)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        worker.start()
        try:
            yield
        finally:
            stopping.set()
            worker.join()
            store.db.close()

    app = FastAPI(title="ProductDNA", lifespan=lifespan, docs_url=None, redoc_url=None)
    if origin := os.getenv("WEB_ORIGIN"):
        if "*" in origin:
            raise ValueError("invalid_web_origin")
        app.add_middleware(
            CORSMiddleware,
            allow_origins=[origin],
            allow_methods=["GET", "POST", "DELETE"],
            allow_headers=[
                "Authorization",
                "Idempotency-Key",
                "Last-Event-ID",
                "Content-Type",
            ],
            expose_headers=["X-Request-ID"],
        )

    @app.middleware("http")
    async def private(request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = f"req_{token_urlsafe(12)}"
        request.state.request_id = request_id
        started = monotonic()
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Request-ID"] = request_id
        route = request.scope.get("route")
        fields: Data = {
            "request_id": request_id,
            "method": request.method,
            "route": getattr(route, "path", "unmatched"),
            "status": response.status_code,
            "elapsed_ms": round((monotonic() - started) * 1000, 1),
        }
        if job := request.path_params.get("job"):
            fields["audit_id"] = str(job)
        _emit("http_request", fields)
        return response

    @app.get("/health/live")
    def live() -> dict[str, bool]:
        return {"live": True}

    @app.get("/health/ready")
    def ready() -> Response:
        with store.lock:
            store.db.execute("SELECT revision FROM jobs LIMIT 1")
        return Response(
            status_code=200 if worker.is_alive() and os.access(root, os.W_OK) else 503
        )

    install(app, store, factory)
    return app
