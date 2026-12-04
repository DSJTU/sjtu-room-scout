from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from room_scout.campus import Building, CampusClient, CampusUnavailable
from room_scout.capacity import BuildingCapacity, RoomCapacity, save_capacity
from room_scout.store import MemoryState
from upstream import respond, upstream_client

NOW = datetime(2026, 12, 4, 8, 0, tzinfo=UTC)
SHANGHAI = Building(id=126, name="上院", campus_id=3, campus_name="闵行校区")


def stamp() -> str:
    return NOW.isoformat(timespec="seconds")


async def test_directory_week_and_snapshot_are_cached():
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return respond(request)

    client = upstream_client(handler)
    campuses = await client.directory()
    assert [(area.id, area.name) for area in campuses] == [
        (3, "闵行校区"),
        (662, "徐汇校区"),
    ]
    assert [building.id for building in campuses[0].buildings] == [126, 128]
    await client.directory()
    assert paths.count("/build/findAreaBuild") == 1
    assert await client.week() == 12
    assert await client.week() == 12
    assert paths.count("/course/findCurSemesterExt") == 1

    day = await client.building_day(
        SHANGHAI, today="2026-12-04", weekday=5, week=12, fetched_at=stamp()
    )
    assert [room.name for room in day.rooms] == ["上院100", "上院101", "上院102", "上院103"]
    assert day.course_data is True
    assert day.occupancy_data is True
    assert day.source_date == "2026-12-04"
    assert day.rooms[2].closed == frozenset({11, 12, 13, 14})
    assert day.rooms[3].study is True
    await client.building_day(SHANGHAI, today="2026-12-04", weekday=5, week=12, fetched_at=stamp())
    assert paths.count("/build/findBuildRoomType") == 1
    assert paths.count("/roomCloseState/findRoomAttrValueByCode") == 1


async def test_capacity_opens_the_session_once_and_is_reused():
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return respond(request)

    client = upstream_client(handler)
    day = await client.building_day(
        SHANGHAI,
        today="2026-12-04",
        weekday=5,
        week=12,
        fetched_at=stamp(),
        include_capacity=True,
    )
    assert {room.name: room.seats for room in day.rooms} == {
        "上院100": 301,
        "上院101": 62,
        "上院102": 40,
        "上院103": 31,
    }
    assert paths.count("/") == 1
    assert paths.count("/roomAttr/findRoomDetail") == 4
    await client.building_day(
        SHANGHAI,
        today="2026-12-04",
        weekday=5,
        week=12,
        fetched_at=stamp(),
        include_capacity=True,
    )
    assert paths.count("/roomAttr/findRoomDetail") == 4
    await client.building_day(
        SHANGHAI,
        today="2026-12-04",
        weekday=5,
        week=12,
        fetched_at=stamp(),
        include_capacity=True,
        refresh_capacity=True,
    )
    assert paths.count("/roomAttr/findRoomDetail") == 8


