"""Multi-tab QTabWidget with container isolation, hibernation, and closed-tab undo."""

from __future__ import annotations

import time
from typing import Callable

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QTabBar, QTabWidget, QWidget

from lfr.privacy.containers import ContainerRegistry
from lfr.privacy.filter_lists import CompiledFilterEngine
from lfr.storage.session import TabSnapshot
from lfr.ui.split_pane import SplitTabPane


class BrowserTabWidget(QTabWidget):
    """Manages multi-tab lifecycle, container badges, and idle tab hibernation."""

    active_tab_changed = Signal(object)  # SplitTabPane | None
    preview_requested = Signal(str, str)
    page_visited = Signal(str, str)
    session_dirty = Signal()

    IDLE_HIBERNATE_SECONDS = 600.0  # 10 minutes

    def __init__(
        self,
        container_registry: ContainerRegistry,
        filter_engine_provider: Callable[[], CompiledFilterEngine],
        lite_mode_provider: Callable[[], bool],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("BrowserTabs")
        self.setTabsClosable(True)
        self.setMovable(True)
        self.setDocumentMode(True)
        self.setElideMode(Qt.TextElideMode.ElideRight)

        self._containers = container_registry
        self._get_engine = filter_engine_provider
        self._get_lite_mode = lite_mode_provider
        self._closed_history: list[TabSnapshot] = []

        self.tabBar().installEventFilter(self)
        self.tabCloseRequested.connect(self.close_tab)
        self.currentChanged.connect(self._on_current_changed)

        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(60_000)
        self._idle_timer.timeout.connect(self.hibernate_idle_tabs)
        self._idle_timer.start()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if watched is self.tabBar() and event.type() == QEvent.Type.MouseButtonRelease:
            mouse_ev = event
            if isinstance(mouse_ev, QMouseEvent) and mouse_ev.button() == Qt.MouseButton.MiddleButton:
                idx = self.tabBar().tabAt(mouse_ev.position().toPoint())
                if idx >= 0:
                    self.close_tab(idx)
                    return True
        return super().eventFilter(watched, event)

    def add_browser_tab(
        self,
        url: str = "lfr://newtab",
        container_id: str = "default",
        secondary_url: str | None = None,
        switch_to: bool = True,
    ) -> SplitTabPane:
        spec = self._containers.get_spec(container_id)
        profile = self._containers.get_profile(spec.id)
        pane = SplitTabPane(
            profile=profile,
            container_spec=spec,
            filter_engine_provider=self._get_engine,
            lite_mode_provider=self._get_lite_mode,
            initial_url=url,
            secondary_url=secondary_url,
            parent=self,
        )
        pane.active_state_changed.connect(lambda p=pane: self._on_pane_state_changed(p))
        pane.preview_requested.connect(self.preview_requested.emit)
        pane.new_tab_requested.connect(
            lambda target, cid: self.add_browser_tab(url=target, container_id=cid, switch_to=True)
        )
        pane.page_visited.connect(self.page_visited.emit)

        prefix = f"[{spec.label}] " if spec.id != "default" else ""
        idx = self.addTab(pane, f"{prefix}New Tab")
        self.setTabToolTip(idx, f"Container: {spec.label}")
        if switch_to:
            self.setCurrentIndex(idx)
        self.session_dirty.emit()
        return pane

    def current_pane(self) -> SplitTabPane | None:
        widget = self.currentWidget()
        return widget if isinstance(widget, SplitTabPane) else None

    def close_tab(self, index: int) -> None:
        pane = self.widget(index)
        if isinstance(pane, SplitTabPane):
            p_url, p_title, s_url, s_title = pane.snapshot_urls()
            self._closed_history.append(
                TabSnapshot(
                    primary_url=p_url,
                    primary_title=p_title,
                    secondary_url=s_url,
                    secondary_title=s_title,
                    container_id=pane.container_spec.id,
                )
            )
            pane.deleteLater()
        self.removeTab(index)
        if self.count() == 0:
            self.add_browser_tab("lfr://newtab")
        self.session_dirty.emit()

    def reopen_last_closed_tab(self) -> None:
        if not self._closed_history:
            return
        snap = self._closed_history.pop()
        self.add_browser_tab(
            url=snap.primary_url,
            container_id=snap.container_id,
            secondary_url=snap.secondary_url,
            switch_to=True,
        )

    def _on_current_changed(self, index: int) -> None:
        pane = self.widget(index)
        if isinstance(pane, SplitTabPane):
            pane.last_active_ts = time.time()
            if pane.is_hibernated:
                pane.wake()
            self.active_tab_changed.emit(pane)
        else:
            self.active_tab_changed.emit(None)
        self.session_dirty.emit()

    def _on_pane_state_changed(self, pane: SplitTabPane) -> None:
        idx = self.indexOf(pane)
        if idx >= 0:
            title = pane.current_title() or "New Tab"
            if len(title) > 26:
                title = title[:24] + "…"
            prefix = f"[{pane.container_spec.label}] " if pane.container_spec.id != "default" else ""
            hib = "💤 " if pane.is_hibernated else ""
            split_tag = " ⫼" if pane.is_split() else ""
            self.setTabText(idx, f"{hib}{prefix}{title}{split_tag}")
        if pane is self.current_pane():
            self.active_tab_changed.emit(pane)
        self.session_dirty.emit()

    def hibernate_idle_tabs(self, force_all_inactive: bool = False) -> int:
        now = time.time()
        count = 0
        current = self.current_pane()
        for idx in range(self.count()):
            pane = self.widget(idx)
            if not isinstance(pane, SplitTabPane) or pane is current or pane.is_hibernated:
                continue
            if force_all_inactive or (now - pane.last_active_ts) >= self.IDLE_HIBERNATE_SECONDS:
                pane.hibernate()
                count += 1
        return count

    def export_snapshots(self) -> tuple[list[TabSnapshot], int]:
        snaps: list[TabSnapshot] = []
        for idx in range(self.count()):
            pane = self.widget(idx)
            if isinstance(pane, SplitTabPane):
                p_url, p_title, s_url, s_title = pane.snapshot_urls()
                snaps.append(
                    TabSnapshot(
                        primary_url=p_url,
                        primary_title=p_title,
                        secondary_url=s_url,
                        secondary_title=s_title,
                        container_id=pane.container_spec.id,
                    )
                )
        return snaps, max(0, self.currentIndex())
