from __future__ import annotations

from typing import Any

import pytest

from room_scout import parse_clock
from room_scout.payloads import board_payload, room_match_payload
from room_scout.rooms import (
    BuildingDay,
    Query,
    closed_sections,
    match_rooms,
    normalize_building,
    room_match,
    weeks_of,
)


def course(
    name: str,
    start: int,
    end: int,
    *,
    weeks: tuple[int, int] = (1, 16),
    day: int = 5,
    source: str = "本",
    teacher: str | None = "张三",
    org: str | None = None,
) -> dict[str, Any]:
    first, last = weeks
    return {
        "courseName": name,
        "startSection": start,
        "endSection": end,
        "startWeek": first,
        "endWeek": last,
        "assignedWeeks": ",".join(str(week) for week in range(first, last + 1)),
        "dayinweek": day,
        "sjly": source,
        "teacherName": teacher,
        "orgName": org,
    }


def raw_room(
    room_id: int,
    name: str,
    courses: list[dict[str, Any]] | None,
    *,
    occupancy: int | None = None,
    study: bool = False,
) -> dict[str, Any]:
    room: dict[str, Any] = {
        "id": room_id,
        "name": name,
        "roomCode": f"SY{room_id}",
        "freeRoom": "1" if study else "0",
    }
    if courses is not None:
        room["roomCourseList"] = courses
    if occupancy is not None:
        room["_occupancy"] = occupancy
    return room


def build(
    rooms: list[dict[str, Any]],
    close: list[dict[str, Any]] | None = None,
    *,
    week: int | None = 12,
    weekday: int = 5,
) -> BuildingDay:
    floors: list[dict[str, Any]] = []
    by_floor: dict[str, list[dict[str, Any]]] = {}
    for room in rooms:
        by_floor.setdefault("上院一层", []).append(room)
    for floor_name, children in by_floor.items():
        numbers = []
        for child in children:
            if "_occupancy" in child:
                numbers.append({"roomId": child["id"], "actualStuNum": child.pop("_occupancy")})
        floor: dict[str, Any] = {"name": floor_name, "children": children}
        if numbers:
            floor["roomStuNumbs"] = numbers
        floors.append(floor)
    normalized, course_data, occupancy_data = normalize_building(
        {"floorList": floors}, close or [], week=week, weekday=weekday
    )
    return BuildingDay(
        id=126,
        name="上院",
        campus_id=3,
        campus_name="闵行校区",
        rooms=normalized,
        course_data=course_data,
        occupancy_data=occupancy_data,
        fetched_at="2026-12-04T13:00:00+08:00",
        source_date="2026-12-04",
    )


def window(start: str, end: str, **kwargs: Any) -> Query:
    return Query(start=parse_clock(start), end=parse_clock(end), **kwargs)


def days_courses(day: BuildingDay) -> list[str]:
    return [course.name for room in day.rooms for course in room.courses]


def test_courses_are_filtered_by_week_and_weekday():
    rooms = [
        raw_room(1, "上院100", [course("高数", 9, 10)]),
        raw_room(2, "上院101", [course("线代", 9, 10, weeks=(1, 8))]),
        raw_room(3, "上院102", [course("英语", 9, 10, day=4)]),
    ]
    day = build(rooms)
    states = {room.name: room.states[8] for room in day.rooms}
    assert states == {"上院100": "class", "上院101": "free", "上院102": "free"}
    assert days_courses(day) == ["高数"]


def test_closure_wins_over_a_scheduled_section():
    close = [
        {
            "type": "0",
            "roomName": "上院100",
            "roomDm": "SY100",
            "date": "2026-12-04",
            "sectionMap": {str(index): (0 if index >= 11 else 1) for index in range(1, 15)},
        },
        {"type": "-1", "roomName": None, "sectionMap": None},
    ]
    day = build([raw_room(1, "上院100", [course("晚课", 11, 12)])], close)
    room = day.rooms[0]
    assert room.closed == frozenset({11, 12, 13, 14})
    assert room.states[10] == "closed"
    assert closed_sections(close)["上院100"] == frozenset({11, 12, 13, 14})


