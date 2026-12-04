"""Normalize campus classroom responses into one day of room states.

The campus API publishes a room's courses for the current day and a separate
open/closed map. Courses must still be filtered by the current week and
weekday: the day parameter is ignored upstream and a building can list a course
that does not meet this week.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Any, Literal

from room_scout.capacity import BuildingCapacity
from room_scout.sections import (
    DAY_END_MINUTES,
    SECTIONS,
    clock_text,
    window_sections,
)

RoomState = Literal["class", "closed", "free"]
CourseSource = Literal["course", "graduate", "borrowed"]
NextKind = Literal["class", "closed", "end"]
RoomKind = Literal["any", "study", "plain"]

_SOURCE_LABELS: dict[str, CourseSource] = {
    "本": "course",
    "研": "graduate",
    "借": "borrowed",
}
_DIGITS = re.compile(r"\d+")


@dataclass(frozen=True)
class Course:
    name: str
    teacher: str | None
    source: CourseSource
    start: int
    end: int
    weeks: str

    @property
    def label(self) -> str:
        return self.name if self.teacher is None else f"{self.name}（{self.teacher}）"


@dataclass(frozen=True)
class RoomDay:
    id: int
    name: str
    room_code: str
    floor: str
    occupancy: int | None
    courses: tuple[Course, ...]
    closed: frozenset[int]
    states: tuple[RoomState, ...]
    # `freeRoom=1` is the university's registered self-study room list. Those
    # rooms stay open at night, which is why they do not need a later class to
    # prove the room will not be locked early.
    study: bool = False
    seats: int | None = None
    study_seats: int | None = None
    room_type: str | None = None

    def state(self, section: int) -> RoomState:
        return self.states[section - 1]

    def course_at(self, section: int) -> Course | None:
        for course in self.courses:
            if course.start <= section <= course.end:
                return course
        return None


@dataclass(frozen=True)
class BuildingDay:
    id: int
    name: str
    campus_id: int
    campus_name: str
    rooms: tuple[RoomDay, ...]
    course_data: bool
    occupancy_data: bool
    fetched_at: str
    source_date: str | None = None
    capacity_fetched_at: str | None = None

    def summary(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "campusId": self.campus_id,
            "campusName": self.campus_name,
            "roomCount": len(self.rooms),
            "courseData": self.course_data,
            "occupancyData": self.occupancy_data,
            "occupancyKnown": sum(1 for room in self.rooms if room.occupancy is not None),
            "capacityKnown": sum(1 for room in self.rooms if room.seats is not None),
            "fetchedAt": self.fetched_at,
            "sourceDate": self.source_date,
            "capacityFetchedAt": self.capacity_fetched_at,
        }


def with_capacity(day: BuildingDay, capacity: BuildingCapacity) -> BuildingDay:
    """Attach cached seats to a day snapshot without touching the daily cache."""
    rooms = tuple(
        replace(
            room,
            seats=capacity.rooms[room.id].seats if room.id in capacity.rooms else None,
            study_seats=capacity.rooms[room.id].study_seats if room.id in capacity.rooms else None,
            room_type=capacity.rooms[room.id].room_type if room.id in capacity.rooms else None,
        )
        for room in day.rooms
    )
    return replace(day, rooms=rooms, capacity_fetched_at=capacity.fetched_at)


def _int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    return None


def weeks_of(text: Any) -> frozenset[int]:
    if not isinstance(text, str):
        return frozenset()
    return frozenset(int(match) for match in _DIGITS.findall(text))


def _course(raw: dict[str, Any]) -> Course | None:
    start = _int(raw.get("startSection"))
    end = _int(raw.get("endSection"))
    if start is None or end is None or not 1 <= start <= end <= len(SECTIONS):
        return None
    teacher = (raw.get("teacherName") or "").strip() or None
    org = (raw.get("orgName") or "").strip() or None
    source = _SOURCE_LABELS.get(str(raw.get("sjly") or ""), "course")
    name = (raw.get("courseName") or "").strip()
    if not name or name == "其它":
        name = org or ("借用" if source == "borrowed" else "课程")
    first_week = _int(raw.get("startWeek"))
    last_week = _int(raw.get("endWeek"))
    weeks = f"{first_week}–{last_week}" if first_week is not None and last_week is not None else ""
    return Course(name=name, teacher=teacher, source=source, start=start, end=end, weeks=weeks)


def closed_sections(rows: list[dict[str, Any]]) -> dict[str, frozenset[int]]:
    """Map a room name to the sections it is not open for, from roomCloseState."""
    result: dict[str, frozenset[int]] = {}
    for row in rows:
        if str(row.get("type")) != "0":
            continue
        name = row.get("roomName")
        if not isinstance(name, str) or not name:
            continue
        closed: set[int] = set()
        section_map = row.get("sectionMap")
        if isinstance(section_map, dict):
            for key, value in section_map.items():
                index = _int(key)
                if index is not None and 1 <= index <= len(SECTIONS) and _int(value) == 0:
                    closed.add(index)
        elif isinstance(row.get("closeSections"), str):
            closed.update(weeks_of(row["closeSections"]))
        result[name] = frozenset(closed)
    return result


def normalize_building(
    raw: dict[str, Any],
    close_rows: list[dict[str, Any]],
    *,
    week: int | None,
    weekday: int,
) -> tuple[tuple[RoomDay, ...], bool, bool]:
    """Return the building's rooms plus whether courses and occupancy exist."""
    closed_by_room = closed_sections(close_rows)
    course_data = False
    occupancy_data = False
    ordered: list[tuple[int, int, RoomDay]] = []
    for floor_index, floor in enumerate(raw.get("floorList") or []):
        if not isinstance(floor, dict):
            continue
        floor_name = str(floor.get("name") or "")
        occupancy: dict[int, int] = {}
        if "roomStuNumbs" in floor:
            occupancy_data = True
            for item in floor.get("roomStuNumbs") or []:
                if isinstance(item, dict):
                    room_id = _int(item.get("roomId"))
                    count = _int(item.get("actualStuNum"))
                    if room_id is not None and count is not None:
                        occupancy[room_id] = count
        for room_index, child in enumerate(floor.get("children") or []):
            if not isinstance(child, dict):
                continue
            room_id = _int(child.get("id") or child.get("nodeId"))
            name = str(child.get("name") or "").strip()
            if room_id is None or not name:
                continue
            if "roomCourseList" in child:
                course_data = True
            seen: set[tuple[str, int, int]] = set()
            courses: list[Course] = []
            for entry in child.get("roomCourseList") or []:
                if not isinstance(entry, dict):
                    continue
                if week is not None and week not in weeks_of(entry.get("assignedWeeks")):
                    continue
                if _int(entry.get("dayinweek")) not in (None, weekday):
                    continue
                course = _course(entry)
                if course is None:
                    continue
                identity = (course.name, course.start, course.end)
                if identity in seen:
                    continue
                seen.add(identity)
                courses.append(course)
            courses.sort(key=lambda item: (item.start, item.end, item.name))
            closed = closed_by_room.get(name, frozenset())
            states: list[RoomState] = []
            for item in SECTIONS:
                if item.index in closed:
                    states.append("closed")
                elif any(course.start <= item.index <= course.end for course in courses):
                    states.append("class")
                else:
                    states.append("free")
            ordered.append(
                (
                    floor_index,
                    room_index,
                    RoomDay(
                        id=room_id,
                        name=name,
                        room_code=str(child.get("roomCode") or ""),
                        floor=floor_name,
                        occupancy=occupancy.get(room_id),
                        courses=tuple(courses),
                        closed=closed,
                        states=tuple(states),
                        study=str(child.get("freeRoom") or "") == "1",
                    ),
                )
            )
    ordered.sort(key=lambda item: (item[0], item[1]))
    return tuple(room for _, _, room in ordered), course_data, occupancy_data


