from __future__ import annotations

import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest

from room_scout.query import NotFoundError, RequestError, parse_query
from room_scout.scout import Scout
from upstream import respond, upstream_client

NOW = datetime(2026, 12, 4, 16, 0, tzinfo=ZoneInfo("Asia/Shanghai"))


def scout(handler=respond) -> Scout:
    return Scout(upstream_client(handler), now=lambda: NOW)


def query(**params: str):
    return parse_query(params, NOW)


async def test_parse_query_defaults_to_a_two_hour_window_from_now():
    parsed = query()
    assert (parsed.start, parsed.end, parsed.minutes) == (16 * 60, 18 * 60, 120)
    assert parsed.min_free_after == 20
    assert parsed.require_class_after is True
    assert parsed.room_kind == "any"
    assert parsed.max_occupancy is None
    assert parsed.min_seats is None
    assert parsed.campuses == ()
    assert parsed.buildings == ()
    assert parsed.limit == 40


@pytest.mark.parametrize(
    ("params", "needle"),
    [
        ({"minutes": "5"}, "minutes"),
        ({"minutes": "481"}, "minutes"),
        ({"start": "25:00"}, "start"),
        ({"start": "8pm"}, "start"),
        ({"minutes": "120", "start": "23:30"}, "午夜"),
        ({"minFreeAfter": "241"}, "minFreeAfter"),
        ({"maxOccupancy": "501"}, "maxOccupancy"),
        ({"minSeats": "1001"}, "minSeats"),
        ({"limit": "0"}, "limit"),
        ({"limit": "201"}, "limit"),
        ({"roomKind": "lab"}, "roomKind"),
        ({"requireClassAfter": "maybe"}, "requireClassAfter"),
        ({"campuses": "3,x"}, "campuses"),
        ({"buildings": "126,x"}, "buildings"),
    ],
)
def test_parse_query_rejects_unusable_values(params, needle):
    with pytest.raises(RequestError, match=needle):
        query(**params)


def test_parse_query_reads_every_filter():
    parsed = query(
        campuses="3,662",
        buildings="126, 663",
        start="17:40",
        minutes="60",
        requireClassAfter="no",
        minFreeAfter="0",
        maxOccupancy="10",
        minSeats="100",
        roomKind="study",
        limit="5",
    )
    assert parsed.campuses == (3, 662)
    assert parsed.buildings == (126, 663)
    assert parsed.start == 17 * 60 + 40
    assert parsed.end == 18 * 60 + 40
    assert parsed.require_class_after is False
    assert parsed.min_free_after == 0
    assert parsed.max_occupancy == 10
    assert parsed.min_seats == 100
    assert parsed.room_kind == "study"
    assert parsed.limit == 5


async def test_availability_uses_the_saved_style_heuristic_and_reports_scope():
    payload = await scout().availability(query())
    assert payload["date"] == "2026-12-04"
    assert payload["week"] == 12
    assert payload["window"] == {"start": "16:00", "end": "18:00"}
    assert [room["name"] for room in payload["rooms"]] == [
        "上院103",
        "新上院100",
        "上院101",
    ]
    assert payload["rooms"][0]["study"] is True
    assert payload["rooms"][1]["nextCourse"] == "数据结构（张三）"
    assert payload["total"] == 3
    assert payload["truncated"] is False
    assert payload["error"] is None
    assert payload["code"] is None
    assert [item["name"] for item in payload["buildings"]] == ["上院", "中院", "新上院"]
    assert payload["buildings"][1]["courseData"] is False
    assert payload["warnings"] == []


async def test_margin_zero_reports_a_closure_as_the_next_state():
    payload = await scout().availability(
        query(campuses="3", requireClassAfter="0", minFreeAfter="0")
    )
    assert [room["name"] for room in payload["rooms"]] == ["上院103", "上院101", "上院102"]
    assert payload["rooms"][2]["nextKind"] == "closed"
    assert payload["rooms"][2]["nextLabel"] == "18:00 闭楼"
    assert payload["total"] == 3


async def test_windows_outside_the_published_sections_are_flagged():
    early = await scout().availability(
        query(campuses="3", start="07:00", minutes="60", requireClassAfter="0", minFreeAfter="0")
    )
    assert any("08:00 之前" in warning for warning in early["warnings"])
    late = await scout().availability(query(campuses="3", start="21:30", minutes="60"))
    assert any("22:00 之后" in warning for warning in late["warnings"])
    assert late["rooms"] == []


async def test_min_seats_fetches_capacity_and_excludes_unknown_rooms():
    payload = await scout().availability(
        query(campuses="3", start="10:00", minutes="60", minSeats="100")
    )
    assert [room["name"] for room in payload["rooms"]] == ["上院100"]
    assert payload["rooms"][0]["seats"] == 301
    assert payload["buildings"][0]["capacityKnown"] == 3
    assert payload["warnings"] == []


