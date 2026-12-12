"""Split-screen dual QWebEngineView pane with hibernation and cosmetic injection."""

from __future__ import annotations

import time
from typing import Callable
from urllib.parse import parse_qs, urlparse

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QFocusEvent, QIcon
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QLabel, QPushButton, QSplitter, QVBoxLayout, QWidget

from lfr.privacy.containers import ContainerSpec
from lfr.privacy.filter_lists import CompiledFilterEngine
from lfr.privacy.injection import inject_cosmetic_into_page


class LfrWebPage(QWebEnginePage):
    """Custom QWebEnginePage intercepting lfr://preview, wallpaper picker, and popup windows."""

    preview_requested = Signal(str, str)
    wallpaper_pick_requested = Signal()
    new_tab_requested = Signal(str)

    def acceptNavigationRequest(  # noqa: N802
        self,
        url: QUrl,
        nav_type: QWebEnginePage.NavigationType,
        is_main_frame: bool,
    ) -> bool:
        if url.scheme().lower() == "lfr":
            host = url.host().lower()
            if host == "preview":
                qs = parse_qs(url.query())
                target = (qs.get("url") or [""])[0]
                title = (qs.get("title") or ["Preview"])[0]
                if target:
                    self.preview_requested.emit(target, title)
                return False
            if host == "pick-wallpaper":
                self.wallpaper_pick_requested.emit()
                return False
        return super().acceptNavigationRequest(url, nav_type, is_main_frame)

    def createWindow(self, window_type: QWebEnginePage.WebWindowType) -> QWebEnginePage:  # noqa: N802
        # Spawn a lightweight ephemeral page to capture target URL and open in a new tab.
        catcher = QWebEnginePage(self.profile(), self)

        def _forward_url(u: QUrl) -> None:
            url_str = u.toString()
            if url_str:
                self.new_tab_requested.emit(url_str)
            catcher.deleteLater()

        catcher.urlChanged.connect(_forward_url)
        return catcher


class LfrWebView(QWebEngineView):
    """QWebEngineView that notifies when it receives user focus."""

    activated = Signal(object)

    def focusInEvent(self, event: QFocusEvent) -> None:  # noqa: N802
        super().focusInEvent(event)
        self.activated.emit(self)


