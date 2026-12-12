"""Live Shield popup showing blocked count, MB saved, site toggle, and Lite Mode."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class ShieldPopup(QFrame):
    """Floating popover displaying real-time privacy & bandwidth savings."""

    site_shield_toggled = Signal(str, bool)  # host, enabled
    lite_mode_toggled = Signal(bool)
    update_lists_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setFixedWidth(330)
        self.setStyleSheet(
            """
            ShieldPopup {
                background-color: #121821;
                border: 1px solid #2b394d;
                border-radius: 10px;
            }
            QLabel { color: #e6edf3; }
            QLabel.muted { color: #8b949e; font-size: 12px; }
            QLabel.big-num { font-size: 22px; font-weight: 700; color: #3fb950; }
            """
        )
        self._current_host = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        header = QLabel("LFR Privacy Shield")
        header.setStyleSheet("font-size: 15px; font-weight: 700; color: #58a6ff;")
        root.addWidget(header)

        self._host_label = QLabel("Site: (new tab)")
        self._host_label.setProperty("class", "muted")
        root.addWidget(self._host_label)

        metrics_row = QHBoxLayout()
        self._blocked_lbl = QLabel("0")
        self._blocked_lbl.setProperty("class", "big-num")
        self._mb_lbl = QLabel("0.00 MB")
        self._mb_lbl.setProperty("class", "big-num")
        self._mb_lbl.setStyleSheet("font-size: 22px; font-weight: 700; color: #58a6ff;")

        left_box = QVBoxLayout()
        left_box.addWidget(self._blocked_lbl)
        left_cap = QLabel("Trackers & Ads Blocked")
        left_cap.setProperty("class", "muted")
        left_box.addWidget(left_cap)

        right_box = QVBoxLayout()
        right_box.addWidget(self._mb_lbl)
        right_cap = QLabel("Estimated Data Saved")
        right_cap.setProperty("class", "muted")
        right_box.addWidget(right_cap)

        metrics_row.addLayout(left_box)
        metrics_row.addLayout(right_box)
        root.addLayout(metrics_row)

        self._extra_lbl = QLabel("Params stripped: 0  |  HTTPS upgrades: 0  |  3P cookies: 0")
        self._extra_lbl.setProperty("class", "muted")
        self._extra_lbl.setWordWrap(True)
        root.addWidget(self._extra_lbl)

        self._site_shield_cb = QCheckBox("Enable Shield on this site")
        self._site_shield_cb.setChecked(True)
        self._site_shield_cb.toggled.connect(
            lambda checked: self.site_shield_toggled.emit(self._current_host, checked)
            if self._current_host
            else None
        )
        root.addWidget(self._site_shield_cb)

        self._lite_cb = QCheckBox("Lite Mode (Block web fonts & autoplay)")
        self._lite_cb.toggled.connect(self.lite_mode_toggled.emit)
        root.addWidget(self._lite_cb)

        top_lbl = QLabel("Top Blocked Domains (Session):")
        top_lbl.setProperty("class", "muted")
        root.addWidget(top_lbl)

        self._domains_list = QListWidget()
        self._domains_list.setMaximumHeight(120)
        root.addWidget(self._domains_list)

        self._update_btn = QPushButton("Update EasyList / EasyPrivacy / Cookie Lists")
        self._update_btn.setProperty("class", "secondary-btn")
        self._update_btn.clicked.connect(self.update_lists_requested.emit)
        root.addWidget(self._update_btn)

    def refresh(
        self,
        host: str,
        host_shield_enabled: bool,
        lite_mode: bool,
        stats: dict[str, object],
        cookies_blocked: int,
    ) -> None:
        self._current_host = host
        self._host_label.setText(f"Site: {host or '(internal page)'}")

        self._site_shield_cb.blockSignals(True)
        self._site_shield_cb.setEnabled(bool(host))
        self._site_shield_cb.setChecked(host_shield_enabled)
        self._site_shield_cb.blockSignals(False)

        self._lite_cb.blockSignals(True)
        self._lite_cb.setChecked(lite_mode)
        self._lite_cb.blockSignals(False)

        blocked = int(stats.get("blocked_count", 0))
        mb_saved = float(stats.get("mb_saved", 0.0))
        params = int(stats.get("params_stripped", 0))
        upgrades = int(stats.get("https_upgrades", 0))

        self._blocked_lbl.setText(f"{blocked:,}")
        self._mb_lbl.setText(f"{mb_saved:.2f} MB")
        self._extra_lbl.setText(
            f"Params stripped: {params:,}  |  HTTPS upgrades: {upgrades:,}  |  3P cookies: {cookies_blocked:,}"
        )

        self._domains_list.clear()
        for dom, cnt in stats.get("top_domains", []):  # type: ignore[assignment]
            self._domains_list.addItem(f"{dom}  ({cnt})")
        if self._domains_list.count() == 0:
            self._domains_list.addItem("No trackers blocked yet in this session.")
