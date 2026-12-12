"""Dialogs for History/Bookmarks library and Unpacked Extensions management."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from lfr.extensions.manager import ExtensionController
from lfr.storage.db import BrowserDatabase


class LibraryDialog(QDialog):
    """History and Bookmarks viewer with search, open-in-tab, and cleanup."""

    open_url_requested = Signal(str)

    def __init__(self, db: BrowserDatabase, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._db = db
        self.setWindowTitle("LFR Library — History & Bookmarks")
        self.resize(680, 460)

        layout = QVBoxLayout(self)
        self._tabs = QTabWidget(self)
        layout.addWidget(self._tabs)

        # Bookmarks Tab
        bm_widget = QWidget()
        bm_layout = QVBoxLayout(bm_widget)
        self._bm_search = QLineEdit()
        self._bm_search.setPlaceholderText("Filter bookmarks...")
        self._bm_search.textChanged.connect(self._reload_bookmarks)
        bm_layout.addWidget(self._bm_search)

        self._bm_list = QListWidget()
        self._bm_list.itemDoubleClicked.connect(self._open_item_url)
        bm_layout.addWidget(self._bm_list)

        bm_actions = QHBoxLayout()
        del_bm_btn = QPushButton("Remove Selected Bookmark")
        del_bm_btn.setProperty("class", "secondary-btn")
        del_bm_btn.clicked.connect(self._delete_selected_bookmark)
        bm_actions.addStretch(1)
        bm_actions.addWidget(del_bm_btn)
        bm_layout.addLayout(bm_actions)
        self._tabs.addTab(bm_widget, "Bookmarks")

        # History Tab
        hist_widget = QWidget()
        hist_layout = QVBoxLayout(hist_widget)
        self._hist_search = QLineEdit()
        self._hist_search.setPlaceholderText("Filter history...")
        self._hist_search.textChanged.connect(self._reload_history)
        hist_layout.addWidget(self._hist_search)

        self._hist_list = QListWidget()
        self._hist_list.itemDoubleClicked.connect(self._open_item_url)
        hist_layout.addWidget(self._hist_list)

        hist_actions = QHBoxLayout()
        clear_hist_btn = QPushButton("Clear All History")
        clear_hist_btn.setProperty("class", "secondary-btn")
        clear_hist_btn.clicked.connect(self._clear_history)
        hist_actions.addStretch(1)
        hist_actions.addWidget(clear_hist_btn)
        hist_layout.addLayout(hist_actions)
        self._tabs.addTab(hist_widget, "History")

        self._reload_bookmarks()
        self._reload_history()

    def _reload_bookmarks(self) -> None:
        self._bm_list.clear()
        for entry in self._db.list_bookmarks(self._bm_search.text()):
            item = QListWidgetItem(f"{entry.title}  —  {entry.url}")
            item.setData(256, entry.url)
            self._bm_list.addItem(item)

    def _reload_history(self) -> None:
        self._hist_list.clear()
        for entry in self._db.search_history(self._hist_search.text(), limit=150):
            item = QListWidgetItem(
                f"{entry.title}  —  {entry.url}  ({entry.visit_count}x)"
            )
            item.setData(256, entry.url)
            self._hist_list.addItem(item)

    def _open_item_url(self, item: QListWidgetItem) -> None:
        url = item.data(256)
        if url:
            self.open_url_requested.emit(str(url))
            self.accept()

    def _delete_selected_bookmark(self) -> None:
        item = self._bm_list.currentItem()
        if item is not None:
            url = item.data(256)
            if url:
                self._db.remove_bookmark(str(url))
                self._reload_bookmarks()

    def _clear_history(self) -> None:
        self._db.clear_history()
        self._reload_history()


class ExtensionsDialog(QDialog):
    """Manage unpacked Chromium extensions via QWebEngineExtensionManager."""

    def __init__(self, controller: ExtensionController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._controller = controller
        self.setWindowTitle("LFR Extensions — QWebEngineExtensionManager")
        self.resize(560, 360)

        layout = QVBoxLayout(self)
        status = (
            "QWebEngineExtensionManager is active. Load an unpacked extension folder containing manifest.json."
            if controller.is_supported
            else "QWebEngineExtensionManager is unavailable in this QtWebEngine runtime."
        )
        info_lbl = QLabel(status)
        info_lbl.setWordWrap(True)
        layout.addWidget(info_lbl)

        self._list = QListWidget()
        layout.addWidget(self._list, 1)

        btn_row = QHBoxLayout()
        load_btn = QPushButton("Load Unpacked Extension...")
        load_btn.setProperty("class", "primary-btn")
        load_btn.setEnabled(controller.is_supported)
        load_btn.clicked.connect(self._pick_and_load)

        toggle_btn = QPushButton("Enable / Disable")
        toggle_btn.setProperty("class", "secondary-btn")
        toggle_btn.setEnabled(controller.is_supported)
        toggle_btn.clicked.connect(self._toggle_selected)

        unload_btn = QPushButton("Unload")
        unload_btn.setProperty("class", "secondary-btn")
        unload_btn.setEnabled(controller.is_supported)
        unload_btn.clicked.connect(self._unload_selected)

        btn_row.addWidget(load_btn)
        btn_row.addWidget(toggle_btn)
        btn_row.addWidget(unload_btn)
        layout.addLayout(btn_row)

        self._controller.extensions_changed.connect(self._refresh)
        self._refresh()

    def _refresh(self) -> None:
        self._list.clear()
        for ext in self._controller.list_extensions():
            state = "Enabled" if ext.enabled else "Disabled"
            err = f" [Error: {ext.error}]" if ext.error else ""
            item = QListWidgetItem(f"{ext.name} ({state}) — {ext.path}{err}")
            item.setData(256, ext.id)
            item.setData(257, ext.enabled)
            self._list.addItem(item)

    def _pick_and_load(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Unpacked Extension Folder")
        if folder:
            self._controller.load_unpacked(Path(folder))
            self._refresh()

    def _toggle_selected(self) -> None:
        item = self._list.currentItem()
        if item is not None:
            ext_id = str(item.data(256))
            currently_enabled = bool(item.data(257))
            self._controller.set_enabled(ext_id, not currently_enabled)
            self._refresh()

    def _unload_selected(self) -> None:
        item = self._list.currentItem()
        if item is not None:
            ext_id = str(item.data(256))
            self._controller.unload_extension(ext_id)
            self._refresh()
