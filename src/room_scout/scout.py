"""Classroom availability orchestration over the cached upstream client."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

from room_scout.campus import CampusClient, CampusUnavailable
from room_scout.contract import (
    SOURCE_TIMEOUT,
    SOURCE_UNAVAILABLE,
    CampusAvailability,
    CampusBoard,
    CampusBuildingStatus,
    CampusDirectory,
    CampusWindow,
    ClockData,
    ErrorCode,
)
from room_scout.payloads import (
    board_payload,
    building_status,
    clock_payload,
    directory_payload,
    empty_board,
    failed_building_status,
    room_match_payload,
)
from room_scout.query import (
    MAX_BUILDINGS,
    AvailabilityQuery,
    NotFoundError,
    RequestError,
)
from room_scout.rooms import Query, match_rooms, with_capacity
from room_scout.search import fetch_days, select_buildings
from room_scout.sections import (
    DAY_END_MINUTES,
    DAY_START_MINUTES,
    clock_text,
)

AVAILABILITY_BUDGET_SECONDS = 45.0
BOARD_BUDGET_SECONDS = 45.0
TIMEOUT_MESSAGE = "教室数据读取超时。"

logger = logging.getLogger(__name__)


def _domain_query(query: AvailabilityQuery, *, min_seats: int | None) -> Query:
    return Query(
        start=query.start,
        end=query.end,
        min_free_after=query.min_free_after,
        require_class_after=query.require_class_after,
        max_occupancy=query.max_occupancy,
        kind=query.room_kind,
        min_seats=min_seats,
    )


def _availability_error(
    moment: datetime,
    query: AvailabilityQuery,
    *,
    week: int | None,
    error: str,
    code: ErrorCode,
) -> CampusAvailability:
    return {
        "date": moment.date().isoformat(),
        "week": week,
        "fetchedAt": moment.isoformat(timespec="seconds"),
        "window": {"start": clock_text(query.start), "end": clock_text(query.end)},
        "rooms": [],
        "total": 0,
        "truncated": False,
        "buildings": [],
        "warnings": [],
        "error": error,
        "code": code,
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

    async def clock(self) -> ClockData:
        moment = self.now()
        error: str | None = None
        try:
            week = await self.client.week()
        except CampusUnavailable as exc:
            week = None
            error = str(exc)
        return clock_payload(
            date=moment.date().isoformat(),
            week=week,
            timezone=self.timezone_name,
            now=moment.isoformat(timespec="seconds"),
            error=error,
            code=SOURCE_UNAVAILABLE if error else None,
        )

    async def directory(self) -> CampusDirectory:
        try:
            campuses = await self.client.directory()
        except CampusUnavailable as exc:
            return directory_payload((), error=str(exc), code=SOURCE_UNAVAILABLE)
        return directory_payload(campuses)

    async def availability(self, query: AvailabilityQuery) -> CampusAvailability:
        moment = self.now()
        try:
            async with asyncio.timeout(AVAILABILITY_BUDGET_SECONDS):
                return await self._availability(query, moment)
        except TimeoutError:
            logger.warning("availability timed out")
            return _availability_error(
                moment,
                query,
                week=None,
                error=TIMEOUT_MESSAGE,
                code=SOURCE_TIMEOUT,
            )

    async def _availability(self, query: AvailabilityQuery, moment: datetime) -> CampusAvailability:
        today = moment.date()
        fetched_at = moment.isoformat(timespec="seconds")
        window: CampusWindow = {"start": clock_text(query.start), "end": clock_text(query.end)}
        try:
            campuses, week = await asyncio.gather(self.client.directory(), self.client.week())
        except CampusUnavailable as exc:
            return _availability_error(
                moment,
                query,
                week=None,
                error=str(exc),
                code=SOURCE_UNAVAILABLE,
            )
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
        try:
            async with asyncio.timeout(AVAILABILITY_BUDGET_SECONDS):
                days, failures = await fetch_days(
                    self.client,
                    selected,
                    today=today.isoformat(),
                    weekday=today.isoweekday(),
                    week=week,
                    fetched_at=fetched_at,
                )
        except TimeoutError:
            logger.warning("availability timed out buildings=%d", len(selected))
            return _availability_error(
                moment,
                query,
                week=week,
                error=TIMEOUT_MESSAGE,
                code=SOURCE_TIMEOUT,
            )
        if query.min_seats is not None:
            pre_query = _domain_query(query, min_seats=None)
            candidates, _ = match_rooms(days, pre_query)
            missing: dict[int, list[int]] = {}
            for match in candidates:
                if match.room.seats is None:
                    missing.setdefault(match.building.id, []).append(match.room.id)
            day_index = {day.id: index for index, day in enumerate(days)}
            for building in selected:
                room_ids = missing.get(building.id)
                if not room_ids:
                    continue
                try:
                    capacity = await self.client.capacity(building, tuple(room_ids), partial=True)
                except CampusUnavailable as exc:
                    logger.warning("capacity unavailable building=%s: %s", building.id, exc)
                    continue
                index = day_index.get(building.id)
                if index is not None:
                    days[index] = with_capacity(days[index], capacity)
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
            logger.warning(
                "availability building failures=%s",
                {names[code]: message for code, message in sorted(failures.items())},
            )
        if query.min_seats is not None and days:
            pre_matches, _ = match_rooms(days, _domain_query(query, min_seats=None))
            unknown = sorted(
                {match.building.name for match in pre_matches if match.room.seats is None}
            )
            if unknown:
                warnings.append("座位数暂时读不到，已从座位筛选排除：" + "、".join(unknown) + "。")
        error: str | None = None
        if not days:
            error = next(iter(failures.values()), "教学楼来源不可用。")
        matches, total = match_rooms(days, _domain_query(query, min_seats=query.min_seats))
        statuses: list[CampusBuildingStatus] = [building_status(day) for day in days]
        statuses.extend(
            failed_building_status(
                building.id,
                name=building.name,
                campus_id=building.campus_id,
                campus_name=building.campus_name,
                message=failures[building.id],
            )
            for building in selected
            if building.id in failures
        )
        return {
            "date": today.isoformat(),
            "week": week,
            "fetchedAt": fetched_at,
            "window": window,
            "rooms": [room_match_payload(match) for match in matches[: query.limit]],
            "total": total,
            "truncated": total > query.limit,
            "buildings": statuses,
            "warnings": warnings,
            "error": error,
            "code": SOURCE_UNAVAILABLE if error else None,
        }

    async def board(self, building_id: int, *, refresh_capacity: bool = False) -> CampusBoard:
        moment = self.now()
        try:
            async with asyncio.timeout(BOARD_BUDGET_SECONDS):
                return await self._board(building_id, moment, refresh_capacity=refresh_capacity)
        except TimeoutError:
            logger.warning("board timed out building=%s", building_id)
            return empty_board(
                building_id,
                week=None,
                error=TIMEOUT_MESSAGE,
                code=SOURCE_TIMEOUT,
            )

    async def _board(
        self,
        building_id: int,
        moment: datetime,
        *,
        refresh_capacity: bool,
    ) -> CampusBoard:
        try:
            campuses, week = await asyncio.gather(self.client.directory(), self.client.week())
        except CampusUnavailable as exc:
            return empty_board(building_id, week=None, error=str(exc), code=SOURCE_UNAVAILABLE)
        building = next(
            (item for campus in campuses for item in campus.buildings if item.id == building_id),
            None,
        )
        if building is None:
            raise NotFoundError("找不到这栋教学楼。")
        try:
            async with asyncio.timeout(BOARD_BUDGET_SECONDS):
                day = await self.client.building_day(
                    building,
                    today=moment.date().isoformat(),
                    weekday=moment.date().isoweekday(),
                    week=week,
                    fetched_at=moment.isoformat(timespec="seconds"),
                    include_capacity=True,
                    refresh_capacity=refresh_capacity,
                )
        except TimeoutError:
            logger.warning("board timed out building=%s", building_id)
            return empty_board(
                building_id,
                week=week,
                error=TIMEOUT_MESSAGE,
                code=SOURCE_TIMEOUT,
                building=building,
            )
        except CampusUnavailable as exc:
            return empty_board(
                building_id,
                week=week,
                error=str(exc),
                code=SOURCE_UNAVAILABLE,
                building=building,
            )
        return board_payload(day, week=week)
