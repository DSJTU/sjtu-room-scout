from __future__ import annotations

from datetime import UTC, datetime, timedelta

from room_scout.capacity import (
    BuildingCapacity,
    RoomCapacity,
    is_fresh,
    load_capacity,
    merge,
    parse_detail,
    room_is_fresh,
    save_capacity,
)
from room_scout.payloads import room_match_payload
from room_scout.rooms import (
    BuildingDay,
    Query,
    RoomDay,
    match_rooms,
    with_capacity,
)
from room_scout.sections import parse_clock
from room_scout.store import MemoryState

NOW = datetime(2026, 12, 4, 14, 0, tzinfo=UTC)


def detail(
    room_id: int,
    *,
    seats: str | None = "62",
    exam: str | None = "31",
    study: str | None = "31",
    room_type: str | None = "多媒体教室",
    node_type: str = "5",
) -> dict:
    attrs = []
    if seats is not None:
        attrs.append({"name": "座位数", "value": seats, "code": "INFO-JS-ZWS"})
    if exam is not None:
        attrs.append({"name": "考位数", "value": exam, "code": "INFO-JS-KWS"})
    if study is not None:
        attrs.append({"name": "自习位", "value": study, "code": "INFO-JS-ZXW"})
    return {
        "build": {"id": room_id, "type": node_type, "roomTypeNames": room_type},
        "roomAttrList": attrs,
    }


def room(room_id: int, name: str, *, seats: int | None = None) -> RoomDay:
    return RoomDay(
        id=room_id,
        name=name,
        room_code=f"SY{room_id}",
        floor="上院一层",
        occupancy=None,
        courses=(),
        closed=frozenset(),
        states=("free",) * 14,
        seats=seats,
    )


def test_parse_detail_reads_the_three_capacity_fields():
    assert parse_detail(detail(403), 403) == RoomCapacity(
        seats=62, exam_seats=31, study_seats=31, room_type="多媒体教室"
    )
    assert parse_detail(detail(403, study=None, room_type=None), 403) == RoomCapacity(
        seats=62, exam_seats=31, study_seats=None, room_type=None
    )


def test_parse_detail_rejects_floor_nodes_and_mismatched_rooms():
    floor = detail(396, node_type="4", seats=None, exam=None, study=None, room_type=None)
    assert parse_detail(floor, 396) is None
    assert parse_detail(detail(403), 450) is None
    assert parse_detail("nope", 403) is None
    # A room payload without any attribute is still a known room.
    assert parse_detail(detail(403, seats=None, exam=None, study=None), 403) == RoomCapacity(
        seats=None, exam_seats=None, study_seats=None, room_type="多媒体教室"
    )


def test_freshness_is_long_for_complete_rows_and_short_for_partial_ones():
    stamp = NOW.isoformat()
    assert is_fresh(stamp, True, NOW + timedelta(days=29))
    assert not is_fresh(stamp, True, NOW + timedelta(days=31))
    assert is_fresh(stamp, False, NOW + timedelta(minutes=30))
    assert not is_fresh(stamp, False, NOW + timedelta(hours=2))
    assert not is_fresh("not a date", True, NOW)


def test_merge_keeps_known_values_and_reports_completeness():
    previous = BuildingCapacity(
        fetched_at=NOW.isoformat(),
        complete=False,
        rooms={450: RoomCapacity(301), 451: RoomCapacity(85)},
    )
    merged = merge(previous, {450: RoomCapacity(301)}, (450, 451, 452), NOW.isoformat())
    assert merged.rooms[451].seats == 85
    assert merged.complete is False
    complete = merge(merged, {452: RoomCapacity(62)}, (450, 451, 452), NOW.isoformat())
    assert complete.complete is True
    # Rooms that left the tree are dropped.
    pruned = merge(complete, {}, (450, 452), NOW.isoformat())
    assert set(pruned.rooms) == {450, 452}
    assert pruned.complete is True


def test_partial_merge_keeps_previous_seats_and_does_not_claim_completeness():
    previous = BuildingCapacity(
        fetched_at=NOW.isoformat(),
        complete=True,
        rooms={450: RoomCapacity(301), 451: RoomCapacity(62)},
    )
    merged = merge(
        previous,
        {452: RoomCapacity(40)},
        (452,),
        NOW.isoformat(),
        partial=True,
    )
    assert set(merged.rooms) == {450, 451, 452}
    assert merged.complete is True

    first = merge(None, {452: RoomCapacity(40)}, (452,), NOW.isoformat(), partial=True)
    assert first.complete is False
    assert set(first.rooms) == {452}
    growing = merge(first, {451: RoomCapacity(62)}, (451,), NOW.isoformat(), partial=True)
    assert set(growing.rooms) == {451, 452}
    assert growing.complete is False


def test_with_capacity_attaches_seats_without_touching_courses():
    day = BuildingDay(
        id=126,
        name="上院",
        campus_id=3,
        campus_name="闵行校区",
        rooms=(room(450, "上院100"), room(451, "上院101")),
        course_data=True,
        occupancy_data=True,
        fetched_at=NOW.isoformat(),
    )
    capacity = BuildingCapacity(
        fetched_at="2026-12-01T00:00:00+00:00",
        complete=True,
        rooms={450: RoomCapacity(301, 0, None, "报告厅")},
    )
    merged = with_capacity(day, capacity)
    assert merged.rooms[0].seats == 301
    assert merged.rooms[0].room_type == "报告厅"
    assert merged.rooms[1].seats is None
    assert merged.capacity_fetched_at == "2026-12-01T00:00:00+00:00"
    assert merged.rooms[0].states == ("free",) * 14


def test_min_seats_excludes_rooms_without_a_known_capacity():
    day = BuildingDay(
        id=126,
        name="上院",
        campus_id=3,
        campus_name="闵行校区",
        rooms=(
            room(450, "上院100", seats=301),
            room(451, "上院101", seats=62),
            room(452, "上院102"),
        ),
        course_data=True,
        occupancy_data=True,
        fetched_at=NOW.isoformat(),
    )
    query = Query(start=parse_clock("16:00"), end=parse_clock("17:40"), min_seats=100)
    matches, total = match_rooms([day], query)
    assert [match.room.name for match in matches] == ["上院100"]
    assert total == 1
    assert room_match_payload(matches[0])["seats"] == 301


def test_room_freshness_uses_the_per_room_timestamp():
    assert room_is_fresh(RoomCapacity(62, fetched_at=NOW.isoformat()), NOW)
    assert not room_is_fresh(
        RoomCapacity(62, fetched_at=(NOW - timedelta(days=31)).isoformat()), NOW
    )
    assert not room_is_fresh(RoomCapacity(62), NOW)


async def test_capacity_round_trips_through_the_state_store():
    store = MemoryState()
    value = BuildingCapacity(
        fetched_at=NOW.isoformat(),
        complete=True,
        rooms={450: RoomCapacity(301, 0, None, "报告厅", NOW.isoformat())},
    )
    await save_capacity(store, 126, value)
    loaded = await load_capacity(store, 126)
    assert loaded == value
    await store.set("campus.capacity.126", "{broken")
    assert await load_capacity(store, 126) is None
