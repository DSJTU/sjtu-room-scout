"""Classroom availability from the SJTU building-information site.

The source is anonymous, POST form encoded, today-only and has no CORS, so it is
read here on the server and never from the browser. Two responses make one day's
snapshot: the building's rooms with today's courses, and the per-room open/closed
map. Both are cached per building for a short window, and concurrent readers of
the same building share one request.
"""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from time import monotonic
from typing import Any, TypeVar, cast

import httpx

from room_scout.capacity import (
    BuildingCapacity,
    RoomCapacity,
    load_capacity,
    merge,
    parse_detail,
    room_is_fresh,
    save_capacity,
)
from room_scout.coerce import int_or_none
from room_scout.rooms import BuildingDay, normalize_building, with_capacity
from room_scout.store import StateStore

BASE_URL = "https://ids.sjtu.edu.cn"
USER_AGENT = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
)
REQUEST_TIMEOUT_SECONDS = 8.0
BUILDING_TIMEOUT_SECONDS = 20.0
SNAPSHOT_TTL_SECONDS = 90.0
DIRECTORY_TTL_SECONDS = 6 * 60 * 60.0
WEEK_TTL_SECONDS = 30 * 60.0
CAPACITY_CONCURRENCY = 6
FAILURE_TTL_SECONDS = 5.0
CAPACITY_FAILURE_TTL_SECONDS = 10.0

T = TypeVar("T")

logger = logging.getLogger(__name__)


class CampusUnavailable(RuntimeError):
    """The campus source could not be read. This is not an empty result."""


@dataclass(frozen=True)
class Building:
    id: int
    name: str
    campus_id: int
    campus_name: str


@dataclass(frozen=True)
class Campus:
    id: int
    name: str
    buildings: tuple[Building, ...]


@dataclass(frozen=True)
class _Failure:
    message: str


@dataclass(frozen=True)
class _Entry:
    value: Any
    expires: float


