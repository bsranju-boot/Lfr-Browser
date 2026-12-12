"""Side-panel Zero-Click Result Preview Drawer."""

from __future__ import annotations

from PySide6.QtCore import QUrl, Signal
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


class PreviewDrawer(QFrame):
    """Collapsible right-side drawer that previews SearXNG results without leaving SERP."""

    open_in_tab_requested = Signal(str)

    def __init__(self, profile: QWebEngineProfile, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumWidth(360)
        self.setMaximumWidth(580)
        self.setStyleSheet(
            "PreviewDrawer { background-color: #0d131b; border-left: 1px solid #253142; }"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QWidget()
        header.setStyleSheet("background-color: #121821; border-bottom: 1px solid #253142;")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(10, 6, 10, 6)

        self._title_lbl = QLabel("Zero-Click Preview")
        self._title_lbl.setStyleSheet("font-weight: 600; color: #e6edf3;")
        self._title_lbl.setWordWrap(False)
        h_layout.addWidget(self._title_lbl, 1)

        open_btn = QPushButton("Open Tab")
        open_btn.setProperty("class", "secondary-btn")
        open_btn.clicked.connect(self._emit_open_in_tab)
        h_layout.addWidget(open_btn)

        close_btn = QPushButton("✕")
        close_btn.setProperty("class", "secondary-btn")
        close_btn.setFixedWidth(30)
        close_btn.clicked.connect(self.hide)
        h_layout.addWidget(close_btn)

        layout.addWidget(header)

        self._view = QWebEngineView(self)
        self._page = QWebEnginePage(profile, self._view)
        self._view.setPage(self._page)
        layout.addWidget(self._view, 1)

        self._current_url = ""
        self.hide()

    def preview_url(self, url: str, title: str = "") -> None:
        self._current_url = url
        self._title_lbl.setText(title or url)
        self._view.load(QUrl(url))
        self.show()

    def _emit_open_in_tab(self) -> None:
        if self._current_url:
            self.open_in_tab_requested.emit(self._current_url)