class SplitTabPane(QWidget):
    """Tab body supporting single or split-screen dual QWebEngineView panes and hibernation."""

    active_state_changed = Signal()
    icon_changed = Signal(object)  # QIcon
    preview_requested = Signal(str, str)
    wallpaper_pick_requested = Signal()
    new_tab_requested = Signal(str, str)  # url, container_id
    page_visited = Signal(str, str)  # url, title

    def __init__(
        self,
        profile: QWebEngineProfile,
        container_spec: ContainerSpec,
        filter_engine_provider: Callable[[], CompiledFilterEngine],
        lite_mode_provider: Callable[[], bool],
        initial_url: str = "lfr://newtab",
        secondary_url: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._profile = profile
        self.container_spec = container_spec
        self._get_engine = filter_engine_provider
        self._get_lite_mode = lite_mode_provider

        self.is_hibernated: bool = False
        self.last_active_ts: float = time.time()

        self._saved_primary_url = initial_url
        self._saved_primary_title = "New Tab"
        self._saved_secondary_url = secondary_url
        self._saved_secondary_title = ""

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)

        self._splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self._splitter.setHandleWidth(3)
        self._splitter.setStyleSheet("QSplitter::handle { background-color: #253142; }")
        self._layout.addWidget(self._splitter)

        self._hibernation_panel: QWidget | None = None
        self.primary_view: LfrWebView | None = None
        self.secondary_view: LfrWebView | None = None
        self._active_view: LfrWebView | None = None

        self._build_primary_view(initial_url)
        if secondary_url:
            self.enable_split(secondary_url)

    def _configure_settings(self, page: QWebEnginePage) -> None:
        settings = page.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, True)
        settings.setAttribute(
            QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture,
            self._get_lite_mode(),
        )

    def _create_web_view(self, url: str) -> LfrWebView:
        view = LfrWebView(self._splitter)
        page = LfrWebPage(self._profile, view)
        self._configure_settings(page)
        view.setPage(page)

        page.preview_requested.connect(self.preview_requested.emit)
        page.wallpaper_pick_requested.connect(self.wallpaper_pick_requested.emit)
        page.new_tab_requested.connect(
            lambda target: self.new_tab_requested.emit(target, self.container_spec.id)
        )
        view.activated.connect(self._set_active_view)
        view.urlChanged.connect(lambda _u, v=view: self._on_view_url_changed(v))
        view.titleChanged.connect(lambda _t, v=view: self._on_view_title_changed(v))
        view.iconChanged.connect(lambda icon, v=view: self._on_view_icon_changed(v, icon))
        view.loadFinished.connect(lambda ok, v=view: self._on_load_finished(v, ok))
        view.load(QUrl(url))
        return view

    def _build_primary_view(self, url: str) -> None:
        self.primary_view = self._create_web_view(url)
        self._splitter.addWidget(self.primary_view)
        self._active_view = self.primary_view

    def _set_active_view(self, view: LfrWebView) -> None:
        self._active_view = view
        self.active_state_changed.emit()

    def active_view(self) -> LfrWebView | None:
        return self._active_view or self.primary_view

    def current_url(self) -> str:
        view = self.active_view()
        if view is not None:
            return view.url().toString()
        return self._saved_primary_url

    def current_title(self) -> str:
        view = self.active_view()
        if view is not None:
            return view.title() or self.current_url()
        return self._saved_primary_title or self._saved_primary_url

    def is_split(self) -> bool:
        return self.secondary_view is not None

    def enable_split(self, url: str = "lfr://newtab") -> None:
        if self.is_hibernated:
            self.wake()
        if self.secondary_view is not None:
            return
        self.secondary_view = self._create_web_view(url)
        self._splitter.addWidget(self.secondary_view)
        self._splitter.setSizes([1, 1])
        self._active_view = self.secondary_view
        self.active_state_changed.emit()

    def disable_split(self) -> None:
        if self.secondary_view is None:
            return
        self._saved_secondary_url = None
        self._saved_secondary_title = ""
        self.secondary_view.setParent(None)
        self.secondary_view.deleteLater()
        self.secondary_view = None
        self._active_view = self.primary_view
        self.active_state_changed.emit()

    def toggle_split(self, url: str = "lfr://newtab") -> bool:
        if self.is_split():
            self.disable_split()
            return False
        self.enable_split(url)
        return True

    def navigate(self, url: str) -> None:
        if self.is_hibernated:
            self._saved_primary_url = url
            self.wake()
            return
        view = self.active_view()
        if view is not None:
            view.load(QUrl(url))

    def _on_view_url_changed(self, view: LfrWebView) -> None:
        if view is self.primary_view:
            self._saved_primary_url = view.url().toString()
        elif view is self.secondary_view:
            self._saved_secondary_url = view.url().toString()
        if view is self.active_view():
            self.active_state_changed.emit()

    def _on_view_title_changed(self, view: LfrWebView) -> None:
        if view is self.primary_view:
            self._saved_primary_title = view.title()
        elif view is self.secondary_view:
            self._saved_secondary_title = view.title()
        if view is self.active_view():
            self.active_state_changed.emit()

    def _on_view_icon_changed(self, view: LfrWebView, icon: QIcon) -> None:
        if view is self.primary_view and not icon.isNull():
            self.icon_changed.emit(icon)

    def _on_load_finished(self, view: LfrWebView, ok: bool) -> None:
        if not ok:
            return
        url_str = view.url().toString()
        title = view.title() or url_str
        self.page_visited.emit(url_str, title)

        host = urlparse(url_str).hostname or ""
        if host and not url_str.startswith("lfr://"):
            engine = self._get_engine()
            cosmetic_css = engine.build_cosmetic_css(host)
            inject_cosmetic_into_page(
                view.page(),
                cosmetic_css=cosmetic_css,
                lite_mode=self._get_lite_mode(),
            )
        if view is self.active_view():
            self.active_state_changed.emit()

    # -- Tab Hibernation ----------------------------------------------------

    def hibernate(self) -> None:
        if self.is_hibernated or self.primary_view is None:
            return
        self._saved_primary_url = self.primary_view.url().toString() or self._saved_primary_url
        self._saved_primary_title = self.primary_view.title() or self._saved_primary_title
        if self.secondary_view is not None:
            self._saved_secondary_url = self.secondary_view.url().toString()
            self._saved_secondary_title = self.secondary_view.title()
            self.secondary_view.deleteLater()
            self.secondary_view = None

        self.primary_view.deleteLater()
        self.primary_view = None
        self._active_view = None
        self.is_hibernated = True

        self._splitter.hide()
        panel = QWidget(self)
        box = QVBoxLayout(panel)
        box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl = QLabel(f"Tab Hibernated to Save Memory\n{self._saved_primary_title}\n{self._saved_primary_url}")
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setStyleSheet("color: #8b949e; font-size: 14px;")
        wake_btn = QPushButton("Wake Tab")
        wake_btn.setProperty("class", "primary-btn")
        wake_btn.clicked.connect(self.wake)
        box.addWidget(lbl)
        box.addWidget(wake_btn, alignment=Qt.AlignmentFlag.AlignCenter)
        self._hibernation_panel = panel
        self._layout.addWidget(panel)
        self.active_state_changed.emit()

    def wake(self) -> None:
        if not self.is_hibernated:
            return
        if self._hibernation_panel is not None:
            self._layout.removeWidget(self._hibernation_panel)
            self._hibernation_panel.deleteLater()
            self._hibernation_panel = None

        self._splitter.show()
        self.is_hibernated = False
        self.last_active_ts = time.time()
        self._build_primary_view(self._saved_primary_url or "lfr://newtab")
        if self._saved_secondary_url:
            self.enable_split(self._saved_secondary_url)
        self.active_state_changed.emit()

    def snapshot_urls(self) -> tuple[str, str, str | None, str]:
        p_url = (
            self.primary_view.url().toString()
            if self.primary_view is not None
            else self._saved_primary_url
        )
        p_title = (
            self.primary_view.title()
            if self.primary_view is not None
            else self._saved_primary_title
        )
        s_url = (
            self.secondary_view.url().toString()
            if self.secondary_view is not None
            else self._saved_secondary_url
        )
        s_title = (
            self.secondary_view.title()
            if self.secondary_view is not None
            else self._saved_secondary_title
        )
        return p_url, p_title, s_url, s_title
