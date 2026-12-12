"""Frameless QMainWindow with tabs-in-titlebar glass chrome, crash recovery, and feature wiring."""

from __future__ import annotations

import threading
from pathlib import Path
from urllib.parse import urlparse

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizeGrip,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from lfr.extensions.manager import ExtensionController
from lfr.privacy.containers import ContainerRegistry
from lfr.privacy.cookies import CookiePolicyState
from lfr.privacy.filter_lists import FilterListManager
from lfr.privacy.injection import install_privacy_scripts_on_profile
from lfr.privacy.interceptor import ShieldRequestInterceptor
from lfr.search.pages import LfrUrlSchemeHandler
from lfr.storage.archiver import archive_page_to_markdown
from lfr.storage.db import BrowserDatabase
from lfr.storage.session import SessionStore
from lfr.ui.dialogs import ExtensionsDialog, LibraryDialog
from lfr.ui.icons import svg_icon
from lfr.ui.navbar import NavBar
from lfr.ui.preview_drawer import PreviewDrawer
from lfr.ui.shield_popup import ShieldPopup
from lfr.ui.split_pane import SplitTabPane
from lfr.ui.tab_manager import BrowserTabWidget, TopTabStrip
from lfr.ui.theme import DARK_QSS
from lfr.ui.waterfall_inspector import WaterfallInspectorDock


