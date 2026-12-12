---
description: Stack constraints, architecture conventions, and privacy invariants for the LFR browser project.
---

# LFR Browser — Stack & Architecture Rules

## Core Stack
- **Language**: Python 3.14 (managed in local `.venv`, never pollute global site-packages).
- **UI & Engine**: `PySide6` (`QtWidgets`, `QtCore`, `QtGui`, `QtWebEngineCore`, `QtWebEngineWidgets`).
- **Ad/Tracker Filtering**: `adblockparser` backed by EasyList, EasyPrivacy, and cookie-banner filter lists.
- **Offline Archiving**: `readability-lxml` (+ `lxml` / HTML-to-Markdown conversion) for one-click Page-to-Markdown export.
- **Persistence**: Standard-library `sqlite3` for browsing history, bookmarks, session/crash recovery, and privacy stats.
- **Search Backend**: Self-hosted SearXNG (`http://localhost:8080`, `format=json` enabled in `settings.yml`).
- **Packaging**: `PyInstaller` for standalone Windows executable distribution.

## Modular Architecture
Keep responsibilities cleanly separated under `src/lfr/` (or `lfr/`):
- `lfr/app.py` — Application bootstrap, CLI entry point, crash-recovery hook, profile initialization.
- `lfr/ui/` — Custom frameless `QMainWindow` + custom titlebar, omnibox, tab bar (`QTabWidget`), split-screen dual `QWebEngineView` panes, shield popup, tracker waterfall inspector, preview drawer, and dark theme QSS.
- `lfr/privacy/` — `QWebEngineUrlRequestInterceptor` subclass (domain blocking, `utm_*`/`fbclid`/`gclid` stripping, `http://` → `https://` upgrades, Lite Mode), `QWebEngineCookieStore` third-party cookie blocker, isolated container `QWebEngineProfile`s, `DocumentCreation` JS fingerprint noise & CSS cosmetic injection.
- `lfr/search/` — SearXNG HTTP client, bang router (`!gh`, `!so`, `!yt`), EasyPrivacy domain scorer, dark New-Tab & Results HTML/CSS generator, and zero-click preview drawer integration.
- `lfr/storage/` — SQLite schema & repositories (history, bookmarks, session state for crash recovery & tab hibernation), Markdown archiver, filter-list downloader/cache.
- `lfr/extensions/` — `QWebEngineExtensionManager` wiring for unpacked Chromium/WebExtensions.
- `tests/` — Unit and integration tests (`pytest` / `unittest`) for interceptor rules, URL parameter stripping, bang parsing, SQLite persistence, and readability archiving.

## Coding & Safety Constraints
- **No external telemetry or analytics** in LFR itself; all browsing state stays local (`%LOCALAPPDATA%` / project `data/` during dev).
- **Fail closed on privacy features** where safe: strip tracking params before request dispatch, enforce third-party cookie blocking via `QWebEngineCookieStore` cookie filter, and keep container tab profiles strictly isolated (off-the-record or distinct storage paths).
- **Keep UI responsive**: filter-list loading, SearXNG queries, and EasyList compilation must not block the Qt main/UI thread for long operations.
- **Clean repo hygiene**: never commit `.venv/`, `data/`, downloaded filter lists cache, build artifacts (`build/`, `dist/`), or secrets.
