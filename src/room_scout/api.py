"""HTTP API and the built browser application.

The API is read-only: searches never write user state. Seat capacity is cached
by the upstream client; the browser keeps its own filter defaults locally.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route

from room_scout.campus import CampusClient
from room_scout.contract import INTERNAL_ERROR, NOT_FOUND
from room_scout.payloads import error_payload
from room_scout.query import RequestError, parse_query
from room_scout.scout import Scout
from room_scout.store import StateStore

logger = logging.getLogger(__name__)

_BROWSER_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; "
        "font-src 'self' data:; "
        "connect-src 'self'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
}


def _json(payload: Any, *, status_code: int = 200) -> JSONResponse:
    return JSONResponse(payload, status_code=status_code, headers={"Cache-Control": "no-store"})


async def _run_or_disconnect[T](
    request: Request,
    awaitable: Coroutine[Any, Any, T],
    *,
    poll_seconds: float = 0.25,
) -> T | None:
    """Run one read and cancel it when the client is already gone."""
    task: asyncio.Task[T] = asyncio.create_task(awaitable)
    try:
        while True:
            done, _ = await asyncio.wait({task}, timeout=poll_seconds)
            if task in done:
                return task.result()
            if await request.is_disconnected():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                return None
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


def _default_web_dist() -> Path | None:
    candidate = Path(__file__).resolve().parents[2] / "web" / "dist"
    return candidate if candidate.is_dir() else None


def create_app(
    *,
    client: CampusClient | None = None,
    store: StateStore | None = None,
    timezone: str = "Asia/Shanghai",
    now: Callable[[], datetime] | None = None,
    web_dist: Path | None = None,
) -> Starlette:
    campus = client or CampusClient(store=store)
    scout = Scout(campus, timezone=timezone, now=now)
    dist = web_dist if web_dist is not None else _default_web_dist()

    @asynccontextmanager
    async def lifespan(_: Starlette) -> AsyncIterator[None]:
        yield
        await campus.aclose()

    async def health(_: Request) -> Response:
        return _json({"ok": True})

    async def clock(_: Request) -> Response:
        return _json(await scout.clock())

    async def directory(_: Request) -> Response:
        return _json(await scout.directory())

    async def availability(request: Request) -> Response:
        query = parse_query(dict(request.query_params), scout.now())
        payload = await _run_or_disconnect(request, scout.availability(query))
        if payload is None:
            return Response(status_code=499)
        return _json(payload)

    async def board(request: Request) -> Response:
        raw_building = (request.query_params.get("building") or "").strip()
        if not raw_building:
            raise RequestError("需要 building。")
        try:
            building_id = int(raw_building)
        except ValueError as exc:
            raise RequestError("building 需要整数。") from exc
        raw_refresh = (request.query_params.get("refreshCapacity") or "").strip().lower()
        refresh = raw_refresh in {"1", "true", "yes", "on"}
        payload = await _run_or_disconnect(
            request, scout.board(building_id, refresh_capacity=refresh)
        )
        if payload is None:
            return Response(status_code=499)
        return _json(payload)

    async def request_error(_: Request, exc: Exception) -> Response:
        if not isinstance(exc, RequestError):
            raise exc
        return _json(error_payload(str(exc), exc.code), status_code=exc.status)

    async def internal_error(_: Request, exc: Exception) -> Response:
        logger.error("unhandled API error", exc_info=exc)
        return _json(error_payload("服务器内部错误。", INTERNAL_ERROR), status_code=500)

    async def static(request: Request) -> Response:
        path = request.path_params["path"]
        if path == "api" or path.startswith("api/"):
            return _json(error_payload("API not found", NOT_FOUND), status_code=404)
        if dist is None:
            return _json(
                error_payload("浏览器界面尚未构建。请先运行 pnpm --dir web build。", NOT_FOUND),
                status_code=404,
            )
        root = await asyncio.to_thread(dist.resolve)
        candidate = await asyncio.to_thread((root / path).resolve)
        if not candidate.is_relative_to(root):
            return _json(error_payload("Not found", NOT_FOUND), status_code=404)
        if await asyncio.to_thread(candidate.is_file):
            if path.startswith("assets/"):
                return FileResponse(
                    candidate,
                    headers={"Cache-Control": "public, max-age=31536000, immutable"},
                )
            return FileResponse(
                candidate,
                headers=_BROWSER_HEADERS if candidate.suffix == ".html" else None,
            )
        if Path(path).suffix:
            return _json(error_payload("Not found", NOT_FOUND), status_code=404)
        index = dist / "index.html"
        if await asyncio.to_thread(index.is_file):
            return FileResponse(index, media_type="text/html", headers=_BROWSER_HEADERS)
        return _json(error_payload("浏览器界面尚未构建。", NOT_FOUND), status_code=404)

    app = Starlette(
        routes=[
            Route("/api/health", health),
            Route("/api/clock", clock),
            Route("/api/directory", directory),
            Route("/api/availability", availability),
            Route("/api/board", board),
            Route("/{path:path}", static),
        ],
        lifespan=lifespan,
        exception_handlers={RequestError: request_error, Exception: internal_error},
    )
    app.state.scout = scout
    return app
