"""Dark theme QSS stylesheet for LFR."""

DARK_QSS = """
QMainWindow, QWidget#RootContainer {
    background-color: #0b0f14;
    color: #e6edf3;
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}

QWidget#CustomTitleBar {
    background-color: #0d131b;
    border-bottom: 1px solid #1e2937;
}

QLabel#BrandLabel {
    color: #58a6ff;
    font-weight: 800;
    font-size: 13px;
    letter-spacing: 2px;
    padding: 0 8px;
}

QPushButton.win-btn {
    background: transparent;
    border: none;
    color: #8b949e;
    font-size: 13px;
    min-width: 38px;
    min-height: 30px;
}
QPushButton.win-btn:hover {
    background-color: #1c2634;
    color: #e6edf3;
}
QPushButton#CloseBtn:hover {
    background-color: #da3633;
    color: #ffffff;
}

QWidget#NavBar {
    background-color: #111822;
    border-bottom: 1px solid #1e2937;
}

QToolButton, QPushButton.nav-btn {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    color: #c9d1d9;
    padding: 5px 8px;
}
QToolButton:hover, QPushButton.nav-btn:hover {
    background-color: #1c2634;
    border-color: #2b394d;
    color: #ffffff;
}
QToolButton:checked, QPushButton.nav-btn:checked {
    background-color: rgba(88, 166, 255, 0.18);
    border-color: #58a6ff;
    color: #58a6ff;
}

QLineEdit#Omnibox {
    background-color: #0b0f14;
    border: 1px solid #253142;
    border-radius: 8px;
    padding: 6px 12px;
    color: #e6edf3;
    selection-background-color: #1f6feb;
}
QLineEdit#Omnibox:focus {
    border-color: #58a6ff;
}

QTabWidget#BrowserTabs::pane {
    border: none;
    background-color: #0b0f14;
}
QTabBar::tab {
    background-color: #0f151e;
    color: #8b949e;
    border: 1px solid #1b2431;
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    padding: 6px 14px;
    margin-right: 2px;
    min-width: 110px;
    max-width: 220px;
}
QTabBar::tab:selected {
    background-color: #17202d;
    color: #e6edf3;
    border-color: #2d3b4f;
}
QTabBar::tab:hover:!selected {
    background-color: #131b26;
    color: #c9d1d9;
}

QDockWidget {
    color: #e6edf3;
    titlebar-close-icon: none;
}
QDockWidget::title {
    background-color: #111822;
    padding: 6px 10px;
    border-bottom: 1px solid #1e2937;
    font-weight: 600;
}

QTableWidget, QListWidget, QTreeWidget {
    background-color: #0d131b;
    color: #e6edf3;
    border: 1px solid #1e2937;
    gridline-color: #18212d;
    alternate-background-color: #101720;
}
QHeaderView::section {
    background-color: #141c27;
    color: #8b949e;
    border: none;
    border-bottom: 1px solid #253142;
    padding: 5px 8px;
    font-weight: 600;
}

QDialog, QMenu {
    background-color: #121821;
    color: #e6edf3;
    border: 1px solid #2a374a;
}
QMenu::item {
    padding: 6px 18px;
}
QMenu::item:selected {
    background-color: #1f6feb;
}

QPushButton.primary-btn {
    background-color: #238636;
    border: 1px solid #2ea043;
    border-radius: 6px;
    color: #ffffff;
    padding: 6px 12px;
    font-weight: 600;
}
QPushButton.primary-btn:hover {
    background-color: #2ea043;
}

QPushButton.secondary-btn {
    background-color: #18212d;
    border: 1px solid #2b394d;
    border-radius: 6px;
    color: #e6edf3;
    padding: 6px 12px;
}
QPushButton.secondary-btn:hover {
    border-color: #58a6ff;
}

QFrame#CrashBanner {
    background-color: rgba(210, 153, 34, 0.16);
    border-bottom: 1px solid #d29922;
}
"""