async def test_capacity_survives_a_new_client_through_the_state_store():
    store = MemoryState()
    calls = {"detail": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/roomAttr/findRoomDetail":
            calls["detail"] += 1
        return respond(request)

    first = CampusClient(
        client=httpx.AsyncClient(
            transport=httpx.MockTransport(handler), base_url="https://ids.sjtu.edu.cn"
        ),
        store=store,
        now=lambda: datetime(2026, 12, 4, 9, 0, tzinfo=UTC),
    )
    await first.building_day(
        SHANGHAI,
        today="2026-12-04",
        weekday=5,
        week=12,
        fetched_at=stamp(),
        include_capacity=True,
    )
    assert calls["detail"] == 4
    second = CampusClient(
        client=httpx.AsyncClient(
            transport=httpx.MockTransport(handler), base_url="https://ids.sjtu.edu.cn"
        ),
        store=store,
        now=lambda: datetime(2026, 12, 4, 9, 5, tzinfo=UTC),
    )
    day = await second.building_day(
        SHANGHAI,
        today="2026-12-04",
        weekday=5,
        week=12,
        fetched_at=stamp(),
        include_capacity=True,
    )
    assert calls["detail"] == 4
    assert day.rooms[0].seats == 301
    assert day.capacity_fetched_at is not None


async def test_a_rejected_detail_session_is_rebuilt_once():
    sessions = {"get": 0, "detail": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/" and request.method == "GET":
            sessions["get"] += 1
            return respond(request)
        if request.url.path == "/roomAttr/findRoomDetail":
            sessions["detail"] += 1
            if sessions["detail"] == 1:
                return httpx.Response(302, headers={"location": "/MIndex"})
            return respond(request)
        return respond(request)

    client = upstream_client(handler)
    day = await client.building_day(
        SHANGHAI,
        today="2026-12-04",
        weekday=5,
        week=12,
        fetched_at=stamp(),
        include_capacity=True,
    )
    assert sessions == {"get": 2, "detail": 5}
    assert day.rooms[0].seats == 301


async def test_a_broken_source_is_unavailable_not_empty():
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"code": 500, "msg": "失败", "data": None})

    client = upstream_client(handler)
    with pytest.raises(CampusUnavailable, match="错误响应"):
        await client.directory()

    def broken_day(request: httpx.Request) -> httpx.Response:
        if request.url.path in {
            "/build/findBuildRoomType",
            "/roomCloseState/findRoomAttrValueByCode",
        }:
            return httpx.Response(500, json={"code": 500})
        return respond(request)

    client = upstream_client(broken_day)
    with pytest.raises(CampusUnavailable):
        await client.building_day(
            SHANGHAI, today="2026-12-04", weekday=5, week=12, fetched_at=stamp()
        )


async def test_a_failed_directory_is_negatively_cached_and_logged(caplog):
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        if request.url.path == "/build/findAreaBuild":
            calls += 1
            return httpx.Response(200, json={"code": 500, "msg": "失败", "data": None})
        return respond(request)

    client = upstream_client(handler)
    with caplog.at_level(logging.WARNING, logger="room_scout.campus"):
        with pytest.raises(CampusUnavailable):
            await client.directory()
        with pytest.raises(CampusUnavailable):
            await client.directory()
    assert calls == 1
    assert "campus read failed key=directory" in caplog.text


async def test_capacity_failures_are_negatively_cached():
    calls = {"detail": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/roomAttr/findRoomDetail":
            calls["detail"] += 1
            return httpx.Response(500, json={"code": 500})
        return respond(request)

    client = upstream_client(handler)
    with pytest.raises(CampusUnavailable, match="座位数"):
        await client.capacity(SHANGHAI, (450, 451))
    with pytest.raises(CampusUnavailable, match="座位数"):
        await client.capacity(SHANGHAI, (450, 451))
    assert calls["detail"] == 2


async def test_building_day_timeout_is_negatively_cached():
    calls = 0

    async def slow_handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.1)
        return respond(request)

    client = CampusClient(
        client=httpx.AsyncClient(
            transport=httpx.MockTransport(slow_handler), base_url="https://ids.sjtu.edu.cn"
        )
    )
    with pytest.raises(CampusUnavailable, match="读取超时"):
        await client.building_day(
            SHANGHAI,
            today="2026-12-04",
            weekday=5,
            week=12,
            fetched_at=stamp(),
            timeout_seconds=0.01,
        )
    first_calls = calls
    assert first_calls > 0
    with pytest.raises(CampusUnavailable, match="读取超时"):
        await client.building_day(
            SHANGHAI,
            today="2026-12-04",
            weekday=5,
            week=12,
            fetched_at=stamp(),
            timeout_seconds=0.01,
        )
    assert calls == first_calls


