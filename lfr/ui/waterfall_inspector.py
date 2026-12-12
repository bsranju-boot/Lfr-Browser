"""Real-time Blocked-Tracker Waterfall Inspector widget."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QDockWidget,
    QHBoxLayout,
    QHeaderView,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from lfr.privacy.interceptor import WaterfallEvent

_ACTION_COLORS = {
    "blocked": QColor("#f85149"),
    "lite_blocked": QColor("#d29922"),
    "upgraded": QColor("#3fb950"),
    "stripped": QColor("#58a6ff"),
    "allowed": QColor("#8b949e"),
}


class WaterfallInspectorDock(QDockWidget):
    """Dockable live request waterfall showing blocked, upgraded, and stripped requests."""

    MAX_ROWS = 400

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Blocked-Tracker Waterfall Inspector", parent)
        self.setAllowedAreas(
            Qt.DockWidgetArea.BottomDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea
        )

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        controls = QHBoxLayout()
        self._only_actions_cb = QCheckBox("Show only blocked / upgraded / stripped")
        self._only_actions_cb.setChecked(True)
        clear_btn = QPushButton("Clear")
        clear_btn.setProperty("class", "secondary-btn")
        clear_btn.clicked.connect(self.clear)
        controls.addWidget(self._only_actions_cb)
        controls.addStretch(1)
        controls.addWidget(clear_btn)
        layout.addLayout(controls)

        self._table = QTableWidget(0, 6)
        self._table.setHorizontalHeaderLabels(
            ["Time", "Action", "Type", "Domain", "Rule / Reason", "Saved"]
        )
        self._table.setAlternatingRowColors(True)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self._table)

        self.setWidget(container)

    def clear(self) -> None:
        self._table.setRowCount(0)

    def record_event(self, event: WaterfallEvent) -> None:
        if self._only_actions_cb.isChecked() and event.action == "allowed":
            return

        if self._table.rowCount() >= self.MAX_ROWS:
            self._table.removeRow(0)

        row = self._table.rowCount()
        self._table.insertRow(row)

        ts_str = datetime.fromtimestamp(event.timestamp).strftime("%H:%M:%S")
        saved_str = f"{event.bytes_saved / 1024:.0f} KB" if event.bytes_saved else "-"

        values = [
            ts_str,
            event.action.upper(),
            event.resource_type,
            event.domain or event.url,
            f"{event.rule} ({event.first_party_domain})",
            saved_str,
        ]
        color = _ACTION_COLORS.get(event.action, QColor("#e6edf3"))
        for col, text in enumerate(values):
            item = QTableWidgetItem(text)
            if col == 1:
                item.setForeground(color)
            item.setToolTip(event.url)
            self._table.setItem(row, col, item)
        self._table.scrollToBottom()
