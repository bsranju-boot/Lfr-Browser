"""Session snapshot, crash recovery, and tab hibernation state helpers."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from lfr.storage.db import BrowserDatabase


@dataclass(slots=True)
class PaneSnapshot:
    url: str
    title: str = ""


@dataclass(slots=True)
class TabSnapshot:
    primary_url: str
    primary_title: str = ""
    secondary_url: str | None = None
    secondary_title: str = ""
    container_id: str = "default"
    lite_mode: bool = False


class SessionStore:
    """Persists open tab snapshots and clean-shutdown flags for crash recovery."""

    _KEY_CLEAN_EXIT = "session_clean_exit"
    _KEY_TABS = "session_tabs"
    _KEY_ACTIVE_INDEX = "session_active_index"

    def __init__(self, db: BrowserDatabase) -> None:
        self._db = db

    def mark_running(self) -> None:
        """Mark session dirty at startup so an unexpected termination is detected."""
        self._db.set_state(self._KEY_CLEAN_EXIT, False)

    def mark_clean_exit(self) -> None:
        """Mark session cleanly closed on normal window shutdown."""
        self._db.set_state(self._KEY_CLEAN_EXIT, True)

    def had_unclean_exit(self) -> bool:
        clean = self._db.get_state(self._KEY_CLEAN_EXIT, True)
        return clean is False and len(self.load_tabs()) > 0

    def save_tabs(self, tabs: list[TabSnapshot], active_index: int) -> None:
        serialized = [asdict(tab) for tab in tabs]
        self._db.set_state(self._KEY_TABS, serialized)
        self._db.set_state(self._KEY_ACTIVE_INDEX, active_index)

    def load_tabs(self) -> list[TabSnapshot]:
        raw: list[dict[str, Any]] = self._db.get_state(self._KEY_TABS, []) or []
        snapshots: list[TabSnapshot] = []
        for item in raw:
            if not isinstance(item, dict) or not item.get("primary_url"):
                continue
            snapshots.append(
                TabSnapshot(
                    primary_url=str(item["primary_url"]),
                    primary_title=str(item.get("primary_title", "")),
                    secondary_url=item.get("secondary_url"),
                    secondary_title=str(item.get("secondary_title", "")),
                    container_id=str(item.get("container_id", "default")),
                    lite_mode=bool(item.get("lite_mode", False)),
                )
            )
        return snapshots

    def load_active_index(self) -> int:
        val = self._db.get_state(self._KEY_ACTIVE_INDEX, 0)
        return int(val) if isinstance(val, int) and val >= 0 else 0
