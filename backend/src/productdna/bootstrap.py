"""Composición de una instancia con un único consumidor local."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path
from threading import Event, Thread

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import RequestResponseEndpoint

from productdna.api.routes import install
from productdna.application.audit import Auditor, ReaderFactory
from productdna.infrastructure.catalog import discover, discover_extended, enrich
from productdna.infrastructure.network import Network
from productdna.infrastructure.openrouter import OpenRouter
from productdna.infrastructure.plan import run_plan
from productdna.infrastructure.render import render
from productdna.infrastructure.store import Store
from productdna.infrastructure.vision import segment_evidence


def hosts(name: str) -> set[str]:
    return {h.strip() for h in os.getenv(name, "").split(",") if h.strip()}


def reader(url: str) -> Network:
    return Network(hosts("STORE_HOSTS"), hosts("IMAGE_HOSTS"), url)


def create_app(
    directory: Path | None = None, factory: ReaderFactory = reader
) -> FastAPI:
    root = directory or Path(os.getenv("DATA_DIR", ".productdna"))
    root.mkdir(exist_ok=True, parents=True, mode=0o700)
    store = Store(root / "audits.sqlite3")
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
        )

    @app.middleware("http")
    async def private(request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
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
