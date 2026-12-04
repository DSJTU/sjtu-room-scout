"""Room capacity (seats) for one building.

``roomAttr/findRoomDetail`` needs an anonymous session cookie and one request
per room, but each request is cheap and the numbers change at most between
terms. A building's seats are therefore cached in the local state store for 30
days and refreshed on demand. Unknown capacity stays unknown: it is never zero.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from room_scout.store import StateStore

CAPACITY_KEY = "campus.capacity.{building_id}"
CAPACITY_TTL = timedelta(days=30)
# A row that is missing some rooms is retried much sooner than a complete one.
CAPACITY_RETRY_TTL = timedelta(hours=1)
INFO_SEATS = "INFO-JS-ZWS"
INFO_EXAM_SEATS = "INFO-JS-KWS"
INFO_STUDY_SEATS = "INFO-JS-ZXW"


@dataclass(frozen=True)
class RoomCapacity:
    seats: int | None
    exam_seats: int | None = None
    study_seats: int | None = None
    room_type: str | None = None


@dataclass(frozen=True)
class BuildingCapacity:
    fetched_at: str
    complete: bool
    rooms: dict[int, RoomCapacity]

    @property
    def known(self) -> int:
        return sum(1 for room in self.rooms.values() if room.seats is not None)


def _int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    return None


def _text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    return value.strip() or None


def parse_detail(data: Any, room_id: int) -> RoomCapacity | None:
    """One ``findRoomDetail`` payload -> capacity, or None when it is not a room.

    Floor and campus nodes answer the same endpoint with a ``type`` other than
    ``"5"``; they must not be stored as rooms without seats.
    """
    if not isinstance(data, dict):
        return None
    build = data.get("build")
    if not isinstance(build, dict):
        return None
    if str(build.get("type") or "") != "5" or _int(build.get("id")) != room_id:
        return None
    values: dict[str, str] = {}
    for item in data.get("roomAttrList") or []:
        if isinstance(item, dict) and isinstance(item.get("code"), str):
            value = item.get("value")
            if isinstance(value, str):
                values[item["code"]] = value
            elif isinstance(value, int) and not isinstance(value, bool):
                values[item["code"]] = str(value)
    room_type = _text(build.get("roomTypeNames"))
    if room_type is None and not values:
        return None
    return RoomCapacity(
        seats=_int(values.get(INFO_SEATS)),
        exam_seats=_int(values.get(INFO_EXAM_SEATS)),
        study_seats=_int(values.get(INFO_STUDY_SEATS)),
        room_type=room_type,
    )


def is_fresh(fetched_at: str, complete: bool, now: datetime) -> bool:
    try:
        stamp = datetime.fromisoformat(fetched_at.replace("Z", "+00:00"))
    except ValueError:
        return False
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=UTC)
    age = now - stamp.astimezone(UTC)
    if age < timedelta(0):
        age = timedelta(0)
    return age <= (CAPACITY_TTL if complete else CAPACITY_RETRY_TTL)


def merge(
    previous: BuildingCapacity | None,
    fetched: dict[int, RoomCapacity],
    room_ids: tuple[int, ...],
    fetched_at: str,
    *,
    partial: bool = False,
) -> BuildingCapacity:
    """Combine a read with what is already known.

    A full read drops rooms that left the tree and reports completeness for the
    building. A partial read only adds the requested rooms and keeps every
    previously known seat, so a candidate-only lookup cannot evict the cache.
    """
    wanted = set(room_ids)
    if partial:
        rooms = dict(previous.rooms) if previous is not None else {}
        rooms.update({room_id: room for room_id, room in fetched.items() if room_id in wanted})
        return BuildingCapacity(
            fetched_at=fetched_at,
            complete=(
                previous.complete if previous is not None and wanted <= set(rooms) else False
            ),
            rooms=rooms,
        )
    rooms = {
        room_id: room
        for room_id, room in (previous.rooms if previous else {}).items()
        if room_id in wanted
    }
    rooms.update({room_id: room for room_id, room in fetched.items() if room_id in wanted})
    return BuildingCapacity(
        fetched_at=fetched_at,
        complete=all(room_id in rooms for room_id in wanted),
        rooms=rooms,
    )


async def load_capacity(store: StateStore, building_id: int) -> BuildingCapacity | None:
    raw = await store.get(CAPACITY_KEY.format(building_id=building_id))
    if not raw:
        return None
    try:
        payload = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(payload, dict):
        return None
    fetched_at = payload.get("fetchedAt")
    stored = payload.get("rooms")
    if not isinstance(fetched_at, str) or not isinstance(stored, dict):
        return None
    rooms: dict[int, RoomCapacity] = {}
    for key, value in stored.items():
        room_id = _int(key)
        if room_id is None or not isinstance(value, dict):
            continue
        rooms[room_id] = RoomCapacity(
            seats=_int(value.get("seats")),
            exam_seats=_int(value.get("examSeats")),
            study_seats=_int(value.get("studySeats")),
            room_type=_text(value.get("roomType")),
        )
    return BuildingCapacity(
        fetched_at=fetched_at,
        complete=payload.get("complete") is True,
        rooms=rooms,
    )


async def save_capacity(store: StateStore, building_id: int, value: BuildingCapacity) -> None:
    payload = {
        "fetchedAt": value.fetched_at,
        "complete": value.complete,
        "rooms": {
            str(room_id): {
                "seats": room.seats,
                "examSeats": room.exam_seats,
                "studySeats": room.study_seats,
                "roomType": room.room_type,
            }
            for room_id, room in sorted(value.rooms.items())
        },
    }
    await store.set(
        CAPACITY_KEY.format(building_id=building_id),
        json.dumps(payload, ensure_ascii=False),
    )