class MainWindow(QMainWindow):
    """Main LFR browser window orchestrating glass UI, privacy engine, search, and storage."""

    filter_lists_updated = Signal(dict)

    def __init__(
        self,
        data_dir: Path,
        db: BrowserDatabase,
        session_store: SessionStore,
        filter_manager: FilterListManager,
        interceptor: ShieldRequestInterceptor,
        cookie_policy: CookiePolicyState,
        container_registry: ContainerRegistry,
        scheme_handler: LfrUrlSchemeHandler,
        auto_download_filters: bool = True,
    ) -> None:
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setWindowIcon(svg_icon("lfr_brand", "#587dff", 24))
        self.resize(1380, 860)
        self.setStyleSheet(DARK_QSS)

        self._data_dir = Path(data_dir)
        self._db = db
        self._session_store = session_store
        self._filter_manager = filter_manager
        self._interceptor = interceptor
        self._cookie_policy = cookie_policy
        self._containers = container_registry
        self._scheme_handler = scheme_handler

        # Pre-initialize default profile and install scheme handler + privacy scripts.
        self._default_profile = self._containers.get_profile("default")
        self._install_scheme_and_scripts_for_profile(self._default_profile)
        self._ext_controller = ExtensionController(self._default_profile, self)

        root = QWidget()
        root.setObjectName("RootContainer")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Tabs & Preview Drawer
        self._workspace_splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self._tabs = BrowserTabWidget(
            container_registry=self._containers,
            filter_engine_provider=lambda: self._filter_manager.engine,
            lite_mode_provider=lambda: self._interceptor.lite_mode,
            parent=self,
        )
        self._preview_drawer = PreviewDrawer(self._default_profile, self)
        self._workspace_splitter.addWidget(self._tabs)
        self._workspace_splitter.addWidget(self._preview_drawer)
        self._workspace_splitter.setStretchFactor(0, 3)
        self._workspace_splitter.setStretchFactor(1, 1)

        # Row 1: Combined Top Tab Strip + Window Controls
        self._top_strip = TopTabStrip(self, self._tabs.tab_bar)
        root_layout.addWidget(self._top_strip)

        # Row 2: Sleek NavBar
        self._navbar = NavBar(self)
        root_layout.addWidget(self._navbar)

        # Optional Crash Recovery Banner
        self._crash_banner = self._build_crash_banner()
        root_layout.addWidget(self._crash_banner)

        # Row 3: Full-bleed Browser Viewport + Preview Drawer
        root_layout.addWidget(self._workspace_splitter, 1)

        # Bottom status bar with clean vertical padding so text is never clipped
        status_bar = QWidget(self)
        status_bar.setFixedHeight(22)
        status_bar.setStyleSheet("background-color: #0b0c0e; border-top: 1px solid #191b22;")
        grip_row = QHBoxLayout(status_bar)
        grip_row.setContentsMargins(12, 0, 2, 0)
        self._status_lbl = QLabel("LFR Shield Active")
        self._status_lbl.setStyleSheet("color: #8b949e; font-size: 11px;")
        grip_row.addWidget(self._status_lbl, 1, Qt.AlignmentFlag.AlignVCenter)
        grip_row.addWidget(QSizeGrip(self), 0, Qt.AlignmentFlag.AlignBottom)
        root_layout.addWidget(status_bar)

        self.setCentralWidget(root)

        self._waterfall = WaterfallInspectorDock(self)
        self._waterfall.hide()
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self._waterfall)

        self._shield_popup = ShieldPopup(self)
        self._wire_signals()
        self._setup_shortcuts()
        self._refresh_autocomplete()

        if self._session_store.had_unclean_exit():
            self._crash_banner.show()
        self._session_store.mark_running()
        self._tabs.add_browser_tab("lfr://newtab", container_id="default")

        self._session_timer = QTimer(self)
        self._session_timer.setInterval(15_000)
        self._session_timer.timeout.connect(self._persist_session_snapshot)
        self._session_timer.start()

        if auto_download_filters and not (self._data_dir / "filters" / "easylist.txt").exists():
            QTimer.singleShot(1500, self._download_filter_lists_async)

    def _install_scheme_and_scripts_for_profile(self, profile) -> None:
        if not getattr(profile, "_lfr_initialized", False):
            profile.installUrlSchemeHandler(b"lfr", self._scheme_handler)
            cosmetic_css = self._filter_manager.engine.build_cosmetic_css()
            install_privacy_scripts_on_profile(
                profile,
                cosmetic_css=cosmetic_css,
                lite_mode=self._interceptor.lite_mode,
            )
            profile._lfr_initialized = True

    def _build_crash_banner(self) -> QFrame:
        banner = QFrame(self)
        banner.setObjectName("CrashBanner")
        layout = QHBoxLayout(banner)
        layout.setContentsMargins(12, 6, 12, 6)
        lbl = QLabel("LFR did not shut down cleanly last time. Restore your previous tabs?")
        restore_btn = QPushButton("Restore Session")
        restore_btn.setProperty("class", "primary-btn")
        restore_btn.clicked.connect(self._restore_previous_session)
        dismiss_btn = QPushButton("Dismiss")
        dismiss_btn.setProperty("class", "secondary-btn")
        dismiss_btn.clicked.connect(banner.hide)
        layout.addWidget(lbl, 1)
        layout.addWidget(restore_btn)
        layout.addWidget(dismiss_btn)
        banner.hide()
        return banner

    def _wire_signals(self) -> None:
        self._top_strip.new_tab_requested.connect(self._open_container_tab)
        self._navbar.back_clicked.connect(self._go_back)
        self._navbar.forward_clicked.connect(self._go_forward)
        self._navbar.reload_clicked.connect(self._reload_active)
        self._navbar.home_clicked.connect(lambda: self._navigate_active("lfr://newtab"))
        self._navbar.navigate_requested.connect(self._navigate_active)
        self._navbar.bookmark_toggled.connect(self._toggle_bookmark)
        self._navbar.split_toggled.connect(self._toggle_split_screen)
        self._navbar.lite_mode_toggled.connect(self._toggle_lite_mode)
        self._navbar.shield_clicked.connect(self._show_shield_popup)
        self._navbar.archive_clicked.connect(self._archive_active_page)
        self._navbar.waterfall_toggled.connect(self._toggle_waterfall)
        self._navbar.library_clicked.connect(self._open_library)
        self._navbar.extensions_clicked.connect(self._open_extensions)
        self._navbar.hibernate_clicked.connect(self._hibernate_inactive_now)

        self._tabs.active_tab_changed.connect(self._sync_ui_from_pane)
        self._tabs.preview_requested.connect(self._preview_drawer.preview_url)
        self._tabs.wallpaper_pick_requested.connect(self._pick_custom_wallpaper)
        self._tabs.page_visited.connect(self._on_page_visited)
        self._tabs.session_dirty.connect(self._persist_session_snapshot)

        self._preview_drawer.open_in_tab_requested.connect(
            lambda url: self._tabs.add_browser_tab(url=url, container_id="default")
        )
        self._scheme_handler.preview_requested.connect(self._preview_drawer.preview_url)
        if hasattr(self._scheme_handler, "wallpaper_pick_requested"):
            self._scheme_handler.wallpaper_pick_requested.connect(self._pick_custom_wallpaper)

        self._interceptor.signal_bus.event_recorded.connect(self._on_waterfall_event)
        self._shield_popup.site_shield_toggled.connect(self._on_site_shield_toggled)
        self._shield_popup.lite_mode_toggled.connect(self._toggle_lite_mode)
        self._shield_popup.update_lists_requested.connect(self._download_filter_lists_async)
        self.filter_lists_updated.connect(self._on_filter_lists_updated)

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+T"), self, lambda: self._open_container_tab("default"))
        QShortcut(QKeySequence("Ctrl+W"), self, lambda: self._tabs.close_tab(self._tabs.currentIndex()))
        QShortcut(QKeySequence("Ctrl+Shift+T"), self, self._tabs.reopen_last_closed_tab)
        QShortcut(
            QKeySequence("Ctrl+L"),
            self,
            lambda: (self._navbar.omnibox.setFocus(), self._navbar.omnibox.selectAll()),
        )
        QShortcut(QKeySequence("Ctrl+R"), self, self._reload_active)
        QShortcut(QKeySequence("F5"), self, self._reload_active)
        QShortcut(QKeySequence("Ctrl+\\"), self, self._toggle_split_screen)
        QShortcut(QKeySequence("Alt+Left"), self, self._go_back)
        QShortcut(QKeySequence("Alt+Right"), self, self._go_forward)

    # -- Navigation & Pane Actions ------------------------------------------

    def _open_container_tab(self, container_id: str) -> None:
        profile = self._containers.get_profile(container_id)
        self._install_scheme_and_scripts_for_profile(profile)
        self._tabs.add_browser_tab("lfr://newtab", container_id=container_id)

    def _active_view(self):
        pane = self._tabs.current_pane()
        return pane.active_view() if pane is not None else None

    def _go_back(self) -> None:
        view = self._active_view()
        if view is not None:
            view.back()

    def _go_forward(self) -> None:
        view = self._active_view()
        if view is not None:
            view.forward()

    def _reload_active(self) -> None:
        view = self._active_view()
        if view is not None:
            view.reload()

    def _navigate_active(self, url: str) -> None:
        pane = self._tabs.current_pane()
        if pane is not None:
            pane.navigate(url)

    def _toggle_split_screen(self) -> None:
        pane = self._tabs.current_pane()
        if pane is None:
            return
        is_split = pane.toggle_split("lfr://newtab")
        self._navbar.split_btn.setChecked(is_split)

    def _sync_ui_from_pane(self, pane: SplitTabPane | None) -> None:
        if pane is None:
            return
        url = pane.current_url()
        title = pane.current_title()
        self._navbar.set_url(url)
        self._navbar.set_bookmarked(self._db.is_bookmarked(url))
        self._navbar.split_btn.setChecked(pane.is_split())
        self.setWindowTitle(f"LFR — {title}")

    # -- Wallpaper Picker ---------------------------------------------------

    def _pick_custom_wallpaper(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose New-Tab Background Wallpaper",
            "",
            "Images (*.png *.jpg *.jpeg *.webp)",
        )
        if file_path:
            self._db.set_state("wallpaper_path", file_path)
            self._reload_active()

    # -- Privacy, Waterfall & Filter Lists ----------------------------------

    def _on_waterfall_event(self, event) -> None:
        self._waterfall.record_event(event)
        self._navbar.set_shield_count(self._interceptor.session_blocked_count)

    def _show_shield_popup(self) -> None:
        pane = self._tabs.current_pane()
        url = pane.current_url() if pane else ""
        host = (urlparse(url).hostname or "").lower()
        self._shield_popup.refresh(
            host=host,
            host_shield_enabled=self._interceptor.is_host_shield_enabled(host),
            lite_mode=self._interceptor.lite_mode,
            stats=self._interceptor.get_snapshot_stats(),
            cookies_blocked=self._cookie_policy.blocked_cookie_attempts,
        )
        pos = self._navbar.shield_btn.mapToGlobal(
            QPoint(
                self._navbar.shield_btn.width() - self._shield_popup.width(),
                self._navbar.shield_btn.height() + 6,
            )
        )
        self._shield_popup.move(pos)
        self._shield_popup.show()

    def _on_site_shield_toggled(self, host: str, enabled: bool) -> None:
        self._interceptor.set_host_shield(host, enabled)
        self._reload_active()

    def _toggle_lite_mode(self, enabled: bool) -> None:
        self._interceptor.lite_mode = enabled
        self._navbar.lite_btn.blockSignals(True)
        self._navbar.lite_btn.setChecked(enabled)
        self._navbar.lite_btn.blockSignals(False)
        cosmetic_css = self._filter_manager.engine.build_cosmetic_css()
        for profile in self._containers.all_profiles():
            install_privacy_scripts_on_profile(profile, cosmetic_css=cosmetic_css, lite_mode=enabled)
        self._status_lbl.setText(
            "Lite Mode ON (fonts & autoplay blocked)" if enabled else "Lite Mode OFF"
        )

    def _toggle_waterfall(self) -> None:
        visible = self._waterfall.isHidden()
        self._waterfall.setVisible(visible)
        self._navbar.waterfall_btn.setChecked(visible)

    def _download_filter_lists_async(self) -> None:
        self._status_lbl.setText("Updating EasyList / EasyPrivacy / Cookie-Banner lists...")

        def _worker() -> None:
            res = self._filter_manager.download_lists()
            self.filter_lists_updated.emit(res)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_filter_lists_updated(self, results: dict[str, bool]) -> None:
        ok_count = sum(1 for v in results.values() if v)
        total_rules = self._filter_manager.engine.rule_count
        cosmetic_css = self._filter_manager.engine.build_cosmetic_css()
        for profile in self._containers.all_profiles():
            install_privacy_scripts_on_profile(
                profile,
                cosmetic_css=cosmetic_css,
                lite_mode=self._interceptor.lite_mode,
            )
        self._status_lbl.setText(
            f"Filter lists updated ({ok_count}/{len(results)}) — {total_rules:,} rules active"
        )

    # -- Storage, Bookmarks, Archiver, Extensions & Session -----------------

    def _on_page_visited(self, url: str, title: str) -> None:
        self._db.record_visit(url, title)
        self._refresh_autocomplete()

    def _refresh_autocomplete(self) -> None:
        urls = [b.url for b in self._db.list_bookmarks()] + [
            h.url for h in self._db.search_history(limit=60)
        ]
        deduped = list(dict.fromkeys(urls))
        self._navbar.update_autocomplete_suggestions(deduped)

    def _toggle_bookmark(self) -> None:
        pane = self._tabs.current_pane()
        if pane is None:
            return
        url = pane.current_url()
        if not url or url.startswith("lfr://"):
            return
        if self._db.is_bookmarked(url):
            self._db.remove_bookmark(url)
            self._navbar.set_bookmarked(False)
        else:
            self._db.add_bookmark(url, pane.current_title())
            self._navbar.set_bookmarked(True)
        self._refresh_autocomplete()

    def _archive_active_page(self) -> None:
        view = self._active_view()
        if view is None:
            return
        url = view.url().toString()
        title = view.title()

        def _save_html(html_content: str) -> None:
            out_path = archive_page_to_markdown(
                html=html_content,
                url=url,
                output_dir=self._data_dir / "archives",
                title_hint=title,
            )
            self._status_lbl.setText(f"Archived Markdown: {out_path}")
            QMessageBox.information(
                self,
                "Page Archived to Markdown",
                f"Saved offline Markdown copy:\n{out_path}",
            )

        view.page().toHtml(_save_html)

    def _open_library(self) -> None:
        dlg = LibraryDialog(self._db, self)
        dlg.open_url_requested.connect(self._navigate_active)
        dlg.exec()

    def _open_extensions(self) -> None:
        dlg = ExtensionsDialog(self._ext_controller, self)
        dlg.exec()

    def _hibernate_inactive_now(self) -> None:
        count = self._tabs.hibernate_idle_tabs(force_all_inactive=True)
        self._status_lbl.setText(f"Hibernated {count} inactive tab(s)")

    def _restore_previous_session(self) -> None:
        snapshots = self._session_store.load_tabs()
        active_idx = self._session_store.load_active_index()
        self._crash_banner.hide()
        if not snapshots:
            return
        while self._tabs.count() > 0:
            w = self._tabs.widget(0)
            self._tabs.removeTab(0)
            if w is not None:
                w.deleteLater()
        for snap in snapshots:
            profile = self._containers.get_profile(snap.container_id)
            self._install_scheme_and_scripts_for_profile(profile)
            self._tabs.add_browser_tab(
                url=snap.primary_url,
                container_id=snap.container_id,
                secondary_url=snap.secondary_url,
                switch_to=False,
            )
        if 0 <= active_idx < self._tabs.count():
            self._tabs.setCurrentIndex(active_idx)

    def _persist_session_snapshot(self) -> None:
        snaps, active_idx = self._tabs.export_snapshots()
        self._session_store.save_tabs(snaps, active_idx)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        self._session_timer.stop()
        self._persist_session_snapshot()
        self._session_store.mark_clean_exit()
        stats = self._interceptor.get_snapshot_stats()
        self._db.add_shield_metrics(
            blocked=int(stats["blocked_count"]),
            bytes_saved=int(stats["bytes_saved"]),
            params_stripped=int(stats["params_stripped"]),
            https_upgrades=int(stats["https_upgrades"]),
        )
        self._db.close()
        super().closeEvent(event)
