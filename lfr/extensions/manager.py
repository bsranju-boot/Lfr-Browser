"""QWebEngineExtensionManager wrapper for loading and toggling unpacked extensions."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal
from PySide6.QtWebEngineCore import QWebEngineProfile


@dataclass(frozen=True, slots=True)
class ExtensionRecord:
    id: str
    name: str
    path: str
    enabled: bool
    error: str = ""


class ExtensionController(QObject):
    """Wires QWebEngineProfile.extensionManager() for unpacked Chromium extensions."""

    extensions_changed = Signal()

    def __init__(self, profile: QWebEngineProfile, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._profile = profile
        self._manager: Any = None
        if hasattr(profile, "extensionManager"):
            self._manager = profile.extensionManager()
            if self._manager is not None:
                if hasattr(self._manager, "loadFinished"):
                    self._manager.loadFinished.connect(lambda _ext: self.extensions_changed.emit())
                if hasattr(self._manager, "unloadFinished"):
                    self._manager.unloadFinished.connect(lambda _ext: self.extensions_changed.emit())
                if hasattr(self._manager, "installFinished"):
                    self._manager.installFinished.connect(lambda _ext: self.extensions_changed.emit())

    @property
    def is_supported(self) -> bool:
        return self._manager is not None

    def load_unpacked(self, directory: Path) -> bool:
        """Load an unpacked extension folder containing manifest.json."""
        if self._manager is None:
            return False
        ext_dir = Path(directory)
        if not ext_dir.is_dir() or not (ext_dir / "manifest.json").exists():
            return False
        self._manager.loadExtension(str(ext_dir))
        return True

    def list_extensions(self) -> list[ExtensionRecord]:
        if self._manager is None:
            return []
        records: list[ExtensionRecord] = []
        for ext in self._manager.extensions():
            records.append(
                ExtensionRecord(
                    id=str(ext.id()),
                    name=str(ext.name()),
                    path=str(ext.path()),
                    enabled=bool(ext.isEnabled()),
                    error=str(ext.error() or ""),
                )
            )
        return records

    def set_enabled(self, ext_id: str, enabled: bool) -> bool:
        if self._manager is None:
            return False
        for ext in self._manager.extensions():
            if str(ext.id()) == ext_id:
                self._manager.setExtensionEnabled(ext, enabled)
                self.extensions_changed.emit()
                return True
        return False

    def unload_extension(self, ext_id: str) -> bool:
        if self._manager is None:
            return False
        for ext in self._manager.extensions():
            if str(ext.id()) == ext_id:
                self._manager.unloadExtension(ext)
                return True
        return False
