"""A tiny asynchronous key/value store used for the seat cache.

The application has no user accounts and no relational data. SQLite is used
only because it survives restarts and gives atomic writes without an extra
dependency. Values are JSON documents. Tests use ``MemoryState``.
"""

from __future__ import annotations

import asyncio
import os
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol


class StateStore(Protocol):
    async def get(self, key: str) -> str | None: ...

    async def set(self, key: str, value: str) -> None: ...


class MemoryState:
    """An in-process store; useful for tests and for explicitly ephemeral runs."""

    def __init__(self, values: dict[str, str] | None = None) -> None:
        self._values = dict(values or {})

    async def get(self, key: str) -> str | None:
        return self._values.get(key)

    async def set(self, key: str, value: str) -> None:
        self._values[key] = value


class SqliteState:
    """One ``state`` table in a local SQLite file.

    A connection is opened per operation: the cache is written rarely, and this
    avoids sharing a thread-bound sqlite3 handle with the event loop's workers.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self._init_lock = asyncio.Lock()
        self._ready = False

    async def init(self) -> None:
        if self._ready:
            return
        async with self._init_lock:
            if self._ready:
                return
            await asyncio.to_thread(self._init_sync)
            self._ready = True

    def _init_sync(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=10.0)) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.commit()

    async def get(self, key: str) -> str | None:
        await self.init()
        return await asyncio.to_thread(self._get_sync, key)

    def _get_sync(self, key: str) -> str | None:
        with closing(sqlite3.connect(self.path, timeout=10.0)) as connection:
            row = connection.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
        return str(row[0]) if row is not None else None

    async def set(self, key: str, value: str) -> None:
        await self.init()
        await asyncio.to_thread(self._set_sync, key, value)

    def _set_sync(self, key: str, value: str) -> None:
        with closing(sqlite3.connect(self.path, timeout=10.0)) as connection:
            connection.execute(
                """
                INSERT INTO state(key, value, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value=excluded.value,
                    updated_at=excluded.updated_at
                """,
                (key, value, datetime.now(UTC).isoformat()),
            )
            connection.commit()


def _cache_root() -> Path:
    """Return the platform cache root, honoring an explicit XDG override."""
    xdg_cache = os.environ.get("XDG_CACHE_HOME", "").strip()
    if xdg_cache:
        return Path(xdg_cache).expanduser()
    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
        if local_app_data:
            return Path(local_app_data).expanduser()
        return Path.home() / "AppData" / "Local"
    return Path.home() / ".cache"


def default_state_path() -> Path:
    return _cache_root() / "sjtu-room-scout" / "state.db"
