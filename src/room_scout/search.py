"""Building selection and one parallel read shared by the API and the CLI."""

from __future__ import annotations

import asyncio

from room_scout.campus import Building, CampusClient, CampusUnavailable
from room_scout.rooms import BuildingDay

FETCH_CONCURRENCY = 6
BUILDING_TIMEOUT_SECONDS = 20.0


def select_buildings(
    available: list[Building],
    *,
    campuses: tuple[int, ...] = (),
    requested: set[int] | None = None,
) -> list[Building]:
    """Explicit buildings win; otherwise an empty campus list means every campus."""
    if requested:
        return [building for building in available if building.id in requested]
    if campuses:
        return [building for building in available if building.campus_id in campuses]
    return list(available)


async def fetch_days(
    client: CampusClient,
    buildings: list[Building],
    *,
    today: str,
    weekday: int,
    week: int | None,
    fetched_at: str,
    include_capacity: bool = False,
    timeout_seconds: float = BUILDING_TIMEOUT_SECONDS,
) -> tuple[list[BuildingDay], dict[int, str]]:
    """Read every building concurrently, keeping each failure separate."""
    semaphore = asyncio.Semaphore(FETCH_CONCURRENCY)

    async def load(building: Building) -> BuildingDay:
        async with semaphore:
            try:
                async with asyncio.timeout(timeout_seconds):
                    return await client.building_day(
                        building,
                        today=today,
                        weekday=weekday,
                        week=week,
                        fetched_at=fetched_at,
                        include_capacity=include_capacity,
                    )
            except TimeoutError as exc:
                raise CampusUnavailable(f"{building.name} 读取超时") from exc

    results = await asyncio.gather(
        *(load(building) for building in buildings), return_exceptions=True
    )
    days = [item for item in results if isinstance(item, BuildingDay)]
    failures = {
        building.id: str(result)
        for building, result in zip(buildings, results, strict=True)
        if isinstance(result, BaseException)
    }
    return days, failures
