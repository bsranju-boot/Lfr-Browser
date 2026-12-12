"""Navigation toolbar, omnibox with SearXNG & bang resolution, and feature toggles."""

from __future__ import annotations

from urllib.parse import quote_plus, urlparse

from PySide6.QtCore import Qt, QStringListModel, Signal
from PySide6.QtWidgets import (
    QCompleter,
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QPushButton,
    QToolButton,
    QWidget,
)

from lfr.privacy.containers import CONTAINERS
from lfr.search.searxng_client import resolve_bang


def normalize_omnibox_input(raw_text: str) -> str:
    """Resolve raw omnibox text into a navigable URL, bang target, or lfr://search URL."""
    text = raw_text.strip()
    if not text:
        return "lfr://newtab"

    bang = resolve_bang(text)
    if bang is not None:
        return bang.target_url

    lower = text.lower()
    if lower.startswith(("http://", "https://", "lfr://", "file://", "about:")):
        return text

    # Treat localhost[:port] or domain-like inputs (no spaces, contains dot) as URLs.
    if " " not in text and (
        lower.startswith("localhost") or ("." in text and not text.endswith("."))
    ):
        if lower.startswith(("localhost", "127.0.0.1")):
            return f"http://{text}"
        return f"https://{text}"

    return f"lfr://search?q={quote_plus(text)}"


class NavBar(QWidget):
    """Browser navigation bar with omnibox, shield badge, split-screen, and tools."""

    back_clicked = Signal()
    forward_clicked = Signal()
    reload_clicked = Signal()
    home_clicked = Signal()
    navigate_requested = Signal(str)
    new_tab_requested = Signal(str)  # container_id
    bookmark_toggled = Signal()
    split_toggled = Signal()
    shield_clicked = Signal()
    lite_mode_toggled = Signal(bool)
    archive_clicked = Signal()
    waterfall_toggled = Signal()
    library_clicked = Signal()
    extensions_clicked = Signal()
    hibernate_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("NavBar")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(5)

        self.back_btn = self._make_btn("←", "Back (Alt+Left)", self.back_clicked.emit)
        self.fwd_btn = self._make_btn("→", "Forward (Alt+Right)", self.forward_clicked.emit)
        self.reload_btn = self._make_btn("↻", "Reload (Ctrl+R)", self.reload_clicked.emit)
        self.home_btn = self._make_btn("⌂", "New Tab / Home", self.home_clicked.emit)

        layout.addWidget(self.back_btn)
        layout.addWidget(self.fwd_btn)
        layout.addWidget(self.reload_btn)
        layout.addWidget(self.home_btn)

        self.omnibox = QLineEdit()
        self.omnibox.setObjectName("Omnibox")
        self.omnibox.setPlaceholderText(
            "Enter URL or search via SearXNG (!gh, !so, !yt)..."
        )
        self.omnibox.returnPressed.connect(self._on_return_pressed)

        self._completer_model = QStringListModel(self)
        self._completer = QCompleter(self._completer_model, self)
        self._completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.omnibox.setCompleter(self._completer)
        layout.addWidget(self.omnibox, 1)

        self.bookmark_btn = self._make_btn("☆", "Bookmark current page", self.bookmark_toggled.emit)
        layout.addWidget(self.bookmark_btn)

        self.split_btn = QToolButton()
        self.split_btn.setText("Split")
        self.split_btn.setCheckable(True)
        self.split_btn.setToolTip("Toggle Split-Screen Dual Panes (Ctrl+\\)")
        self.split_btn.clicked.connect(self.split_toggled.emit)
        layout.addWidget(self.split_btn)

        self.lite_btn = QToolButton()
        self.lite_btn.setText("Lite")
        self.lite_btn.setCheckable(True)
        self.lite_btn.setToolTip("Lite Mode: block web fonts & autoplay media")
        self.lite_btn.toggled.connect(self.lite_mode_toggled.emit)
        layout.addWidget(self.lite_btn)

        self.shield_btn = QPushButton("🛡 0")
        self.shield_btn.setProperty("class", "nav-btn")
        self.shield_btn.setToolTip("Open LFR Live Shield Popup")
        self.shield_btn.clicked.connect(self.shield_clicked.emit)
        layout.addWidget(self.shield_btn)

        self.archive_btn = self._make_btn(
            "MD↓", "One-Click Page-to-Markdown Offline Archiver", self.archive_clicked.emit
        )
        layout.addWidget(self.archive_btn)

        self.waterfall_btn = QToolButton()
        self.waterfall_btn.setText("Waterfall")
        self.waterfall_btn.setCheckable(True)
        self.waterfall_btn.setToolTip("Real-Time Blocked-Tracker Waterfall Inspector")
        self.waterfall_btn.clicked.connect(self.waterfall_toggled.emit)
        layout.addWidget(self.waterfall_btn)

        self.container_btn = QToolButton()
        self.container_btn.setText("+Tab ▾")
        self.container_btn.setToolTip("Open New Tab or Isolated Container Tab")
        self.container_btn.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.container_btn.clicked.connect(lambda: self.new_tab_requested.emit("default"))
        container_menu = QMenu(self.container_btn)
        for spec in CONTAINERS:
            action = container_menu.addAction(f"New {spec.label} Tab")
            action.triggered.connect(lambda _=False, cid=spec.id: self.new_tab_requested.emit(cid))
        self.container_btn.setMenu(container_menu)
        layout.addWidget(self.container_btn)

        self.library_btn = self._make_btn("Library", "History & Bookmarks", self.library_clicked.emit)
        self.ext_btn = self._make_btn("Ext", "Unpacked Extensions", self.extensions_clicked.emit)
        self.sleep_btn = self._make_btn("💤", "Hibernate Inactive Tabs", self.hibernate_clicked.emit)
        layout.addWidget(self.library_btn)
        layout.addWidget(self.ext_btn)
        layout.addWidget(self.sleep_btn)

    @staticmethod
    def _make_btn(label: str, tooltip: str, slot) -> QPushButton:
        btn = QPushButton(label)
        btn.setProperty("class", "nav-btn")
        btn.setToolTip(tooltip)
        btn.clicked.connect(slot)
        return btn

    def _on_return_pressed(self) -> None:
        target = normalize_omnibox_input(self.omnibox.text())
        self.navigate_requested.emit(target)

    def set_url(self, url: str) -> None:
        if not self.omnibox.hasFocus():
            self.omnibox.setText(url)
            self.omnibox.setCursorPosition(0)

    def set_bookmarked(self, bookmarked: bool) -> None:
        self.bookmark_btn.setText("★" if bookmarked else "☆")

    def set_shield_count(self, count: int) -> None:
        self.shield_btn.setText(f"🛡 {count}")

    def update_autocomplete_suggestions(self, urls: list[str]) -> None:
        self._completer_model.setStringList(urls)