@dataclass(frozen=True)
class Query:
    start: int
    end: int
    min_free_after: int = 0
    require_class_after: bool = False
    max_occupancy: int | None = None
    buildings: frozenset[int] | None = None
    kind: RoomKind = "any"
    min_seats: int | None = None


@dataclass(frozen=True)
class Match:
    building: BuildingDay
    room: RoomDay
    start: int
    end: int
    free_until: int
    free_minutes: int
    next_kind: NextKind
    next_course: str | None

    def payload(self) -> dict[str, Any]:
        next_label = {
            "class": f"{clock_text(self.free_until)} 有课",
            "closed": f"{clock_text(self.free_until)} 闭楼",
            "end": "当日无后续安排",
        }[self.next_kind]
        return {
            "id": self.room.id,
            "name": self.room.name,
            "roomCode": self.room.room_code,
            "buildingId": self.building.id,
            "buildingName": self.building.name,
            "campusName": self.building.campus_name,
            "floor": self.room.floor,
            "occupancy": self.room.occupancy,
            "windowStart": clock_text(self.start),
            "windowEnd": clock_text(self.end),
            "freeUntil": clock_text(self.free_until),
            "freeMinutes": self.free_minutes,
            "nextKind": self.next_kind,
            "nextLabel": next_label,
            "nextCourse": self.next_course,
            "study": self.room.study,
            "seats": self.room.seats,
            "studySeats": self.room.study_seats,
            "roomType": self.room.room_type,
        }


