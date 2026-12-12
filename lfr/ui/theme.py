"""Sleek dark glass QSS stylesheet for LFR matching modern translucent chrome."""

DARK_QSS = """
QMainWindow, QWidget#RootContainer {
    background-color: #090b10;
    color: #e6edf3;
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}

QWidget#TabCornerLeft, QWidget#TabCornerRight {
    background-color: #090b10;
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
    min-height: 34px;
}
QPushButton.win-btn:hover {
    background-color: #1c2230;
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
    font-size: 15px;
    padding: 4px 8px;
    margin: 4px 2px;
}
QToolButton#ContainerMenuBtn::menu-indicator {
    image: none;
}
QPushButton#NewTabPlusBtn:hover, QToolButton#ContainerMenuBtn:hover {
    background-color: #1b212e;
    color: #ffffff;
}

QTabWidget#BrowserTabs::pane {
    border: none;
    background-color: #090b10;
}
QTabWidget#BrowserTabs::tab-bar {
    alignment: left;
}
QTabBar {
    background-color: #090b10;
}
QTabBar::tab {
    background-color: transparent;
    color: #8b949e;
    border: 1px solid transparent;
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    padding: 7px 12px;
    margin: 4px 2px 0 2px;
    min-width: 120px;
    max-width: 210px;
}
QTabBar::tab:selected {
    background-color: #151923;
    color: #f0f6fc;
    border-color: #262e40;
}
QTabBar::tab:hover:!selected {
    background-color: #11151e;
    color: #c9d1d9;
}

QWidget#NavBar {
    background-color: #151923;
    border-bottom: 1px solid #222938;
}

QFrame#OmniboxShell {
    background-color: #080a0f;
    border: 1px solid #28334a;
    border-radius: 10px;
}
QFrame#OmniboxShell:focus-within {
    border: 1px solid #4f7cff;
}

QLineEdit#Omnibox {
    background-color: transparent;
    border: none;
    padding: 5px 6px;
    color: #e6edf3;
    font-size: 13px;
    selection-background-color: #264f9c;
}

QToolButton, QPushButton.nav-btn {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 7px;
    color: #b4becb;
    padding: 5px 8px;
    font-size: 12px;
}
QToolButton:hover, QPushButton.nav-btn:hover {
    background-color: #202636;
    color: #ffffff;
}
QToolButton:checked, QPushButton.nav-btn:checked {
    background-color: rgba(79, 124, 255, 0.22);
    border-color: #4f7cff;
    color: #8ab4ff;
}

QPushButton#InlineShieldBtn {
    background-color: rgba(63, 185, 80, 0.14);
    border: 1px solid rgba(63, 185, 80, 0.35);
    border-radius: 7px;
    color: #7ee787;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}
QPushButton#InlineShieldBtn:hover {
    background-color: rgba(63, 185, 80, 0.25);
}

QToolButton#InlineLiteBtn {
    background-color: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 7px;
    color: #9aa4b2;
    padding: 2px 8px;
    font-size: 11px;
}
QToolButton#InlineLiteBtn:checked {
    background-color: rgba(210, 153, 34, 0.24);
    border-color: #d29922;
    color: #f2cc60;
}

QDockWidget {
    color: #e6edf3;
    titlebar-close-icon: none;
}
QDockWidget::title {
    background-color: #121620;
    padding: 6px 10px;
    border-bottom: 1px solid #222938;
    font-weight: 600;
}

QTableWidget, QListWidget, QTreeWidget {
    background-color: #0b0e14;
    color: #e6edf3;
    border: 1px solid #1e2534;
    gridline-color: #161c28;
    alternate-background-color: #10141d;
}
QHeaderView::section {
    background-color: #141924;
    color: #8b949e;
    border: none;
    border-bottom: 1px solid #252f42;
    padding: 5px 8px;
    font-weight: 600;
}

QDialog, QMenu {
    background-color: #131822;
    color: #e6edf3;
    border: 1px solid #2a3449;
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
    background-color: #18202d;
    border: 1px solid #2b384e;
    border-radius: 6px;
    color: #e6edf3;
    padding: 6px 12px;
}
QPushButton.secondary-btn:hover {
    border-color: #4f7cff;
}

QFrame#CrashBanner {
    background-color: rgba(210, 153, 34, 0.16);
    border-bottom: 1px solid #d29922;
}
"""
