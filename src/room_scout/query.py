"""Validated query input shared by the HTTP API and the CLI."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar, cast

from room_scout.contract import INVALID_QUERY, NOT_FOUND, ErrorCode
from room_scout.rooms import RoomKind
from room_scout.sections import ClockError, parse_clock

DEFAULT_DURATION_MINUTES = 120
DEFAULT_MIN_FREE_AFTER = 20
DEFAULT_LIMIT = 40
MIN_DURATION_MINUTES = 15
MAX_DURATION_MINUTES = 480
MAX_MIN_FREE_AFTER = 240
MAX_OCCUPANCY = 500
MAX_SEATS = 1000
MAX_BUILDINGS = 12
MAX_LIMIT = 200


class RequestError(ValueError):
    """The caller sent an unusable query."""

    status: ClassVar[int] = 400
    code: ClassVar[ErrorCode] = INVALID_QUERY


class NotFoundError(RequestError):
    """The requested building does not exist."""

    status: ClassVar[int] = 404
    code: ClassVar[ErrorCode] = NOT_FOUND


@dataclass(frozen=True)
class AvailabilityQuery:
    start: int
    end: int
    min_free_after: int = DEFAULT_MIN_FREE_AFTER
    require_class_after: bool = True
    max_occupancy: int | None = None
    campuses: tuple[int, ...] = ()
    buildings: tuple[int, ...] = ()
    room_kind: RoomKind = "any"
    min_seats: int | None = None
    limit: int = DEFAULT_LIMIT

    @property
    def minutes(self) -> int:
        return self.end - self.start


def _text(params: Mapping[str, str], name: str) -> str:
    return (params.get(name) or "").strip()


def _int(params: Mapping[str, str], name: str) -> int | None:
    raw = _text(params, name)
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError as exc:
        raise RequestError(f"{name} 需要整数。") from exc


def _flag(params: Mapping[str, str], name: str) -> bool | None:
    raw = _text(params, name).lower()
    if not raw:
        return None
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    raise RequestError(f"{name} 需要布尔值。")


def _ints(params: Mapping[str, str], name: str) -> tuple[int, ...]:
    raw = _text(params, name)
    if not raw:
        return ()
    values: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            values.append(int(part))
        except ValueError as exc:
            raise RequestError(f"{name} 需要逗号分隔的整数。") from exc
    return tuple(dict.fromkeys(values))


def _room_kind(params: Mapping[str, str], name: str) -> RoomKind | None:
    raw = _text(params, name).lower()
    if not raw:
        return None
    if raw not in {"any", "study", "plain"}:
        raise RequestError(f"{name} 需要 any、study 或 plain。")
    return cast("RoomKind", raw)


def _within(value: int, low: int, high: int, message: str) -> int:
    if not low <= value <= high:
        raise RequestError(message)
    return value


def parse_query(params: Mapping[str, str], now: datetime) -> AvailabilityQuery:
    """Parse raw HTTP/CLI parameters into one validated availability query."""
    raw_start = _text(params, "start")
    try:
        start = parse_clock(raw_start) if raw_start else now.hour * 60 + now.minute
    except ClockError as exc:
        raise RequestError("start 需要 HH:mm 时间。") from exc
    minutes = _int(params, "minutes")
    if minutes is None:
        minutes = DEFAULT_DURATION_MINUTES
    _within(
        minutes,
        MIN_DURATION_MINUTES,
        MAX_DURATION_MINUTES,
        f"minutes 需要在 {MIN_DURATION_MINUTES} 和 {MAX_DURATION_MINUTES} 之间。",
    )
    end = start + minutes
    if end > 24 * 60:
        raise RequestError("时间窗不能跨越午夜。")
    margin = _int(params, "minFreeAfter")
    if margin is None:
        margin = DEFAULT_MIN_FREE_AFTER
    _within(
        margin,
        0,
        MAX_MIN_FREE_AFTER,
        f"minFreeAfter 需要在 0 和 {MAX_MIN_FREE_AFTER} 之间。",
    )
    require_class_after = _flag(params, "requireClassAfter")
    if require_class_after is None:
        require_class_after = True
    cap = _int(params, "maxOccupancy")
    if cap is not None:
        _within(cap, 0, MAX_OCCUPANCY, f"maxOccupancy 需要在 0 和 {MAX_OCCUPANCY} 之间。")
    min_seats = _int(params, "minSeats")
    if min_seats is not None:
        _within(min_seats, 0, MAX_SEATS, f"minSeats 需要在 0 和 {MAX_SEATS} 之间。")
    limit = _int(params, "limit")
    if limit is None:
        limit = DEFAULT_LIMIT
    _within(limit, 1, MAX_LIMIT, f"limit 需要在 1 和 {MAX_LIMIT} 之间。")
    kind = _room_kind(params, "roomKind")
    if kind is None:
        kind = "any"
    return AvailabilityQuery(
        start=start,
        end=end,
        min_free_after=margin,
        require_class_after=require_class_after,
        max_occupancy=cap,
        campuses=_ints(params, "campuses"),
        buildings=_ints(params, "buildings"),
        room_kind=kind,
        min_seats=min_seats,
        limit=limit,
    )
