from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import room_scout.contract as contract
import room_scout.rooms as rooms
from room_scout.campus import Building, Campus
from room_scout.contract import (
    SOURCE_UNAVAILABLE,
    CampusAvailability,
    CampusBoard,
    CampusBuildingStatus,
    CampusDirectory,
    CampusRoomMatch,
    ClockData,
    ErrorPayload,
)
from room_scout.contract_gen import TARGET, render_contract
from room_scout.payloads import (
    board_payload,
    building_status,
    clock_payload,
    directory_payload,
    empty_board,
    error_payload,
    failed_building_status,
    room_match_payload,
)
from room_scout.query import parse_query
from room_scout.rooms import BuildingDay, Query, RoomDay, room_match
from room_scout.scout import Scout
from upstream import upstream_client

NOW = datetime(2026, 12, 4, 16, 0, tzinfo=ZoneInfo("Asia/Shanghai"))


def day() -> BuildingDay:
    room = RoomDay(
        id=450,
        name="上院100",
        room_code="SY100",
        floor="上院一层",
        occupancy=4,
        courses=(),
        closed=frozenset(),
        states=("free",) * 14,
        study=True,
        seats=62,
        study_seats=31,
        room_type="多媒体教室",
    )
    return BuildingDay(
        id=126,
        name="上院",
        campus_id=3,
        campus_name="闵行校区",
        rooms=(room,),
        course_data=True,
        occupancy_data=True,
        fetched_at="2026-12-04T16:00:00+08:00",
        source_date="2026-12-04",
        capacity_fetched_at="2026-12-01T00:00:00+00:00",
    )


def test_room_and_building_payloads_match_the_contract():
    building = day()
    match = room_match(building, building.rooms[0], Query(start=16 * 60, end=18 * 60))
    assert match is not None
    assert set(room_match_payload(match)) == set(CampusRoomMatch.__annotations__)
    assert set(building_status(building)) == set(CampusBuildingStatus.__annotations__)


def test_board_failure_and_directory_payloads_match_the_contract():
    building = day()
    assert set(board_payload(building, week=12)) == set(CampusBoard.__annotations__)
    assert set(empty_board(126, week=12, error="不可用", code=SOURCE_UNAVAILABLE)) == set(
        CampusBoard.__annotations__
    )
    assert set(
        failed_building_status(
            126,
            name="上院",
            campus_id=3,
            campus_name="闵行校区",
            message="不可用",
        )
    ) == set(CampusBuildingStatus.__annotations__)
    campus = Campus(
        id=3,
        name="闵行校区",
        buildings=(Building(id=126, name="上院", campus_id=3, campus_name="闵行校区"),),
    )
    assert set(directory_payload((campus,))) == set(CampusDirectory.__annotations__)
    assert set(
        clock_payload(date="2026-12-04", week=12, timezone="Asia/Shanghai", now="now")
    ) == set(ClockData.__annotations__)
    assert set(error_payload("bad", "invalid_query")) == set(ErrorPayload.__annotations__)


async def test_availability_payloads_match_the_contract():
    scout = Scout(upstream_client(), now=lambda: NOW)
    payload = await scout.availability(parse_query({"campuses": "3"}, NOW))
    assert set(payload) == set(CampusAvailability.__annotations__)
    assert set(payload["rooms"][0]) == set(CampusRoomMatch.__annotations__)
    assert set(payload["buildings"][0]) == set(CampusBuildingStatus.__annotations__)


def test_generated_browser_contract_is_current():
    rendered = render_contract()
    assert TARGET.read_text(encoding="utf-8") == rendered
    assert "\r" not in rendered


def test_contract_literals_are_the_domain_literals():
    assert contract.RoomKind is rooms.RoomKind
    assert contract.RoomState is rooms.RoomState
    assert contract.CourseSource is rooms.CourseSource
    assert contract.NextKind is rooms.NextKind