def room_match(building: BuildingDay, room: RoomDay, query: Query) -> Match | None:
    """Check one room against a minute window; None means it does not qualify."""
    if query.kind == "study" and not room.study:
        return None
    if query.kind == "plain" and room.study:
        return None
    for item in window_sections(query.start, query.end):
        if room.state(item.index) != "free":
            return None
    following = next(
        (item for item in SECTIONS if item.start >= query.end and room.state(item.index) != "free"),
        None,
    )
    free_until = following.start if following is not None else DAY_END_MINUTES
    free_minutes = free_until - query.end
    if free_minutes < query.min_free_after:
        return None
    if following is None:
        next_kind: NextKind = "end"
        next_course = None
    elif room.state(following.index) == "closed":
        next_kind = "closed"
        next_course = None
    else:
        course = room.course_at(following.index)
        next_kind = "class"
        next_course = course.label if course is not None else None
    # A registered self-study room is open at night by policy, so "a class must
    # follow" would only filter out the best rooms. A closure is still a
    # closure: the room is not open to the end of the day.
    if query.require_class_after and next_kind != "class":
        if not (room.study and next_kind == "end"):
            return None
    if query.max_occupancy is not None:
        if room.occupancy is None or room.occupancy > query.max_occupancy:
            return None
    if query.min_seats is not None:
        if room.seats is None or room.seats < query.min_seats:
            return None
    return Match(
        building=building,
        room=room,
        start=query.start,
        end=query.end,
        free_until=free_until,
        free_minutes=free_minutes,
        next_kind=next_kind,
        next_course=next_course,
    )


def match_rooms(buildings: list[BuildingDay], query: Query) -> tuple[list[Match], int]:
    """All qualifying rooms, quietest first, plus the untruncated count."""
    matches: list[Match] = []
    for building in buildings:
        if query.buildings is not None and building.id not in query.buildings:
            continue
        # A building with no course rows would look permanently free; it is a
        # source gap, not availability, so it never enters filtered results.
        if not building.course_data:
            continue
        for room in building.rooms:
            match = room_match(building, room, query)
            if match is not None:
                matches.append(match)
    matches.sort(
        key=lambda item: (
            not item.room.study,
            item.room.occupancy is None,
            item.room.occupancy if item.room.occupancy is not None else 0,
            -item.free_minutes,
            item.building.name,
            item.room.name,
        )
    )
    return matches, len(matches)


def board_payload(building: BuildingDay) -> dict[str, Any]:
    """One building's floor x section matrix for the full-information view."""
    return {
        **building.summary(),
        "rooms": [
            {
                "id": room.id,
                "name": room.name,
                "roomCode": room.room_code,
                "floor": room.floor,
                "occupancy": room.occupancy,
                "study": room.study,
                "seats": room.seats,
                "studySeats": room.study_seats,
                "roomType": room.room_type,
                "closed": sorted(room.closed),
                "states": list(room.states),
                "courses": [
                    {
                        "name": course.name,
                        "teacher": course.teacher,
                        "source": course.source,
                        "start": course.start,
                        "end": course.end,
                        "weeks": course.weeks,
                    }
                    for course in room.courses
                ],
            }
            for room in building.rooms
        ],
    }
