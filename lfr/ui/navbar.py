"""Matte obsidian navigation bar with uniform 20px Lucide-style SVG icons."""

from __future__ import annotations

from urllib.parse import quote_plus

from PySide6.QtCore import QSize, Qt, QStringListModel, Signal
from PySide6.QtWidgets import (
    QCompleter,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QToolButton,
    QWidget,
)

from lfr.search.searxng_client import resolve_bang
from lfr.ui.icons import svg_icon, svg_pixmap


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

    if " " not in text and (
        lower.startswith("localhost") or ("." in text and not text.endswith("."))
    ):
        if lower.startswith(("localhost", "127.0.0.1")):
            return f"http://{text}"
        return f"https://{text}"

    return f"lfr://search?q={quote_plus(text)}"


class NavBar(QWidget):
    """Matte obsidian navigation toolbar with aligned 20px Lucide-style SVG controls."""

    back_clicked = Signal()
    forward_clicked = Signal()
    reload_clicked = Signal()
    home_clicked = Signal()
    navigate_requested = Signal(str)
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
        self.setFixedHeight(46)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(4)

        self.back_btn = self._make_icon_btn("back", "Back (Alt+Left)", self.back_clicked.emit)
        self.fwd_btn = self._make_icon_btn("forward", "Forward (Alt+Right)", self.forward_clicked.emit)
        self.reload_btn = self._make_icon_btn("reload", "Reload (Ctrl+R)", self.reload_clicked.emit)
        self.bookmark_btn = self._make_icon_btn(
            "bookmark", "Bookmark Current Page", self.bookmark_toggled.emit
        )

        layout.addWidget(self.back_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.fwd_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.reload_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.bookmark_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addSpacing(4)

        # Wide pill-shaped omnibox with embedded Search icon (single Shield button stays on right)
        omni_shell = QFrame(self)
        omni_shell.setObjectName("OmniboxShell")
        omni_shell.setFixedHeight(34)
        omni_layout = QHBoxLayout(omni_shell)
        omni_layout.setContentsMargins(14, 0, 12, 0)
        omni_layout.setSpacing(8)

        search_lbl = QLabel()
        search_lbl.setPixmap(svg_pixmap("search", "#7d8590", 16))
        search_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        omni_layout.addWidget(search_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        self.omnibox = QLineEdit()
        self.omnibox.setObjectName("Omnibox")
        self.omnibox.setPlaceholderText("Search privately with SearXNG (!gh, !so, !yt) or enter URL...")
        self.omnibox.returnPressed.connect(self._on_return_pressed)

        self._completer_model = QStringListModel(self)
        self._completer = QCompleter(self._completer_model, self)
        self._completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.omnibox.setCompleter(self._completer)
        omni_layout.addWidget(self.omnibox, 1, Qt.AlignmentFlag.AlignVCenter)

        layout.addWidget(omni_shell, 1, Qt.AlignmentFlag.AlignVCenter)
        layout.addSpacing(4)

        # Aligned 20px SVG toolbar actions on the right
        self.split_btn = self._make_toggle_icon_btn(
            "split", "Split View (Ctrl+\\)", self.split_toggled.emit
        )
        self.lite_btn = self._make_toggle_icon_btn(
            "lite", "Lite Mode (Block Fonts & Autoplay)", None
        )
        self.lite_btn.toggled.connect(self.lite_mode_toggled.emit)

        self.archive_btn = self._make_icon_btn(
            "markdown", "Save Page to Markdown", self.archive_clicked.emit
        )
        self.waterfall_btn = self._make_toggle_icon_btn(
            "waterfall", "Blocked-Tracker Waterfall Inspector", self.waterfall_toggled.emit
        )

        self.shield_btn = QPushButton("0")
        self.shield_btn.setObjectName("ShieldCounterBadge")
        self.shield_btn.setIcon(svg_icon("shield", "#9bb8ff", 18))
        self.shield_btn.setIconSize(QSize(18, 18))
        self.shield_btn.setToolTip("LFR Privacy Shield & Blocked Counter")
        self.shield_btn.clicked.connect(self.shield_clicked.emit)

        self.library_btn = self._make_icon_btn(
            "library", "History & Bookmarks Library", self.library_clicked.emit
        )
        self.ext_btn = self._make_icon_btn(
            "extensions", "Unpacked Extensions", self.extensions_clicked.emit
        )
        self.sleep_btn = self._make_icon_btn(
            "hibernate", "Hibernate Inactive Tabs", self.hibernate_clicked.emit
        )

        for widget in (
            self.split_btn,
            self.lite_btn,
            self.archive_btn,
            self.waterfall_btn,
            self.shield_btn,
            self.library_btn,
            self.ext_btn,
            self.sleep_btn,
        ):
            layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)

    @staticmethod
    def _make_icon_btn(icon_name: str, tooltip: str, slot) -> QPushButton:
        btn = QPushButton()
        btn.setProperty("class", "nav-btn")
        btn.setIcon(svg_icon(icon_name, "#c9d1d9", 20))
        btn.setIconSize(QSize(20, 20))
        btn.setToolTip(tooltip)
        if slot is not None:
            btn.clicked.connect(slot)
        return btn

    @staticmethod
    def _make_toggle_icon_btn(icon_name: str, tooltip: str, slot) -> QToolButton:
        btn = QToolButton()
        btn.setProperty("class", "nav-btn")
        btn.setIcon(svg_icon(icon_name, "#c9d1d9", 20))
        btn.setIconSize(QSize(20, 20))
        btn.setCheckable(True)
        btn.setToolTip(tooltip)
        if slot is not None:
            btn.clicked.connect(slot)
        return btn

    def _on_return_pressed(self) -> None:
        target = normalize_omnibox_input(self.omnibox.text())
        self.navigate_requested.emit(target)

    def set_url(self, url: str) -> None:
        if not self.omnibox.hasFocus():
            display = "" if url == "lfr://newtab" else url
            self.omnibox.setText(display)
            self.omnibox.setCursorPosition(0)

    def set_bookmarked(self, bookmarked: bool) -> None:
        if bookmarked:
            self.bookmark_btn.setIcon(svg_icon("bookmark_filled", "#587dff", 20))
        else:
            self.bookmark_btn.setIcon(svg_icon("bookmark", "#c9d1d9", 20))

    def set_shield_count(self, count: int) -> None:
        self.shield_btn.setText(str(count))

    def update_autocomplete_suggestions(self, urls: list[str]) -> None:
        self._completer_model.setStringList(urls)