class CampusClient:
    def __init__(
        self,
        *,
        base_url: str = BASE_URL,
        client: httpx.AsyncClient | None = None,
        snapshot_ttl: float = SNAPSHOT_TTL_SECONDS,
        store: StateStore | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.snapshot_ttl = snapshot_ttl
        self.store = store
        self.now = now or (lambda: datetime.now(UTC))
        self._owns_client = client is None
        self.client = client or httpx.AsyncClient(
            base_url=self.base_url,
            timeout=REQUEST_TIMEOUT_SECONDS,
            follow_redirects=False,
            headers={
                "User-Agent": USER_AGENT,
                "X-Requested-With": "XMLHttpRequest",
                "Origin": self.base_url,
                "Referer": f"{self.base_url}/MIndex",
            },
        )
        self._cache: dict[str, _Entry] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._session_ready = False
        self._session_lock = asyncio.Lock()
        self._capacity_semaphore = asyncio.Semaphore(CAPACITY_CONCURRENCY)
        self._capacity_locks: dict[int, asyncio.Lock] = {}
        self._capacity: dict[int, BuildingCapacity] = {}
        self._capacity_failures: dict[int, tuple[float, str]] = {}

    async def aclose(self) -> None:
        if self._owns_client:
            await self.client.aclose()

    async def _post(self, path: str, data: dict[str, Any]) -> Any:
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS * 2):
                response = await self.client.post(path, data=data)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, TimeoutError, ValueError) as exc:
            raise CampusUnavailable(f"教学楼接口不可用：{type(exc).__name__}") from exc
        if not isinstance(payload, dict) or payload.get("code") != 200:
            raise CampusUnavailable("教学楼接口返回了错误响应")
        return payload.get("data")

    async def _ensure_session(self) -> None:
        """``roomAttr/findRoomDetail`` needs the anonymous homepage session."""
        if self._session_ready:
            return
        async with self._session_lock:
            if self._session_ready:
                return
            try:
                async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS * 2):
                    response = await self.client.get("/")
                response.raise_for_status()
            except (httpx.HTTPError, TimeoutError) as exc:
                raise CampusUnavailable(f"教学楼会话不可用：{type(exc).__name__}") from exc
            self._session_ready = True

    async def _post_detail(self, room_id: int) -> Any:
        last_error: str | None = None
        for attempt in (0, 1):
            await self._ensure_session()
            retry = False
            try:
                async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS * 2):
                    response = await self.client.post(
                        "/roomAttr/findRoomDetail", data={"roomId": room_id}
                    )
                if response.status_code == 200:
                    body = response.json()
                    if isinstance(body, dict) and body.get("code") == 200:
                        return body.get("data")
                    last_error = "教室详情接口返回了错误响应"
                else:
                    last_error = f"教室详情接口 HTTP {response.status_code}"
                    # Only a rejected session is worth rebuilding; a 5xx is not.
                    retry = response.status_code in {302, 401, 403}
            except (httpx.HTTPError, TimeoutError, ValueError) as exc:
                last_error = f"教室详情接口不可用：{type(exc).__name__}"
                retry = attempt == 0
            if not retry:
                raise CampusUnavailable(last_error)
            # A rejected or expired session is rebuilt before the single retry.
            self._session_ready = False
        raise CampusUnavailable(last_error or "教室详情接口不可用")

    @staticmethod
    def _fresh(entry: _Entry | None) -> bool:
        return entry is not None and entry.expires > monotonic()

    def _cache_get(self, key: str) -> _Entry | None:
        entry = self._cache.get(key)
        if not self._fresh(entry):
            return None
        assert entry is not None
        return entry

    def _cache_raise(self, entry: _Entry) -> None:
        if isinstance(entry.value, _Failure):
            raise CampusUnavailable(entry.value.message)

    async def _cached(self, key: str, ttl: float, load: Callable[[], Awaitable[T]]) -> T:
        entry = self._cache_get(key)
        if entry is not None:
            self._cache_raise(entry)
            return cast("T", entry.value)
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            entry = self._cache_get(key)
            if entry is not None:
                self._cache_raise(entry)
                return cast("T", entry.value)
            try:
                value = await load()
            except CampusUnavailable as exc:
                # A short negative cache prevents an outage from turning every
                # visitor request into another upstream timeout.
                self._cache[key] = _Entry(_Failure(str(exc)), monotonic() + FAILURE_TTL_SECONDS)
                logger.warning("campus read failed key=%s: %s", key, exc)
                raise
            self._cache[key] = _Entry(value, monotonic() + ttl)
            return value

    def _capacity_failure(self, building_id: int) -> str | None:
        failed = self._capacity_failures.get(building_id)
        if failed is None or failed[0] <= monotonic():
            self._capacity_failures.pop(building_id, None)
            return None
        return failed[1]

    async def directory(self) -> tuple[Campus, ...]:
        """Campuses and their buildings; slow-changing, cached for hours."""

        async def load() -> tuple[Campus, ...]:
            data = await self._post("/build/findAreaBuild", {})
            if not isinstance(data, dict) or not isinstance(data.get("buildList"), list):
                raise CampusUnavailable("教学楼目录格式已变化")
            campuses: list[Campus] = []
            for area in data["buildList"]:
                if not isinstance(area, dict):
                    continue
                campus_id = int_or_none(area.get("id"))
                campus_name = str(area.get("name") or "").strip()
                if campus_id is None or not campus_name:
                    continue
                buildings: list[Building] = []
                for child in area.get("children") or []:
                    if not isinstance(child, dict):
                        continue
                    building_id = int_or_none(child.get("id"))
                    building_name = str(child.get("name") or "").strip()
                    if building_id is None or not building_name:
                        continue
                    buildings.append(
                        Building(
                            id=building_id,
                            name=building_name,
                            campus_id=campus_id,
                            campus_name=campus_name,
                        )
                    )
                campuses.append(Campus(id=campus_id, name=campus_name, buildings=tuple(buildings)))
            if not campuses:
                raise CampusUnavailable("教学楼目录为空")
            return tuple(campuses)

        return await self._cached("directory", DIRECTORY_TTL_SECONDS, load)

    async def week(self) -> int | None:
        """The teaching week the campus is currently in."""

        async def load() -> int | None:
            data = await self._post("/course/findCurSemesterExt", {})
            if not isinstance(data, dict):
                raise CampusUnavailable("教学周信息格式已变化")
            return int_or_none(data.get("week"))

        return await self._cached("week", WEEK_TTL_SECONDS, load)

    async def _stored_capacity(self, building_id: int) -> BuildingCapacity | None:
        cached = self._capacity.get(building_id)
        if cached is not None:
            return cached
        if self.store is None:
            return None
        try:
            value = await load_capacity(self.store, building_id)
        except (OSError, sqlite3.Error):
            # A read-only or broken cache is an optimization loss, not a read failure.
            return None
        if value is not None:
            self._capacity[building_id] = value
        return value

    async def _fetch_capacities(self, room_ids: tuple[int, ...]) -> dict[int, RoomCapacity]:
        stamp = self._stamp()

        async def load(room_id: int) -> tuple[int, RoomCapacity | None]:
            async with self._capacity_semaphore:
                try:
                    data = await self._post_detail(room_id)
                except CampusUnavailable:
                    return room_id, None
                return room_id, parse_detail(data, room_id, fetched_at=stamp)

        fetched: dict[int, RoomCapacity] = {}
        for room_id, value in await asyncio.gather(*(load(item) for item in room_ids)):
            if value is not None:
                fetched[room_id] = value
        return fetched

    def _stamp(self) -> str:
        return self.now().isoformat(timespec="seconds")

    async def _store_capacity(self, building_id: int, value: BuildingCapacity) -> None:
        self._capacity[building_id] = value
        if self.store is not None:
            try:
                await save_capacity(self.store, building_id, value)
            except (OSError, sqlite3.Error):
                pass

    async def capacity(
        self,
        building: Building,
        room_ids: tuple[int, ...],
        *,
        refresh: bool = False,
        partial: bool = False,
    ) -> BuildingCapacity:
        """Seats for one building, reading only missing or stale rooms.

        ``partial=True`` preserves every previously known seat. ``refresh=True``
        ignores both the cache and a recent failure. A failed read returns the
        previous cache when one exists, so a board never loses seats it already
        had.
        """
        if not room_ids:
            return BuildingCapacity(self._stamp(), True, {})
        if not refresh:
            failed = self._capacity_failure(building.id)
            if failed is not None:
                previous = await self._stored_capacity(building.id)
                if previous is not None:
                    return previous
                raise CampusUnavailable(failed)
        lock = self._capacity_locks.setdefault(building.id, asyncio.Lock())
        async with lock:
            previous = await self._stored_capacity(building.id)
            if not refresh:
                failed = self._capacity_failure(building.id)
                if failed is not None:
                    if previous is not None:
                        return previous
                    raise CampusUnavailable(failed)
            now = self.now()
            known = previous.rooms if previous is not None else {}
            needed = (
                tuple(room_ids)
                if refresh
                else tuple(
                    room_id
                    for room_id in room_ids
                    if room_id not in known or not room_is_fresh(known[room_id], now)
                )
            )
            if not needed:
                if partial:
                    if previous is None:
                        raise CampusUnavailable(f"{building.name} 的座位数暂时读不到")
                    return previous
                rooms = (
                    {room_id: previous.rooms[room_id] for room_id in room_ids}
                    if previous is not None
                    else {}
                )
                value = BuildingCapacity(
                    fetched_at=previous.fetched_at if previous is not None else self._stamp(),
                    complete=all(room_id in rooms for room_id in room_ids),
                    rooms=rooms,
                )
                await self._store_capacity(building.id, value)
                return value
            fetched = await self._fetch_capacities(needed)
            if not fetched:
                message = f"{building.name} 的座位数暂时读不到"
                self._capacity_failures[building.id] = (
                    monotonic() + CAPACITY_FAILURE_TTL_SECONDS,
                    message,
                )
                logger.warning("capacity unavailable building=%s: %s", building.id, message)
                if previous is not None:
                    return previous
                raise CampusUnavailable(message)
            value = merge(previous, fetched, room_ids, self._stamp(), partial=partial)
            await self._store_capacity(building.id, value)
            if len(fetched) < len(needed):
                message = f"{building.name} 的部分座位数暂时读不到"
                self._capacity_failures[building.id] = (
                    monotonic() + CAPACITY_FAILURE_TTL_SECONDS,
                    message,
                )
                logger.warning(
                    "capacity partial building=%s fetched=%d needed=%d",
                    building.id,
                    len(fetched),
                    len(needed),
                )
            else:
                self._capacity_failures.pop(building.id, None)
            return value

    async def building_day(
        self,
        building: Building,
        *,
        today: str,
        weekday: int,
        week: int | None,
        fetched_at: str,
        include_capacity: bool = False,
        refresh_capacity: bool = False,
        timeout_seconds: float = BUILDING_TIMEOUT_SECONDS,
    ) -> BuildingDay:
        """One building's rooms, courses and closure map for today."""

        async def load() -> BuildingDay:
            try:
                async with asyncio.timeout(timeout_seconds):
                    raw, close_rows = await asyncio.gather(
                        self._post(
                            "/build/findBuildRoomType",
                            {
                                "buildId": building.id,
                                "mobileType": "mobileFlag",
                                "dayinweek": weekday,
                            },
                        ),
                        self._post(
                            "/roomCloseState/findRoomAttrValueByCode", {"buildId": building.id}
                        ),
                    )
            except TimeoutError as exc:
                raise CampusUnavailable(f"{building.name} 读取超时") from exc
            if not isinstance(raw, dict) or not isinstance(raw.get("floorList"), list):
                raise CampusUnavailable(f"{building.name} 的教室数据格式已变化")
            rows = [row for row in close_rows or [] if isinstance(row, dict)]
            rooms, course_data, occupancy_data = normalize_building(
                raw, rows, week=week, weekday=weekday
            )
            return BuildingDay(
                id=building.id,
                name=building.name,
                campus_id=building.campus_id,
                campus_name=building.campus_name,
                rooms=rooms,
                course_data=course_data,
                occupancy_data=occupancy_data,
                fetched_at=fetched_at,
                source_date=_source_date(rows),
            )

        day = await self._cached(
            f"day:{building.id}:{today}:{weekday}:{week}",
            self.snapshot_ttl,
            load,
        )
        room_ids = tuple(room.id for room in day.rooms)
        if not include_capacity:
            # Show whatever is already cached; a plain search never waits on
            # dozens of detail requests just to print seats.
            cached = await self._stored_capacity(building.id)
            return with_capacity(day, cached) if cached is not None else day
        try:
            capacity = await self.capacity(
                building,
                room_ids,
                refresh=refresh_capacity,
            )
        except CampusUnavailable:
            # Seats are an addition; the timetable and closure map stay usable.
            return day
        return with_capacity(day, capacity)


def _source_date(rows: list[dict[str, Any]]) -> str | None:
    for row in rows:
        value = row.get("date")
        if isinstance(value, str) and value:
            return value[:10]
    return None
