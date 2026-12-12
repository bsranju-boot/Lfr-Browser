"""SQLite persistence layer for history, bookmarks, crash recovery, and shield stats."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True, slots=True)
class HistoryEntry:
    id: int
    url: str
    title: str
    visited_at: str
    visit_count: int


@dataclass(frozen=True, slots=True)
class BookmarkEntry:
    id: int
    url: str
    title: str
    folder: str
    created_at: str


class BrowserDatabase:
    """Thread-safe-per-connection SQLite wrapper for LFR local state."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._closed = False
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                PRAGMA foreign_keys=ON;

                CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL DEFAULT '',
                    visited_at TEXT NOT NULL,
                    visit_count INTEGER NOT NULL DEFAULT 1
                );

                CREATE INDEX IF NOT EXISTS idx_history_visited_at
                    ON history(visited_at DESC);

                CREATE TABLE IF NOT EXISTS bookmarks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL DEFAULT '',
                    folder TEXT NOT NULL DEFAULT 'Bookmarks',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS app_state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS shield_totals (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    total_blocked INTEGER NOT NULL DEFAULT 0,
                    total_bytes_saved INTEGER NOT NULL DEFAULT 0,
                    total_params_stripped INTEGER NOT NULL DEFAULT 0,
                    total_https_upgrades INTEGER NOT NULL DEFAULT 0
                );

                INSERT OR IGNORE INTO shield_totals (id) VALUES (1);
                """
            )

    @property
    def is_closed(self) -> bool:
        return self._closed

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self._conn.close()

    # -- History ------------------------------------------------------------

    def record_visit(self, url: str, title: str = "") -> None:
        """Insert or update a visited URL in browsing history."""
        if self._closed or not url or url.startswith(("lfr://", "about:", "devtools:", "data:")):
            return
        now = _utc_now()
        clean_title = (title or url).strip()
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO history (url, title, visited_at, visit_count)
                VALUES (?, ?, ?, 1)
                ON CONFLICT(url) DO UPDATE SET
                    title = CASE WHEN excluded.title != '' THEN excluded.title ELSE history.title END,
                    visited_at = excluded.visited_at,
                    visit_count = history.visit_count + 1
                """,
                (url, clean_title, now),
            )

    def search_history(self, query: str = "", limit: int = 50) -> list[HistoryEntry]:
        """Return recent history entries optionally filtered by URL/title substring."""
        if query.strip():
            like = f"%{query.strip()}%"
            rows = self._conn.execute(
                """
                SELECT id, url, title, visited_at, visit_count
                FROM history
                WHERE url LIKE ? OR title LIKE ?
                ORDER BY visited_at DESC
                LIMIT ?
                """,
                (like, like, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT id, url, title, visited_at, visit_count
                FROM history
                ORDER BY visited_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [HistoryEntry(**dict(row)) for row in rows]

    def clear_history(self) -> None:
        with self._conn:
            self._conn.execute("DELETE FROM history")

    # -- Bookmarks ----------------------------------------------------------

    def add_bookmark(self, url: str, title: str = "", folder: str = "Bookmarks") -> None:
        if not url:
            return
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO bookmarks (url, title, folder, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    title = excluded.title,
                    folder = excluded.folder
                """,
                (url, (title or url).strip(), folder, _utc_now()),
            )

    def remove_bookmark(self, url: str) -> None:
        with self._conn:
            self._conn.execute("DELETE FROM bookmarks WHERE url = ?", (url,))

    def is_bookmarked(self, url: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM bookmarks WHERE url = ? LIMIT 1", (url,)
        ).fetchone()
        return row is not None

    def list_bookmarks(self, query: str = "") -> list[BookmarkEntry]:
        if query.strip():
            like = f"%{query.strip()}%"
            rows = self._conn.execute(
                """
                SELECT id, url, title, folder, created_at
                FROM bookmarks
                WHERE url LIKE ? OR title LIKE ? OR folder LIKE ?
                ORDER BY created_at DESC
                """,
                (like, like, like),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT id, url, title, folder, created_at
                FROM bookmarks
                ORDER BY created_at DESC
                """
            ).fetchall()
        return [BookmarkEntry(**dict(row)) for row in rows]

    # -- Session / Crash Recovery -------------------------------------------

    def set_state(self, key: str, value: Any) -> None:
        payload = json.dumps(value)
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO app_state (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = excluded.updated_at
                """,
                (key, payload, _utc_now()),
            )

    def get_state(self, key: str, default: Any = None) -> Any:
        row = self._conn.execute(
            "SELECT value FROM app_state WHERE key = ?", (key,)
        ).fetchone()
        if row is None:
            return default
        try:
            return json.loads(row["value"])
        except json.JSONDecodeError:
            return default

    # -- Shield Metrics -----------------------------------------------------

    def add_shield_metrics(
        self,
        blocked: int = 0,
        bytes_saved: int = 0,
        params_stripped: int = 0,
        https_upgrades: int = 0,
    ) -> None:
        with self._conn:
            self._conn.execute(
                """
                UPDATE shield_totals
                SET total_blocked = total_blocked + ?,
                    total_bytes_saved = total_bytes_saved + ?,
                    total_params_stripped = total_params_stripped + ?,
                    total_https_upgrades = total_https_upgrades + ?
                WHERE id = 1
                """,
                (blocked, bytes_saved, params_stripped, https_upgrades),
            )

    def get_shield_totals(self) -> dict[str, int]:
        row = self._conn.execute(
            """
            SELECT total_blocked, total_bytes_saved, total_params_stripped, total_https_upgrades
            FROM shield_totals WHERE id = 1
            """
        ).fetchone()
        return dict(row) if row else {
            "total_blocked": 0,
            "total_bytes_saved": 0,
            "total_params_stripped": 0,
            "total_https_upgrades": 0,
        }