async def test_partial_capacity_preserves_known_rooms_and_fetches_missing():
    calls = {"detail": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/roomAttr/findRoomDetail":
            calls["detail"] += 1
        return respond(request)

    client = upstream_client(handler)
    first = await client.capacity(SHANGHAI, (450,), partial=True)
    assert set(first.rooms) == {450}
    assert first.complete is False

    second = await client.capacity(SHANGHAI, (451,), partial=True)
    assert set(second.rooms) == {450, 451}
    assert second.complete is False
    assert calls["detail"] == 2

    third = await client.capacity(SHANGHAI, (450, 451), partial=True)
    assert calls["detail"] == 2

    # A full building read fills only the missing rooms.
    full = await client.capacity(SHANGHAI, (450, 451, 452, 453))
    assert full.complete is True
    assert calls["detail"] == 4
    await client.capacity(SHANGHAI, (450, 451, 452, 453))
    assert calls["detail"] == 4
    assert third.rooms[450].seats == 301
    assert first.rooms[450].fetched_at is not None


async def test_a_partial_refresh_does_not_rebless_stale_rooms():
    store = MemoryState()
    old = (NOW - timedelta(days=31)).isoformat()
    await save_capacity(
        store,
        126,
        BuildingCapacity(
            fetched_at=old,
            complete=True,
            rooms={
                450: RoomCapacity(301, fetched_at=old),
                451: RoomCapacity(62, fetched_at=old),
            },
        ),
    )
    calls = {"detail": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/roomAttr/findRoomDetail":
            calls["detail"] += 1
        return respond(request)

    client = CampusClient(
        client=httpx.AsyncClient(
            transport=httpx.MockTransport(handler), base_url="https://ids.sjtu.edu.cn"
        ),
        store=store,
        now=lambda: NOW,
    )
    first = await client.capacity(SHANGHAI, (450,), partial=True)
    assert calls["detail"] == 1
    assert first.rooms[451].fetched_at == old

    full = await client.capacity(SHANGHAI, (450, 451))
    assert calls["detail"] == 2
    assert full.complete is True
    assert full.rooms[451].fetched_at == NOW.isoformat(timespec="seconds")
    assert full.rooms[451].seats == 62


async def test_a_partial_capacity_failure_returns_cached_seats():
    calls = {"detail": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/roomAttr/findRoomDetail":
            calls["detail"] += 1
            if "roomId=452" in request.read().decode():
                return httpx.Response(500, json={"code": 500})
        return respond(request)

    client = upstream_client(handler)
    first = await client.capacity(SHANGHAI, (450, 452), partial=True)
    assert set(first.rooms) == {450}
    assert calls["detail"] == 2

    # Within the failure TTL the full read returns the cached 450 rather than
    # raising and making the board lose every seat.
    second = await client.capacity(SHANGHAI, (450, 452))
    assert set(second.rooms) == {450}
    assert second.complete is False
    assert calls["detail"] == 2


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"buildList": "not-a-list"},
        {"buildList": [None]},
        {"buildList": [{"id": "not-an-int", "name": "闵行校区"}]},
    ],
)
async def test_malformed_directory_payloads_are_unavailable(data):
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"code": 200, "data": data})

    client = upstream_client(handler)
    with pytest.raises(CampusUnavailable):
        await client.directory()


async def test_directory_single_flight_reads_upstream_once():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        if request.url.path == "/build/findAreaBuild":
            calls += 1
        return respond(request)

    client = upstream_client(handler)
    results = await asyncio.gather(*(client.directory() for _ in range(5)))
    assert len(results) == 5
    assert calls == 1


async def test_a_malformed_building_payload_is_unavailable():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/build/findBuildRoomType":
            return httpx.Response(200, json={"code": 200, "data": {}})
        return respond(request)

    client = upstream_client(handler)
    with pytest.raises(CampusUnavailable, match="格式已变化"):
        await client.building_day(
            SHANGHAI, today="2026-12-04", weekday=5, week=12, fetched_at=stamp()
        )
