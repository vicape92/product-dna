import asyncio
from collections.abc import AsyncIterator
from hashlib import sha256
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from productdna.application.audit import ReaderFactory
from productdna.application.jobs import (
    TERMINAL,
    Capacity,
    Conflict,
    Data,
    JobAccess,
    Missing,
)


def digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


class Create(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    url: str = Field(min_length=1, max_length=4096)
    mode: Literal["basic", "assisted"] = "basic"
    allow_external_images: bool = False


class Choice(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    group_id: str = Field(max_length=100)
    revision: int = Field(ge=1)


def bearer(authorization: Annotated[str | None, Header()] = None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise Missing
    return authorization[7:]


Token = Annotated[str, Depends(bearer)]


def error(code: str, status: int) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "retryable": status == 429}}, status)


def install(app: FastAPI, store: JobAccess, factory: ReaderFactory) -> None:
    router = APIRouter(prefix="/api/v1/audits")

    @app.exception_handler(Missing)
    async def missing(request: Request, exc: Missing) -> Response:
        return error("not_found", 404)

    @app.exception_handler(Conflict)
    async def conflict(request: Request, exc: Conflict) -> Response:
        return error("conflict", 409)

    @app.exception_handler(Capacity)
    async def capacity(request: Request, exc: Capacity) -> Response:
        response = error("capacity", 429)
        response.headers["Retry-After"] = "600"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> Response:
        return error("invalid_request", 422)

    @router.post("", status_code=202, response_model=None)
    def create(
        body: Create,
        request: Request,
        idempotency_key: Annotated[str, Header(min_length=8, max_length=128)],
    ) -> Data | Response:
        try:
            url = factory(body.url).validate(body.url)
        except ValueError:
            return error("unsupported_store", 422)
        client = request.client.host if request.client else "unknown"
        return store.create(
            digest(client),
            digest(idempotency_key),
            digest(body.model_dump_json()),
            url,
            body.mode,
        )

    @router.get("/{job}")
    def status(job: str, token: Token) -> Data:
        return store.status(job, token)

    @router.post("/{job}/selection", status_code=202)
    def select(job: str, token: Token, body: Choice) -> Data:
        return store.select(job, token, body.group_id, body.revision)

    @router.post("/{job}/cancel")
    def cancel(job: str, token: Token) -> Data:
        return store.cancel(job, token)

    @router.delete("/{job}", status_code=204)
    def delete(job: str, token: Token) -> Response:
        store.delete(job, token)
        return Response(status_code=204)

    @router.get("/{job}/report")
    def report(job: str, token: Token) -> Data:
        return store.report(job, token)

    @router.get("/{job}/assets/{asset}")
    def thumbnail(job: str, token: Token, asset: str) -> Response:
        return Response(store.asset(job, token, asset), media_type="image/jpeg")

    @router.get("/{job}/events")
    async def events(
        job: str,
        token: Token,
        last_event_id: Annotated[int, Header(ge=0, le=2**63 - 1)] = 0,
    ) -> StreamingResponse:
        store.status(job, token)

        async def stream() -> AsyncIterator[str]:
            cursor = last_event_id
            heartbeat = 0
            while True:
                try:
                    snapshot = store.status(job, token)
                    batch = store.events(job, token, cursor)
                except Missing:
                    return
                for seq, kind, data in batch:
                    yield f"id: {seq}\nevent: {kind}\ndata: {data}\n\n"
                    cursor = seq
                    heartbeat = 0
                    if kind == "terminal":
                        return
                if snapshot["state"] in TERMINAL:
                    return
                await asyncio.sleep(0.5)
                heartbeat += 1
                if heartbeat >= 30:
                    yield ": heartbeat\n\n"
                    heartbeat = 0

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"X-Accel-Buffering": "no"},
        )

    app.include_router(router)
