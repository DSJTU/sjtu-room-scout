from __future__ import annotations

from room_scout.store import MemoryState, SqliteState


async def test_memory_state_round_trips():
    store = MemoryState()
    assert await store.get("missing") is None
    await store.set("key", "first")
    await store.set("key", "second")
    assert await store.get("key") == "second"


async def test_sqlite_state_round_trips_and_survives_a_new_instance(tmp_path):
    path = tmp_path / "nested" / "state.db"
    store = SqliteState(path)
    assert await store.get("missing") is None
    await store.set("key", "first")
    await store.set("key", "second")
    assert await store.get("key") == "second"

    reopened = SqliteState(path)
    assert await reopened.get("key") == "second"
    await reopened.set("other", "value")
    assert await store.get("other") == "value"
