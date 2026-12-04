"""The classroom query shared by the HTTP API and the CLI.

Every read distinguishes an unavailable source from a genuinely empty result.
Invalid user input raises ``RequestError``; a source failure is part of the
payload so the browser can say "we do not know" instead of "no rooms".
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from room_scout.campus import Building, CampusClient, CampusUnavailable
from room_scout.rooms import Query, RoomKind, board_payload, match_rooms
from room_scout.search import fetch_days, select_buildings
from room_scout.sections import (
    DAY_END_MINUTES,
    DAY_START_MINUTES,
    ClockError,
    clock_text,
    parse_clock,
    sections_payload,
)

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

    status = 400


class NotFoundError(RequestError):
    """The requested building does not exist."""

    status = 404


@dataclass(frozen=True)
class AvailabilityQuery:
    start: int
    end: int
    minutes: int
    min_free_after: int = DEFAULT_MIN_FREE_AFTER
    require_class_after: bool = True
    max_occupancy: int | None = None
    campuses: tuple[int, ...] = ()
    buildings: tuple[int, ...] = ()
    room_kind: RoomKind = "any"
    min_seats: int | None = None
    limit: int = DEFAULT_LIMIT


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
    return raw  # type: ignore[return-value]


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
        minutes=minutes,
        min_free_after=margin,
        require_class_after=require_class_after,
        max_occupancy=cap,
        campuses=_ints(params, "campuses"),
        buildings=_ints(params, "buildings"),
        room_kind=kind,
        min_seats=min_seats,
        limit=limit,
    )


def _empty_board(
    building_id: int,
    *,
    week: int | None,
    error: str | None,
    building: Building | None = None,
) -> dict[str, Any]:
    return {
        "id": building_id,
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
    }


def _failed_status(building: Building, message: str) -> dict[str, Any]:
    return {
        "id": building.id,
        "name": building.name,
        "campusId": building.campus_id,
        "campusName": building.campus_name,
        "roomCount": 0,
        "courseData": False,
        "occupancyData": False,
        "occupancyKnown": 0,
        "capacityKnown": 0,
        "fetchedAt": None,
        "sourceDate": None,
        "capacityFetchedAt": None,
        "error": message,
    }


class Scout:
    """One classroom read over a cached upstream client."""

    def __init__(
        self,
        client: CampusClient,
        *,
        timezone: str = "Asia/Shanghai",
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self.client = client
        self.timezone_name = timezone
        self.timezone = ZoneInfo(timezone)
        self._now = now or (lambda: datetime.now(self.timezone))

    def now(self) -> datetime:
        return self._now()

    async def clock(self) -> dict[str, Any]:
        moment = self.now()
        error: str | None = None
        try:
            week = await self.client.week()
        except CampusUnavailable as exc:
            week = None
            error = str(exc)
        return {
            "date": moment.date().isoformat(),
            "week": week,
            "timezone": self.timezone_name,
            "now": moment.isoformat(timespec="seconds"),
            "sections": sections_payload(),
            "error": error,
        }

    async def directory(self) -> dict[str, Any]:
        try:
            campuses = await self.client.directory()
        except CampusUnavailable as exc:
            return {"campuses": [], "error": str(exc)}
        return {
            "campuses": [
                {
                    "id": campus.id,
                    "name": campus.name,
                    "buildings": [
                        {
                            "id": building.id,
                            "name": building.name,
                            "campusId": campus.id,
                            "campusName": campus.name,
                        }
                        for building in campus.buildings
                    ],
                }
                for campus in campuses
            ],
            "error": None,
        }

    async def availability(self, query: AvailabilityQuery) -> dict[str, Any]:
        moment = self.now()
        today = moment.date()
        fetched_at = moment.isoformat(timespec="seconds")
        window = {"start": clock_text(query.start), "end": clock_text(query.end)}
        try:
            campuses, week = await asyncio.gather(self.client.directory(), self.client.week())
        except CampusUnavailable as exc:
            return {
                "date": today.isoformat(),
                "week": None,
                "fetchedAt": fetched_at,
                "window": window,
                "rooms": [],
                "total": 0,
                "truncated": False,
                "buildings": [],
                "warnings": [],
                "error": str(exc),
            }
        available = [building for campus in campuses for building in campus.buildings]
        selected = select_buildings(
            available,
            campuses=query.campuses,
            requested=set(query.buildings) if query.buildings else None,
        )
        if not selected:
            raise RequestError("所选范围内没有教学楼。")
        if len(selected) > MAX_BUILDINGS:
            raise RequestError(f"一次最多查询 {MAX_BUILDINGS} 栋楼。")
        days, failures = await fetch_days(
            self.client,
            selected,
            today=today.isoformat(),
            weekday=today.isoweekday(),
            week=week,
            fetched_at=fetched_at,
            include_capacity=query.min_seats is not None,
        )
        warnings: list[str] = []
        if query.start < DAY_START_MINUTES:
            warnings.append("时间窗从 08:00 之前开始；校方节次数据从 08:00 开始，结果仅供参考。")
        if query.end > DAY_END_MINUTES:
            warnings.append("时间窗在 22:00 之后结束；校方节次数据到 22:00 为止。")
        if week is None:
            warnings.append("暂时读不到教学周，课程没有按周次过滤。")
        for day in days:
            if day.source_date and day.source_date != today.isoformat():
                warnings.append(f"{day.name}：校方数据日期为 {day.source_date}。")
        if failures:
            names = {building.id: building.name for building in selected}
            warnings.append(
                "部分教学楼暂时读不到："
                + "、".join(names[code] for code in sorted(failures))
                + "。"
            )
        if query.min_seats is not None and days:
            missing_capacity = [day.name for day in days if day.capacity_fetched_at is None]
            if missing_capacity:
                warnings.append(
                    "座位数暂时读不到，已从座位筛选排除：" + "、".join(missing_capacity) + "。"
                )
        error: str | None = None
        if not days:
            error = next(iter(failures.values()), "教学楼来源不可用。")
        matches, total = match_rooms(
            days,
            Query(
                start=query.start,
                end=query.end,
                min_free_after=query.min_free_after,
                require_class_after=query.require_class_after,
                max_occupancy=query.max_occupancy,
                kind=query.room_kind,
                min_seats=query.min_seats,
            ),
        )
        statuses = [{**day.summary(), "error": failures.get(day.id)} for day in days]
        statuses.extend(
            _failed_status(building, failures[building.id])
            for building in selected
            if building.id in failures
        )
        return {
            "date": today.isoformat(),
            "week": week,
            "fetchedAt": fetched_at,
            "window": window,
            "rooms": [match.payload() for match in matches[: query.limit]],
            "total": total,
            "truncated": total > query.limit,
            "buildings": statuses,
            "warnings": warnings,
            "error": error,
        }

    async def board(self, building_id: int, *, refresh_capacity: bool = False) -> dict[str, Any]:
        moment = self.now()
        try:
            campuses, week = await asyncio.gather(self.client.directory(), self.client.week())
        except CampusUnavailable as exc:
            return _empty_board(building_id, week=None, error=str(exc))
        building = next(
            (item for campus in campuses for item in campus.buildings if item.id == building_id),
            None,
        )
        if building is None:
            raise NotFoundError("找不到这栋教学楼。")
        try:
            day = await self.client.building_day(
                building,
                today=moment.date().isoformat(),
                weekday=moment.date().isoweekday(),
                week=week,
                fetched_at=moment.isoformat(timespec="seconds"),
                include_capacity=True,
                refresh_capacity=refresh_capacity,
            )
        except CampusUnavailable as exc:
            return _empty_board(building_id, week=week, error=str(exc), building=building)
        return {
            **board_payload(day),
            "week": week,
            "sections": sections_payload(),
            "error": None,
        }
