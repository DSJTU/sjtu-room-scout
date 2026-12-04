from __future__ import annotations

from pathlib import Path

from room_scout.store import MemoryState, SqliteState, default_state_path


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


def test_default_state_path_respects_xdg_cache_home(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert default_state_path() == tmp_path / "sjtu-room-scout" / "state.db"


def test_default_state_path_falls_back_to_home(monkeypatch):
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    assert default_state_path() == Path.home() / ".cache" / "sjtu-room-scout" / "state.db"
