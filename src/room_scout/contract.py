"""The JSON wire contract shared by the API and the generated browser types.

Field names are camelCase because this is the boundary to the browser. The
definitions are intentionally explicit: scripts/generate_contract.py emits
``web/src/contract.ts`` from this module, and tests fail when the checked-in
generated file is stale.
"""

from __future__ import annotations

from typing import Literal, TypedDict

from room_scout.rooms import (
    CourseSource as CourseSource,
)
from room_scout.rooms import (
    NextKind as NextKind,
)
from room_scout.rooms import (
    RoomKind as RoomKind,
)
from room_scout.rooms import (
    RoomState as RoomState,
)

ErrorCode = Literal[
    "invalid_query",
    "not_found",
    "source_unavailable",
    "source_timeout",
    "internal_error",
]

INVALID_QUERY: ErrorCode = "invalid_query"
NOT_FOUND: ErrorCode = "not_found"
SOURCE_UNAVAILABLE: ErrorCode = "source_unavailable"
SOURCE_TIMEOUT: ErrorCode = "source_timeout"
INTERNAL_ERROR: ErrorCode = "internal_error"


class SectionSlot(TypedDict):
    index: int
    start: str
    end: str


class CampusWindow(TypedDict):
    start: str
    end: str


class CampusBuildingRef(TypedDict):
    id: int
    name: str
    campusId: int
    campusName: str


class CampusArea(TypedDict):
    id: int
    name: str
    buildings: list[CampusBuildingRef]


class CampusDirectory(TypedDict):
    campuses: list[CampusArea]
    error: str | None
    code: ErrorCode | None


class ClockData(TypedDict):
    date: str
    week: int | None
    timezone: str
    now: str
    sections: list[SectionSlot]
    error: str | None
    code: ErrorCode | None


class CampusRoomMatch(TypedDict):
    id: int
    name: str
    roomCode: str
    buildingId: int
    buildingName: str
    campusName: str
    floor: str
    occupancy: int | None
    windowStart: str
    windowEnd: str
    freeUntil: str
    freeMinutes: int
    nextKind: NextKind
    nextLabel: str
    nextCourse: str | None
    study: bool
    seats: int | None
    studySeats: int | None
    roomType: str | None


class CampusBuildingStatus(TypedDict):
    id: int
    name: str
    campusId: int
    campusName: str
    roomCount: int
    courseData: bool
    occupancyData: bool
    occupancyKnown: int
    capacityKnown: int
    fetchedAt: str | None
    sourceDate: str | None
    capacityFetchedAt: str | None
    error: str | None
    code: ErrorCode | None


class CampusAvailability(TypedDict):
    date: str
    week: int | None
    fetchedAt: str
    window: CampusWindow
    rooms: list[CampusRoomMatch]
    total: int
    truncated: bool
    buildings: list[CampusBuildingStatus]
    warnings: list[str]
    error: str | None
    code: ErrorCode | None


class CampusCourseItem(TypedDict):
    name: str
    teacher: str | None
    source: CourseSource
    start: int
    end: int
    weeks: str


class CampusRoomRow(TypedDict):
    id: int
    name: str
    roomCode: str
    floor: str
    occupancy: int | None
    study: bool
    seats: int | None
    studySeats: int | None
    roomType: str | None
    closed: list[int]
    states: list[RoomState]
    courses: list[CampusCourseItem]


class CampusBoard(TypedDict):
    id: int
    name: str
    campusId: int
    campusName: str
    roomCount: int
    courseData: bool
    occupancyData: bool
    occupancyKnown: int
    capacityKnown: int
    fetchedAt: str | None
    sourceDate: str | None
    capacityFetchedAt: str | None
    week: int | None
    sections: list[SectionSlot]
    rooms: list[CampusRoomRow]
    error: str | None
    code: ErrorCode | None


class ErrorPayload(TypedDict):
    error: str
    code: ErrorCode


# Ordered for the generated TypeScript file; dependencies appear first.
CONTRACT_EXPORTS = (
    "RoomKind",
    "RoomState",
    "CourseSource",
    "NextKind",
    "ErrorCode",
    "SectionSlot",
    "CampusWindow",
    "CampusBuildingRef",
    "CampusArea",
    "CampusDirectory",
    "ClockData",
    "CampusRoomMatch",
    "CampusBuildingStatus",
    "CampusAvailability",
    "CampusCourseItem",
    "CampusRoomRow",
    "CampusBoard",
    "ErrorPayload",
)
