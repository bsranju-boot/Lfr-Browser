"""Matte obsidian & frosted-glass QSS stylesheet for LFR."""

DARK_QSS = """
QMainWindow, QWidget#RootContainer {
    background-color: #0b0c0e;
    color: #e6edf3;
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}

QWidget#TabCornerLeft, QWidget#TabCornerRight {
    background-color: #0b0c0e;
}

QLabel#BrandBadge {
    color: #70a5fd;
    font-weight: 800;
    font-size: 12px;
    letter-spacing: 1.5px;
    padding: 0 10px 0 12px;
}

QPushButton.win-btn {
    background: transparent;
    border: none;
    color: #9aa4b2;
    font-size: 12px;
    min-width: 38px;
    min-height: 36px;
}
QPushButton.win-btn:hover {
    background-color: #1c1f26;
    color: #ffffff;
}
QPushButton#CloseBtn:hover {
    background-color: #d9383a;
    color: #ffffff;
}

QPushButton#NewTabPlusBtn, QToolButton#ContainerMenuBtn {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: #9aa4b2;
    padding: 5px 7px;
    margin: 4px 2px;
}
QPushButton#NewTabPlusBtn:hover, QToolButton#ContainerMenuBtn:hover {
    background-color: #1d2028;
    color: #ffffff;
}
QToolButton#ContainerMenuBtn::menu-indicator {
    image: none;
}

QTabWidget#BrowserTabs::pane {
    border: none;
    background-color: #0b0c0e;
}
QTabBar {
    background-color: #0b0c0e;
}
QTabBar::tab {
    background-color: transparent;
    color: #8b949e;
    border: 1px solid transparent;
    border-bottom: none;
    border-top-left-radius: 10px;
    border-top-right-radius: 10px;
    padding: 7px 12px;
    margin: 4px 2px 0 2px;
    min-width: 130px;
    max-width: 220px;
}
QTabBar::tab:selected {
    background-color: #111215;
    color: #f0f6fc;
    border-color: #23262e;
}
QTabBar::tab:hover:!selected {
    background-color: #14161b;
    color: #c9d1d9;
}

/* Matte Obsidian Navigation Bar */
QWidget#NavBar {
    background-color: #111215;
    border-bottom: 1px solid #1e2027;
}

QFrame#OmniboxShell {
    background-color: #08090b;
    border: 1px solid #262933;
    border-radius: 16px;
}
QFrame#OmniboxShell:focus-within {
    border: 1.5px solid #587dff;
    background-color: #090b10;
}

QLineEdit#Omnibox {
    background-color: transparent;
    border: none;
    padding: 4px 6px;
    color: #e6edf3;
    font-size: 13px;
    selection-background-color: #264f9c;
}

QToolButton, QPushButton.nav-btn {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    color: #b4becb;
    padding: 5px;
    min-width: 28px;
    min-height: 28px;
}
QToolButton:hover, QPushButton.nav-btn:hover {
    background-color: #1f222a;
    color: #ffffff;
}
QToolButton:checked, QPushButton.nav-btn:checked {
    background-color: rgba(88, 125, 255, 0.2);
    border-color: #587dff;
    color: #8ab4ff;
}

QPushButton#InlineShieldBtn {
    background-color: rgba(63, 185, 80, 0.14);
    border: 1px solid rgba(63, 185, 80, 0.34);
    border-radius: 11px;
    color: #7ee787;
    padding: 2px 9px;
    font-size: 11px;
    font-weight: 600;
    min-height: 20px;
}
QPushButton#InlineShieldBtn:hover {
    background-color: rgba(63, 185, 80, 0.25);
}

QPushButton#ShieldCounterBadge {
    background-color: rgba(88, 125, 255, 0.14);
    border: 1px solid rgba(88, 125, 255, 0.32);
    border-radius: 10px;
    color: #9bb8ff;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 600;
    min-height: 22px;
}
QPushButton#ShieldCounterBadge:hover {
    background-color: rgba(88, 125, 255, 0.26);
    color: #ffffff;
}

QDockWidget {
    color: #e6edf3;
    titlebar-close-icon: none;
}
QDockWidget::title {
    background-color: #111215;
    padding: 6px 10px;
    border-bottom: 1px solid #1e2027;
    font-weight: 600;
}

QTableWidget, QListWidget, QTreeWidget {
    background-color: #0b0c0e;
    color: #e6edf3;
    border: 1px solid #1e2027;
    gridline-color: #16181e;
    alternate-background-color: #101216;
}
QHeaderView::section {
    background-color: #14161b;
    color: #8b949e;
    border: none;
    border-bottom: 1px solid #23262e;
    padding: 5px 8px;
    font-weight: 600;
}

QDialog, QMenu {
    background-color: #13151a;
    color: #e6edf3;
    border: 1px solid #262933;
    border-radius: 8px;
}
QMenu::item {
    padding: 6px 18px;
}
QMenu::item:selected {
    background-color: #264f9c;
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
    background-color: #181b22;
    border: 1px solid #2a2e39;
    border-radius: 6px;
    color: #e6edf3;
    padding: 6px 12px;
}
QPushButton.secondary-btn:hover {
    border-color: #587dff;
}

QFrame#CrashBanner {
    background-color: rgba(210, 153, 34, 0.16);
    border-bottom: 1px solid #d29922;
}
"""