def test_borrowed_rooms_use_their_organisation_and_keep_their_source():
    day = build(
        [
            raw_room(
                1,
                "上院100",
                [
                    course("其它", 9, 10, source="借", teacher=None, org="巴黎卓越工程师学院"),
                    course("高等数学", 11, 12, source="研", teacher="李四"),
                ],
            )
        ]
    )
    courses = day.rooms[0].courses
    assert [(item.name, item.source, item.teacher) for item in courses] == [
        ("巴黎卓越工程师学院", "borrowed", None),
        ("高等数学", "graduate", "李四"),
    ]
    assert [item.weeks for item in courses] == ["1–16", "1–16"]
    assert weeks_of("1,2,3") == frozenset({1, 2, 3})


def test_a_room_must_be_free_for_the_whole_window_plus_the_margin():
    day = build(
        [
            raw_room(1, "上院100", [course("晚课", 11, 12)], occupancy=5),
            raw_room(2, "上院101", [course("下午课", 9, 9)], occupancy=8),
        ]
    )
    rooms = {room.name: room for room in day.rooms}
    matches, _ = match_rooms([day], window("16:00", "17:40", min_free_after=20))
    assert [match.room.name for match in matches] == ["上院100"]
    assert matches[0].free_until == parse_clock("18:00")
    assert matches[0].free_minutes == 20
    assert room_match_payload(matches[0])["nextLabel"] == "18:00 有课"
    assert room_match(day, rooms["上院101"], window("16:00", "17:40")) is None
    # One extra minute of margin and the room no longer qualifies.
    assert room_match(day, rooms["上院100"], window("16:00", "17:40", min_free_after=21)) is None


def test_require_class_after_rejects_closed_and_end_of_day():
    close = [
        {
            "type": "0",
            "roomName": "上院100",
            "date": "2026-12-04",
            "sectionMap": {str(index): (0 if index >= 11 else 1) for index in range(1, 15)},
        }
    ]
    day = build(
        [
            raw_room(1, "上院100", [], occupancy=5),
            raw_room(2, "上院101", [course("晚课", 13, 13)], occupancy=5),
        ],
        close,
    )
    rooms = {room.name: room for room in day.rooms}
    assert (
        room_match(day, rooms["上院100"], window("16:00", "17:40", min_free_after=20)) is not None
    )
    assert (
        room_match(
            day,
            rooms["上院100"],
            window("16:00", "17:40", min_free_after=20, require_class_after=True),
        )
        is None
    )
    match = room_match(
        day,
        rooms["上院101"],
        window("16:00", "17:40", min_free_after=20, require_class_after=True),
    )
    assert match is not None
    assert match.next_kind == "class"
    assert match.next_course == "晚课（张三）"
    assert match.free_minutes == parse_clock("20:00") - parse_clock("17:40")


def test_the_end_of_the_day_is_not_a_class():
    day = build([raw_room(1, "上院100", [], occupancy=5)])
    match = room_match(
        day, day.rooms[0], window("20:00", "21:00", min_free_after=0, require_class_after=True)
    )
    assert match is None
    plain = room_match(day, day.rooms[0], window("20:00", "21:00", min_free_after=0))
    assert plain is not None
    assert (plain.next_kind, plain.free_minutes) == (
        "end",
        parse_clock("22:00") - parse_clock("21:00"),
    )


def test_buildings_without_course_data_never_match():
    day = build([raw_room(1, "上院100", None, occupancy=0)])
    assert day.course_data is False
    matches, total = match_rooms([day], window("16:00", "17:40"))
    assert (matches, total) == ([], 0)
    payload = board_payload(day)
    assert payload["courseData"] is False
    assert payload["roomCount"] == 1
    assert payload["rooms"][0]["states"] == ["free"] * 14


