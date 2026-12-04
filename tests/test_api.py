from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from starlette.routing import Route

from room_scout.api import _run_or_disconnect, create_app
from upstream import respond, upstream_client

NOW = datetime(2026, 12, 4, 16, 0, tzinfo=ZoneInfo("Asia/Shanghai"))


def make_app(handler=respond, web_dist: Path | None = None):
    return create_app(
        client=upstream_client(handler),
        now=lambda: NOW,
        web_dist=web_dist,
    )


@asynccontextmanager
async def api(handler=respond, web_dist: Path | None = None) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=make_app(handler, web_dist))
    async with httpx.AsyncClient(transport=transport, base_url="http://scout.test") as http:
        yield http


async def test_health_clock_and_directory():
    async with api() as http:
        health = await http.get("/api/health")
        assert health.status_code == 200
        assert health.json() == {"ok": True}
        assert health.headers["cache-control"] == "no-store"

        clock = await http.get("/api/clock")
        assert clock.status_code == 200
        assert clock.json()["week"] == 12
        assert clock.json()["date"] == "2026-12-04"
        assert len(clock.json()["sections"]) == 14

        directory = await http.get("/api/directory")
        assert directory.status_code == 200
        assert [area["id"] for area in directory.json()["campuses"]] == [3, 662]


async def test_availability_returns_rooms_and_distinguishes_a_source_error():
    async with api() as http:
        response = await http.get(
            "/api/availability",
            params={
                "campuses": "3",
                "start": "16:00",
                "minutes": "120",
                "requireClassAfter": "1",
                "minFreeAfter": "20",
            },
        )
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        payload = response.json()
        assert [room["name"] for room in payload["rooms"]] == ["上院103", "上院101"]
        assert payload["window"] == {"start": "16:00", "end": "18:00"}
        assert payload["error"] is None


async def test_availability_rejects_bad_parameters_with_400():
    async with api() as http:
        for params, needle in [
            ({"minutes": "5"}, "minutes"),
            ({"start": "25:00"}, "start"),
            ({"roomKind": "lab"}, "roomKind"),
            ({"limit": "201"}, "limit"),
        ]:
            response = await http.get("/api/availability", params=params)
            assert response.status_code == 400
            assert needle in response.json()["error"]
            assert response.json()["code"] == "invalid_query"


async def test_availability_reports_a_source_failure_as_a_payload_error():
    def broken(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"code": 500, "msg": "失败", "data": None})

    async with api(broken) as http:
        response = await http.get("/api/availability", params={"start": "16:00"})
        assert response.status_code == 200
        payload = response.json()
        assert payload["error"] == "教学楼接口返回了错误响应"
        assert payload["code"] == "source_unavailable"
        assert payload["rooms"] == []
        assert payload["total"] == 0


async def test_board_serves_one_building_and_404_for_an_unknown_one():
    async with api() as http:
        response = await http.get("/api/board", params={"building": "126"})
        assert response.status_code == 200
        payload = response.json()
        assert payload["name"] == "上院"
        assert payload["roomCount"] == 4
        assert payload["rooms"][0]["seats"] == 301
        assert payload["sections"][0] == {"index": 1, "start": "08:00", "end": "08:45"}

        missing = await http.get("/api/board")
        assert missing.status_code == 400
        invalid = await http.get("/api/board", params={"building": "x"})
        assert invalid.status_code == 400
        unknown = await http.get("/api/board", params={"building": "999"})
        assert unknown.status_code == 404
        assert "找不到" in unknown.json()["error"]
        assert unknown.json()["code"] == "not_found"


async def test_a_disconnected_request_cancels_the_read():
    cancelled = False

    class Gone:
        async def is_disconnected(self) -> bool:
            return True

    async def slow() -> str:
        nonlocal cancelled
        try:
            await asyncio.sleep(5)
        except asyncio.CancelledError:
            cancelled = True
            raise
        return "finished"

    assert await _run_or_disconnect(Gone(), slow(), poll_seconds=0.001) is None
    assert cancelled


async def test_unexpected_errors_return_a_json_500():
    app = make_app()

    async def boom(_):
        raise RuntimeError("boom")

    app.routes.insert(-1, Route("/api/boom", boom))
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://scout.test") as http:
        response = await http.get("/api/boom")
    assert response.status_code == 500
    assert response.json() == {
        "error": "服务器内部错误。",
        "code": "internal_error",
    }
    assert response.headers["cache-control"] == "no-store"


async def test_static_serves_the_spa_and_hashed_assets(tmp_path: Path):
    assets = tmp_path / "assets"
    assets.mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>room scout</title>")
    (assets / "app-abcdefgh.js").write_text("console.log('scout');")
    async with api(web_dist=tmp_path) as http:
        page = await http.get("/")
        assert page.status_code == 200
        assert "room scout" in page.text
        assert "Content-Security-Policy" in page.headers
        assert page.headers["cache-control"] == "no-store"

        asset = await http.get("/assets/app-abcdefgh.js")
        assert asset.status_code == 200
        assert asset.headers["cache-control"].startswith("public, max-age=31536000")

        nested = await http.get("/some/spa/route")
        assert nested.status_code == 200
        assert "room scout" in nested.text

        missing = await http.get("/api/nope")
        assert missing.status_code == 404
        assert missing.json() == {"error": "API not found", "code": "not_found"}
        bare_api = await http.get("/api")
        assert bare_api.status_code == 404
        assert bare_api.json() == {"error": "API not found", "code": "not_found"}

        missing_asset = await http.get("/assets/missing.js")
        assert missing_asset.status_code == 404


async def test_static_explains_a_missing_browser_build(tmp_path: Path):
    async with api(web_dist=tmp_path) as http:
        response = await http.get("/")
        assert response.status_code == 404
        assert "尚未构建" in response.json()["error"]
