"""Builders for the JSON contract.

Domain dataclasses remain snake_case and transport-free; every camelCase field
that reaches the browser is created here. Payload builders are pure so contract
tests can call them without an HTTP client.
"""

from __future__ import annotations

from room_scout.campus import Building, Campus
from room_scout.contract import (
    SOURCE_UNAVAILABLE,
    CampusArea,
    CampusBoard,
    CampusBuildingRef,
    CampusBuildingStatus,
    CampusCourseItem,
    CampusDirectory,
    CampusRoomMatch,
    CampusRoomRow,
    ClockData,
    ErrorCode,
    ErrorPayload,
    SectionSlot,
)
from room_scout.rooms import BuildingDay, Course, Match, RoomDay
from room_scout.sections import SECTIONS, clock_text


def sections_payload() -> list[SectionSlot]:
    return [
        {"index": item.index, "start": item.start_clock, "end": item.end_clock} for item in SECTIONS
    ]


def room_match_payload(match: Match) -> CampusRoomMatch:
    next_label = {
        "class": f"{clock_text(match.free_until)} 有课",
        "closed": f"{clock_text(match.free_until)} 闭楼",
        "end": "当日无后续安排",
    }[match.next_kind]
    return {
        "id": match.room.id,
        "name": match.room.name,
        "roomCode": match.room.room_code,
        "buildingId": match.building.id,
        "buildingName": match.building.name,
        "campusName": match.building.campus_name,
        "floor": match.room.floor,
        "occupancy": match.room.occupancy,
        "windowStart": clock_text(match.start),
        "windowEnd": clock_text(match.end),
        "freeUntil": clock_text(match.free_until),
        "freeMinutes": match.free_minutes,
        "nextKind": match.next_kind,
        "nextLabel": next_label,
        "nextCourse": match.next_course,
        "study": match.room.study,
        "seats": match.room.seats,
        "studySeats": match.room.study_seats,
        "roomType": match.room.room_type,
    }


def building_status(day: BuildingDay) -> CampusBuildingStatus:
    return {
        "id": day.id,
        "name": day.name,
        "campusId": day.campus_id,
        "campusName": day.campus_name,
        "roomCount": len(day.rooms),
        "courseData": day.course_data,
        "occupancyData": day.occupancy_data,
        "occupancyKnown": sum(1 for room in day.rooms if room.occupancy is not None),
        "capacityKnown": sum(1 for room in day.rooms if room.seats is not None),
        "fetchedAt": day.fetched_at,
        "sourceDate": day.source_date,
        "capacityFetchedAt": day.capacity_fetched_at,
        "error": None,
        "code": None,
    }


def failed_building_status(
    building_id: int,
    *,
    name: str,
    campus_id: int,
    campus_name: str,
    message: str,
    code: ErrorCode = SOURCE_UNAVAILABLE,
) -> CampusBuildingStatus:
    return {
        "id": building_id,
        "name": name,
        "campusId": campus_id,
        "campusName": campus_name,
        "roomCount": 0,
        "courseData": False,
        "occupancyData": False,
        "occupancyKnown": 0,
        "capacityKnown": 0,
        "fetchedAt": None,
        "sourceDate": None,
        "capacityFetchedAt": None,
        "error": message,
        "code": code,
    }


def _course_payload(course: Course) -> CampusCourseItem:
    return {
        "name": course.name,
        "teacher": course.teacher,
        "source": course.source,
        "start": course.start,
        "end": course.end,
        "weeks": course.weeks,
    }


def _room_row_payload(room: RoomDay) -> CampusRoomRow:
    return {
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
        "courses": [_course_payload(course) for course in room.courses],
    }


def board_payload(day: BuildingDay, *, week: int | None = None) -> CampusBoard:
    return {
        **building_status(day),
        "week": week,
        "sections": sections_payload(),
        "rooms": [_room_row_payload(room) for room in day.rooms],
    }


def empty_board(
    building_id: int,
    *,
    week: int | None,
    error: str,
    code: ErrorCode,
    building: Building | None = None,
) -> CampusBoard:
    return {
        "id": building.id if building is not None else building_id,
        "name": building.name if building is not None else "",
        "campusId": building.campus_id if building is not None else 0,
        "campusName": building.campus_name if building is not None else "",
        "roomCount": 0,
        "courseData": False,
        "occupancyData": False,
        "occupancyKnown": 0,
        "capacityKnown": 0,
        "fetchedAt": None,
        "sourceDate": None,
        "capacityFetchedAt": None,
        "week": week,
        "sections": sections_payload(),
        "rooms": [],
        "error": error,
        "code": code,
    }


def directory_payload(
    campuses: tuple[Campus, ...],
    *,
    error: str | None = None,
    code: ErrorCode | None = None,
) -> CampusDirectory:
    areas: list[CampusArea] = []
    for campus in campuses:
        buildings: list[CampusBuildingRef] = [
            {
                "id": building.id,
                "name": building.name,
                "campusId": campus.id,
                "campusName": campus.name,
            }
            for building in campus.buildings
        ]
        areas.append({"id": campus.id, "name": campus.name, "buildings": buildings})
    return {"campuses": areas, "error": error, "code": code}


def clock_payload(
    *,
    date: str,
    week: int | None,
    timezone: str,
    now: str,
    error: str | None = None,
    code: ErrorCode | None = None,
) -> ClockData:
    return {
        "date": date,
        "week": week,
        "timezone": timezone,
        "now": now,
        "sections": sections_payload(),
        "error": error,
        "code": code,
    }


def error_payload(message: str, code: ErrorCode) -> ErrorPayload:
    return {"error": message, "code": code}
