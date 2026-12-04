"""HTTP API and the built browser application.

The API is read-only: searches never write user state. Seat capacity is cached
by the upstream client; the browser keeps its own filter defaults locally.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route

from room_scout.campus import CampusClient
from room_scout.service import RequestError, Scout, parse_query
from room_scout.store import StateStore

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
        return JSONResponse({"ok": True})

    async def clock(_: Request) -> Response:
        return JSONResponse(await scout.clock())

    async def directory(_: Request) -> Response:
        return JSONResponse(await scout.directory())

    async def availability(request: Request) -> Response:
        query = parse_query(dict(request.query_params), scout.now())
        return JSONResponse(await scout.availability(query))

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
        return JSONResponse(await scout.board(building_id, refresh_capacity=refresh))

    async def request_error(_: Request, exc: Exception) -> Response:
        if isinstance(exc, RequestError):
            return JSONResponse({"error": str(exc)}, status_code=exc.status)
        raise exc

    async def static(request: Request) -> Response:
        path = request.path_params["path"]
        if path == "api" or path.startswith("api/"):
            return JSONResponse({"error": "API not found"}, status_code=404)
        if dist is None:
            return JSONResponse(
                {"error": "浏览器界面尚未构建。请先运行 pnpm --dir web build。"},
                status_code=404,
            )
        root = await asyncio.to_thread(dist.resolve)
        candidate = await asyncio.to_thread((root / path).resolve)
        if not candidate.is_relative_to(root):
            return JSONResponse({"error": "Not found"}, status_code=404)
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
            return JSONResponse({"error": "Not found"}, status_code=404)
        index = dist / "index.html"
        if await asyncio.to_thread(index.is_file):
            return FileResponse(index, media_type="text/html", headers=_BROWSER_HEADERS)
        return JSONResponse({"error": "浏览器界面尚未构建。"}, status_code=404)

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
        exception_handlers={RequestError: request_error},
    )
    app.state.scout = scout
    return app