def test_occupancy_filter_and_quietest_first():
    day = build(
        [
            raw_room(1, "上院100", [], occupancy=30),
            raw_room(2, "上院101", [], occupancy=4),
            raw_room(3, "上院102", []),
        ]
    )
    matches, _ = match_rooms([day], window("16:00", "17:40"))
    assert [match.room.name for match in matches] == ["上院101", "上院100", "上院102"]
    limited, _ = match_rooms([day], window("16:00", "17:40", max_occupancy=10))
    assert [match.room.name for match in limited] == ["上院101"]


def test_duplicate_course_rows_collapse():
    entry = course("高数", 9, 10)
    day = build([raw_room(1, "上院100", [entry, dict(entry, cid=99)])])
    assert len(day.rooms[0].courses) == 1


def test_study_rooms_are_registered_and_sorted_first():
    day = build(
        [
            raw_room(1, "上院100", [], occupancy=2),
            raw_room(2, "上院101", [], occupancy=9, study=True),
        ]
    )
    assert [room.study for room in day.rooms] == [False, True]
    matches, _ = match_rooms([day], window("16:00", "17:40"))
    assert [match.room.name for match in matches] == ["上院101", "上院100"]
    assert room_match_payload(matches[0])["study"] is True
    assert room_match_payload(matches[1])["study"] is False


def test_a_study_room_does_not_need_a_later_class():
    day = build(
        [
            raw_room(1, "上院100", [], occupancy=2),
            raw_room(2, "上院101", [], occupancy=9, study=True),
        ]
    )
    rooms = {room.name: room for room in day.rooms}
    query = window("16:00", "17:40", min_free_after=20, require_class_after=True)
    matches, _ = match_rooms([day], query)
    assert [match.room.name for match in matches] == ["上院101"]
    assert room_match(day, rooms["上院100"], query) is None


def test_room_kind_selects_the_registered_or_the_plain_catalogue():
    day = build(
        [
            raw_room(1, "上院100", [], occupancy=2),
            raw_room(2, "上院101", [], occupancy=9, study=True),
        ]
    )
    study, _ = match_rooms([day], window("16:00", "17:40", kind="study"))
    plain, _ = match_rooms([day], window("16:00", "17:40", kind="plain"))
    everything, _ = match_rooms([day], window("16:00", "17:40", kind="any"))
    assert [match.room.name for match in study] == ["上院101"]
    assert [match.room.name for match in plain] == ["上院100"]
    assert len(everything) == 2


def test_board_reports_study_flags_and_occupancy_coverage():
    day = build(
        [
            raw_room(1, "上院100", [], occupancy=4),
            raw_room(2, "上院101", []),
        ]
    )
    payload = board_payload(day)
    assert payload["occupancyKnown"] == 1
    assert payload["roomCount"] == 2
    assert payload["rooms"][0]["occupancy"] == 4
    assert payload["rooms"][1]["occupancy"] is None
    assert payload["rooms"][1]["study"] is False


def test_a_study_room_still_loses_to_a_closure():
    close = [
        {
            "type": "0",
            "roomName": "上院101",
            "date": "2026-12-04",
            "sectionMap": {str(index): (0 if index >= 11 else 1) for index in range(1, 15)},
        }
    ]
    day = build([raw_room(2, "上院101", [], occupancy=9, study=True)], close)
    query = window("16:00", "17:40", min_free_after=20, require_class_after=True)
    assert room_match(day, day.rooms[0], query) is None


def test_room_state_rejects_a_section_outside_the_timetable():
    day = build([raw_room(1, "上院100", [])])
    room = day.rooms[0]
    assert room.state(1) == "free"
    with pytest.raises(IndexError):
        room.state(0)
    with pytest.raises(IndexError):
        room.state(15)