async def test_min_seats_reads_only_candidate_rooms():
    calls = {"detail": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/roomAttr/findRoomDetail":
            calls["detail"] += 1
        return respond(request)

    payload = await scout(handler).availability(
        query(
            campuses="3",
            requireClassAfter="0",
            minFreeAfter="0",
            minSeats="100",
        )
    )
    assert calls["detail"] == 3
    assert payload["total"] == 0
    assert payload["buildings"][0]["capacityKnown"] == 3


async def test_unknown_candidate_capacity_is_reported_and_excluded():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/roomAttr/findRoomDetail":
            return httpx.Response(500, json={"code": 500})
        return respond(request)

    payload = await scout(handler).availability(
        query(campuses="3", start="10:00", minutes="60", minSeats="100")
    )
    assert payload["total"] == 0
    assert payload["rooms"] == []
    assert any(
        "座位数暂时读不到" in warning and "上院" in warning for warning in payload["warnings"]
    )


async def test_room_kind_selects_the_registered_or_plain_catalogue():
    study = await scout().availability(query(campuses="3", roomKind="study"))
    plain = await scout().availability(
        query(campuses="3", roomKind="plain", requireClassAfter="0", minFreeAfter="0")
    )
    assert [room["name"] for room in study["rooms"]] == ["上院103"]
    assert "上院103" not in [room["name"] for room in plain["rooms"]]
    assert "上院101" in [room["name"] for room in plain["rooms"]]


async def test_a_building_failure_keeps_the_other_buildings_and_warns():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/build/findBuildRoomType" and b"buildId=128" in request.read():
            return httpx.Response(500, json={"code": 500})
        return respond(request)

    payload = await scout(handler).availability(
        query(campuses="3", requireClassAfter="0", minFreeAfter="0")
    )
    assert [room["name"] for room in payload["rooms"]] == ["上院103", "上院101", "上院102"]
    assert payload["error"] is None
    assert "部分教学楼暂时读不到：中院。" in payload["warnings"]
    failed = next(item for item in payload["buildings"] if item["name"] == "中院")
    assert failed["error"]
    assert failed["roomCount"] == 0


async def test_a_source_failure_is_a_payload_error_not_an_empty_result():
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"code": 500, "msg": "失败", "data": None})

    payload = await scout(handler).availability(query())
    assert payload["rooms"] == []
    assert payload["total"] == 0
    assert payload["buildings"] == []
    assert payload["error"] == "教学楼接口返回了错误响应"
    assert payload["code"] == "source_unavailable"


async def test_an_unknown_campus_is_a_request_error_and_an_unknown_building_is_404():
    with pytest.raises(RequestError, match="没有教学楼"):
        await scout().availability(query(campuses="999"))
    with pytest.raises(NotFoundError, match="找不到"):
        await scout().board(999)


async def test_board_returns_the_matrix_sections_and_seats():
    payload = await scout().board(126)
    assert payload["id"] == 126
    assert payload["name"] == "上院"
    assert payload["campusName"] == "闵行校区"
    assert payload["week"] == 12
    assert len(payload["sections"]) == 14
    assert payload["roomCount"] == 4
    assert payload["occupancyKnown"] == 4
    assert payload["capacityKnown"] == 4
    assert payload["courseData"] is True
    assert payload["error"] is None
    assert payload["code"] is None
    first = payload["rooms"][0]
    assert first["name"] == "上院100"
    assert first["seats"] == 301
    assert first["states"][8:10] == ["class", "class"]
    assert payload["rooms"][2]["closed"] == [11, 12, 13, 14]


async def test_board_reports_a_source_failure_with_a_complete_shape():
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"code": 500, "msg": "失败", "data": None})

    payload = await scout(handler).board(126)
    assert payload["id"] == 126
    assert payload["name"] == ""
    assert payload["rooms"] == []
    assert payload["week"] is None
    assert len(payload["sections"]) == 14
    assert payload["error"] == "教学楼接口返回了错误响应"
    assert payload["code"] == "source_unavailable"


async def test_clock_and_directory_distinguish_failure_from_empty():
    clock = await scout().clock()
    assert clock["week"] == 12
    assert clock["timezone"] == "Asia/Shanghai"
    assert clock["date"] == "2026-12-04"
    assert clock["error"] is None
    assert [item["start"] for item in clock["sections"]][:2] == ["08:00", "08:55"]

    directory = await scout().directory()
    assert [area["name"] for area in directory["campuses"]] == ["闵行校区", "徐汇校区"]
    assert directory["error"] is None

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"code": 500, "msg": "失败", "data": None})

    broken = scout(handler)
    broken_clock = await broken.clock()
    assert broken_clock["week"] is None
    assert broken_clock["error"] == "教学楼接口返回了错误响应"
    assert broken_clock["code"] == "source_unavailable"
    assert len(broken_clock["sections"]) == 14
    broken_directory = await broken.directory()
    assert broken_directory == {
        "campuses": [],
        "error": "教学楼接口返回了错误响应",
        "code": "source_unavailable",
    }


async def test_availability_times_out_with_a_structured_error(monkeypatch):
    async def slow_fetch(*args, **kwargs):
        await asyncio.sleep(1)
        return [], {}

    monkeypatch.setattr("room_scout.scout.fetch_days", slow_fetch)
    monkeypatch.setattr("room_scout.scout.AVAILABILITY_BUDGET_SECONDS", 0.01)
    payload = await scout().availability(query(campuses="3"))
    assert payload["code"] == "source_timeout"
    assert payload["error"] == "教室数据读取超时。"
    assert payload["rooms"] == []
    assert payload["window"] == {"start": "16:00", "end": "18:00"}


async def test_board_times_out_with_a_structured_error(monkeypatch):
    async def slow_building_day(*args, **kwargs):
        await asyncio.sleep(1)

    scout_instance = scout()
    monkeypatch.setattr(scout_instance.client, "building_day", slow_building_day)
    monkeypatch.setattr("room_scout.scout.BOARD_BUDGET_SECONDS", 0.01)
    payload = await scout_instance.board(126)
    assert payload["code"] == "source_timeout"
    assert payload["error"] == "教室数据读取超时。"
    assert payload["rooms"] == []
