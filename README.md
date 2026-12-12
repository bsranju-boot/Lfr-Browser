# LFR — Privacy-First Modular Browser

**LFR** is a modular, privacy-focused desktop web browser built with **Python**, **PySide6 (QtWebEngine)**, **adblockparser**, **readability-lxml**, and **self-hosted SearXNG**.

![LFR Browser Preview](docs/lfr-preview.png)

## Architecture

```text
lfr/
├── main.py                    # App bootstrap, lfr:// scheme registration, lifecycle
├── ui/
│   ├── main_window.py         # Frameless QMainWindow, custom titlebar, crash recovery
│   ├── tab_manager.py         # Multi-tab QTabWidget, container tabs & hibernation
│   ├── split_pane.py          # Split-screen dual QWebEngineView panes
│   ├── navbar.py              # Navigation controls, omnibox, bang routing & toggles
│   ├── shield_popup.py        # Live Shield popup with blocked count & MB-saved counter
│   ├── waterfall_inspector.py # Real-time Blocked-Tracker Waterfall Inspector
│   ├── preview_drawer.py      # Side-panel Zero-Click Result Preview Drawer
│   ├── dialogs.py             # History/Bookmarks library & Unpacked Extensions dialog
│   └── theme.py               # Dark QSS theme
├── privacy/
│   ├── filter_lists.py        # EasyList, EasyPrivacy & Cookie-Banner downloader/compiler
│   ├── interceptor.py         # QWebEngineUrlRequestInterceptor (ads, params, HTTPS, Lite)
│   ├── cookies.py             # QWebEngineCookieStore third-party cookie blocker
│   ├── containers.py          # Isolated QWebEngineProfile tab containers
│   └── injection.py           # DocumentCreation Canvas/WebGL noise & cosmetic CSS hiding
├── search/
│   ├── searxng_client.py      # SearXNG JSON API client + !gh / !so / !yt bang shortcuts
│   ├── domain_scorer.py       # EasyPrivacy domain privacy grading (A/B/C)
│   └── pages.py               # Dark HTML/CSS New-Tab & Results UI (lfr://newtab, lfr://search)
├── storage/
│   ├── db.py                  # SQLite database (history, bookmarks, app_state, shield_totals)
│   ├── session.py             # Crash recovery & tab snapshot store
│   └── archiver.py            # One-click Page-to-Markdown offline archiver
└── extensions/
    └── manager.py             # QWebEngineExtensionManager for unpacked extensions
```

## Key Features

### Phase 1: Core Browser Shell
- Frameless `QMainWindow` with custom draggable titlebar and window controls
- Multi-tab `QTabWidget` with middle-click close, `Ctrl+T` / `Ctrl+W` / `Ctrl+Shift+T` / `Ctrl+L`
- Split-screen dual `QWebEngineView` panes (`Ctrl+\`) with active-pane navigation tracking

### Phase 2: Brave-Style Shield & Privacy Engine
- Downloads and caches **EasyList**, **EasyPrivacy**, and **Cookie-Banner** lists
- `QWebEngineUrlRequestInterceptor` drops ad/tracker/telemetry requests
- Strips `utm_*`, `fbclid`, `gclid` (and related tracking query parameters)
- Automatic `http://` -> `https://` upgrades (preserving `localhost` and LAN hosts)
- Blocks third-party cookies via `QWebEngineCookieStore.setCookieFilter`
- Isolated `QWebEngineProfile` tab containers (`Default`, `Work`, `Shopping`, `Private Tab`)
- `DocumentCreation` JS injection for Canvas & WebGL fingerprint noise + cosmetic CSS popup hiding
- **Lite Mode** blocking web fonts and media autoplay

### Phase 3: Self-Hosted SearXNG Search Engine
- Docker configuration in `searxng/` (`settings.yml` with `json` format enabled, port `8080`)
- Omnibox routing to `http://localhost:8080/search?format=json`
- Instant bang shortcuts: `!gh` (GitHub), `!so` (Stack Overflow), `!yt` (YouTube)
- EasyPrivacy domain scoring badges on search results + Dark `lfr://newtab` & `lfr://search` UI
- Side-panel **Zero-Click Result Preview Drawer**

### Phase 4: Power-User, Dev & Storage Features
- SQLite persistence (`data/lfr.db`) for history, bookmarks, and cumulative shield savings
- Crash recovery banner + automatic/manual **Tab Hibernation**
- Live Shield Popup with **MB-saved** counter and per-site shield toggle
- Real-time **Blocked-Tracker Waterfall Inspector** dock
- One-click **Page-to-Markdown** offline archiver (`readability-lxml` + `markdownify`)
- `QWebEngineExtensionManager` dialog for loading/toggling unpacked extensions

## Quick Start

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe -m lfr.main
```

### Start Local SearXNG (Docker)
```powershell
docker compose -f searxng/docker-compose.yml up -d
```

### Run Tests
```powershell
.\.venv\Scripts\pytest.exe -v tests
```

### Build Standalone Executable (PyInstaller)
```powershell
.\.venv\Scripts\pyinstaller.exe --noconfirm lfr.spec
```
Output executable: `dist/LFR/LFR.exe`.
