"""Classroom availability orchestration over the cached upstream client."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

from room_scout.campus import CampusClient, CampusUnavailable
from room_scout.contract import (
    SOURCE_UNAVAILABLE,
    CampusAvailability,
    CampusBoard,
    CampusBuildingStatus,
    CampusDirectory,
    CampusWindow,
    ClockData,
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
from room_scout.rooms import Query, match_rooms
from room_scout.search import fetch_days, select_buildings
from room_scout.sections import (
    DAY_END_MINUTES,
    DAY_START_MINUTES,
    clock_text,
)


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
        today = moment.date()
        fetched_at = moment.isoformat(timespec="seconds")
        window: CampusWindow = {"start": clock_text(query.start), "end": clock_text(query.end)}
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
                "code": SOURCE_UNAVAILABLE,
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
            return empty_board(
                building_id,
                week=week,
                error=str(exc),
                code=SOURCE_UNAVAILABLE,
                building=building,
            )
        return board_payload(day, week=week)
