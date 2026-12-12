"""Detached QTabBar + QStackedWidget tab manager for aligned tabs-in-titlebar chrome."""

from __future__ import annotations

import time
from typing import Callable

from PySide6.QtCore import QEvent, QObject, QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QMouseEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QPushButton,
    QStackedWidget,
    QTabBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from lfr.privacy.containers import CONTAINERS, ContainerRegistry
from lfr.privacy.filter_lists import CompiledFilterEngine
from lfr.storage.session import TabSnapshot
from lfr.ui.icons import svg_icon, svg_pixmap
from lfr.ui.split_pane import SplitTabPane


class TopTabStrip(QWidget):
    """Frameless top titlebar combining LFR SVG logo, QTabBar, +Tab/containers, and window controls."""

    new_tab_requested = Signal(str)  # container_id

    def __init__(self, window: QMainWindow, tab_bar: QTabBar) -> None:
        super().__init__(window)
        self._window = window
        self._tab_bar = tab_bar
        self._drag_offset: QPoint | None = None

        self.setObjectName("TabCornerLeft")
        self.setFixedHeight(38)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 0, 0)
        layout.setSpacing(2)

        logo_icon = QLabel()
        logo_icon.setPixmap(svg_pixmap("lfr_brand", "#587dff", 18))
        logo_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(logo_icon, 0, Qt.AlignmentFlag.AlignVCenter)

        brand = QLabel("LFR")
        brand.setObjectName("BrandBadge")
        layout.addWidget(brand, 0, Qt.AlignmentFlag.AlignVCenter)

        self._tab_bar.setExpanding(False)
        self._tab_bar.setDrawBase(False)
        self._tab_bar.setUsesScrollButtons(True)
        self._tab_bar.installEventFilter(self)
        layout.addWidget(self._tab_bar, 0, Qt.AlignmentFlag.AlignBottom)

        plus_btn = QPushButton()
        plus_btn.setObjectName("NewTabPlusBtn")
        plus_btn.setIcon(svg_icon("plus", "#9aa4b2", 16))
        plus_btn.setIconSize(QSize(16, 16))
        plus_btn.setToolTip("New Tab (Ctrl+T)")
        plus_btn.clicked.connect(lambda: self.new_tab_requested.emit("default"))
        layout.addWidget(plus_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        container_btn = QToolButton()
        container_btn.setObjectName("ContainerMenuBtn")
        container_btn.setIcon(svg_icon("chevron_down", "#9aa4b2", 16))
        container_btn.setIconSize(QSize(16, 16))
        container_btn.setToolTip("Open Isolated Container Tab")
        container_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        cmenu = QMenu(container_btn)
        for spec in CONTAINERS:
            act = cmenu.addAction(f"New {spec.label} Tab")
            act.triggered.connect(lambda _=False, cid=spec.id: self.new_tab_requested.emit(cid))
        container_btn.setMenu(cmenu)
        layout.addWidget(container_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        layout.addStretch(1)

        min_btn = QPushButton()
        min_btn.setProperty("class", "win-btn")
        min_btn.setIcon(svg_icon("minus", "#9aa4b2", 16))
        min_btn.setIconSize(QSize(16, 16))
        min_btn.setToolTip("Minimize")
        min_btn.clicked.connect(window.showMinimized)

        self._max_btn = QPushButton()
        self._max_btn.setProperty("class", "win-btn")
        self._max_btn.setIcon(svg_icon("maximize", "#9aa4b2", 15))
        self._max_btn.setIconSize(QSize(15, 15))
        self._max_btn.setToolTip("Maximize / Restore")
        self._max_btn.clicked.connect(self._toggle_maximize)

        close_btn = QPushButton()
        close_btn.setObjectName("CloseBtn")
        close_btn.setProperty("class", "win-btn")
        close_btn.setIcon(svg_icon("close", "#9aa4b2", 16))
        close_btn.setIconSize(QSize(16, 16))
        close_btn.setToolTip("Close")
        close_btn.clicked.connect(window.close)

        layout.addWidget(min_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self._max_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(close_btn, 0, Qt.AlignmentFlag.AlignVCenter)

    def _toggle_maximize(self) -> None:
        if self._window.isMaximized():
            self._window.showNormal()
            self._max_btn.setIcon(svg_icon("maximize", "#9aa4b2", 15))
        else:
            self._window.showMaximized()
            self._max_btn.setIcon(svg_icon("restore", "#9aa4b2", 15))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if watched is self._tab_bar and event.type() == QEvent.Type.MouseButtonDblClick:
            mev = event
            if isinstance(mev, QMouseEvent) and self._tab_bar.tabAt(mev.position().toPoint()) == -1:
                self._toggle_maximize()
                return True
        return super().eventFilter(watched, event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self._window.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            if self._window.isMaximized():
                self._window.showNormal()
                self._max_btn.setIcon(svg_icon("maximize", "#9aa4b2", 15))
            self._window.move(event.globalPosition().toPoint() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._toggle_maximize()
        super().mouseDoubleClickEvent(event)


class BrowserTabWidget(QWidget):
    """Manages multi-tab lifecycle, container badges, and idle tab hibernation."""

    active_tab_changed = Signal(object)  # SplitTabPane | None
    preview_requested = Signal(str, str)
    wallpaper_pick_requested = Signal()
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

        self.tab_bar = QTabBar(self)
        self.tab_bar.setTabsClosable(True)
        self.tab_bar.setMovable(True)
        self.tab_bar.setIconSize(QSize(16, 16))
        self.tab_bar.setElideMode(Qt.TextElideMode.ElideRight)

        self.stack = QStackedWidget(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.stack)

        self._containers = container_registry
        self._get_engine = filter_engine_provider
        self._get_lite_mode = lite_mode_provider
        self._closed_history: list[TabSnapshot] = []

        self.tab_bar.installEventFilter(self)
        self.tab_bar.tabCloseRequested.connect(self.close_tab)
        self.tab_bar.tabMoved.connect(self._on_tab_moved)
        self.tab_bar.currentChanged.connect(self._on_current_changed)

        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(60_000)
        self._idle_timer.timeout.connect(self.hibernate_idle_tabs)
        self._idle_timer.start()

    def count(self) -> int:
        return self.stack.count()

    def currentIndex(self) -> int:
        return self.tab_bar.currentIndex()

    def setCurrentIndex(self, index: int) -> None:
        self.tab_bar.setCurrentIndex(index)
        self.stack.setCurrentIndex(index)

    def currentWidget(self) -> QWidget | None:
        return self.stack.currentWidget()

    def widget(self, index: int) -> QWidget | None:
        return self.stack.widget(index)

    def indexOf(self, widget: QWidget) -> int:
        return self.stack.indexOf(widget)

    def removeTab(self, index: int) -> None:
        w = self.stack.widget(index)
        if w is not None:
            self.stack.removeWidget(w)
        self.tab_bar.removeTab(index)

    def _on_tab_moved(self, from_idx: int, to_idx: int) -> None:
        w = self.stack.widget(from_idx)
        if w is not None:
            self.stack.removeWidget(w)
            self.stack.insertWidget(to_idx, w)
            self.stack.setCurrentIndex(self.tab_bar.currentIndex())
        self.session_dirty.emit()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if watched is self.tab_bar and event.type() == QEvent.Type.MouseButtonRelease:
            mouse_ev = event
            if isinstance(mouse_ev, QMouseEvent) and mouse_ev.button() == Qt.MouseButton.MiddleButton:
                idx = self.tab_bar.tabAt(mouse_ev.position().toPoint())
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
            parent=self.stack,
        )
        pane.active_state_changed.connect(lambda p=pane: self._on_pane_state_changed(p))
        pane.icon_changed.connect(lambda icon, p=pane: self._on_pane_icon_changed(p, icon))
        pane.preview_requested.connect(self.preview_requested.emit)
        pane.wallpaper_pick_requested.connect(self.wallpaper_pick_requested.emit)
        pane.new_tab_requested.connect(
            lambda target, cid: self.add_browser_tab(url=target, container_id=cid, switch_to=True)
        )
        pane.page_visited.connect(self.page_visited.emit)

        prefix = f"[{spec.label}] " if spec.id != "default" else ""
        idx = self.stack.addWidget(pane)
        self.tab_bar.insertTab(idx, svg_icon("lfr_brand", spec.accent_color, 16), f"{prefix}New Tab")
        self.tab_bar.setTabToolTip(idx, f"Container: {spec.label}")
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
        else:
            self.stack.setCurrentIndex(self.tab_bar.currentIndex())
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
        if 0 <= index < self.stack.count():
            self.stack.setCurrentIndex(index)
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
            if len(title) > 24:
                title = title[:22] + "…"
            prefix = f"[{pane.container_spec.label}] " if pane.container_spec.id != "default" else ""
            hib = "💤 " if pane.is_hibernated else ""
            split_tag = " ⫼" if pane.is_split() else ""
            self.tab_bar.setTabText(idx, f"{hib}{prefix}{title}{split_tag}")
        if pane is self.current_pane():
            self.active_tab_changed.emit(pane)
        self.session_dirty.emit()

    def _on_pane_icon_changed(self, pane: SplitTabPane, icon: QIcon) -> None:
        idx = self.indexOf(pane)
        if idx >= 0 and not icon.isNull():
            self.tab_bar.setTabIcon(idx, icon)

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
