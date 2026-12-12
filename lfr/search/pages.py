"""Frosted-glass New-Tab and dark SearXNG Results UI served over the lfr:// scheme."""

from __future__ import annotations

import html
import mimetypes
import sys
from datetime import datetime
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, quote_plus, urlparse

from PySide6.QtCore import QBuffer, QIODevice, QObject, QUrl, Signal
from PySide6.QtWebEngineCore import QWebEngineUrlRequestJob, QWebEngineUrlScheme, QWebEngineUrlSchemeHandler

from lfr.privacy.filter_lists import CompiledFilterEngine
from lfr.search.searxng_client import SearchResponse, SearXNGClient, resolve_bang
from lfr.storage.db import BrowserDatabase


def register_lfr_url_scheme() -> None:
    """Register the custom lfr:// scheme before QApplication is instantiated."""
    scheme = QWebEngineUrlScheme(b"lfr")
    scheme.setFlags(
        QWebEngineUrlScheme.Flag.SecureScheme
        | QWebEngineUrlScheme.Flag.LocalScheme
        | QWebEngineUrlScheme.Flag.LocalAccessAllowed
    )
    QWebEngineUrlScheme.registerScheme(scheme)


def _default_wallpaper_path() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidate = Path(sys._MEIPASS) / "lfr" / "assets" / "wallpaper.jpg"  # type: ignore[attr-defined]
        if candidate.exists():
            return candidate
    return Path(__file__).resolve().parent.parent / "assets" / "wallpaper.jpg"


_GLASS_NEWTAB_CSS = """
:root {
  --glass-bg: linear-gradient(135deg, rgba(255, 255, 255, 0.25), rgba(185, 220, 255, 0.16));
  --glass-border: rgba(255, 255, 255, 0.36);
  --glass-shadow: 0 18px 44px rgba(8, 22, 48, 0.28);
  --text-light: #ffffff;
  --text-soft: rgba(255, 255, 255, 0.82);
}
* { box-sizing: border-box; }
html, body {
  margin: 0;
  padding: 0;
  width: 100%;
  height: 100%;
  overflow: hidden;
  font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif;
  color: var(--text-light);
}
body {
  background: #1875c4 url('lfr://wallpaper') center center / cover no-repeat fixed;
  position: relative;
}
.scrim {
  position: fixed;
  inset: 0;
  background: radial-gradient(circle at center, rgba(10, 28, 56, 0.04) 0%, rgba(8, 20, 44, 0.24) 100%);
  pointer-events: none;
}
.canvas {
  position: relative;
  z-index: 1;
  width: 100%;
  height: 100%;
  padding: 36px 48px 28px;
  display: grid;
  grid-template-columns: 1fr 1fr;
  grid-template-rows: auto 1fr auto;
  gap: 24px;
  align-items: start;
}
.glass {
  background: var(--glass-bg);
  backdrop-filter: blur(22px) saturate(165%);
  -webkit-backdrop-filter: blur(22px) saturate(165%);
  border: 1px solid var(--glass-border);
  border-radius: 22px;
  box-shadow: var(--glass-shadow);
}
.card-title {
  font-size: 13px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.94);
  letter-spacing: 0.2px;
  text-shadow: 0 1px 4px rgba(0, 0, 0, 0.2);
}

/* Top-Left: Favorites Glass Dock */
.favorites-card {
  justify-self: start;
  padding: 14px 18px 18px;
  max-width: 520px;
}
.fav-row {
  display: flex;
  align-items: center;
  gap: 11px;
  flex-wrap: wrap;
  margin-top: 12px;
}
.fav-tile {
  width: 40px;
  height: 40px;
  border-radius: 11px;
  display: flex;
  align-items: center;
  justify-content: center;
  text-decoration: none;
  color: #fff;
  font-weight: 700;
  font-size: 14px;
  box-shadow: 0 6px 14px rgba(0, 0, 0, 0.22);
  transition: transform 0.15s ease, box-shadow 0.15s ease;
}
.fav-tile:hover {
  transform: translateY(-2px) scale(1.06);
  box-shadow: 0 10px 20px rgba(0, 0, 0, 0.3);
}

/* Top-Right: To Do Glass Panel */
.todo-card {
  justify-self: end;
  width: 315px;
  min-height: 196px;
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  background: linear-gradient(145deg, rgba(22, 130, 224, 0.48), rgba(255, 255, 255, 0.2));
}
.todo-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.todo-pills {
  display: flex;
  gap: 6px;
  margin-top: 8px;
}
.pill {
  background: rgba(255, 255, 255, 0.24);
  border: 1px solid rgba(255, 255, 255, 0.25);
  border-radius: 999px;
  padding: 2px 9px;
  font-size: 11px;
  font-weight: 600;
}
.todo-list {
  margin: 12px 0 0;
  padding: 0;
  list-style: none;
  flex: 1;
  max-height: 110px;
  overflow-y: auto;
}
.todo-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 4px 0;
  font-size: 12.5px;
}
.todo-item a.task-link {
  color: #ffffff;
  text-decoration: none;
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.todo-item.done a.task-link {
  text-decoration: line-through;
  opacity: 0.6;
}
.todo-del {
  color: rgba(255, 255, 255, 0.72);
  text-decoration: none;
  font-size: 13px;
  padding: 0 4px;
}
.todo-del:hover { color: #ffffff; }
.todo-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 10px;
}
.todo-add-form {
  display: flex;
  gap: 6px;
  flex: 1;
}
.todo-input {
  flex: 1;
  min-width: 0;
  background: rgba(255, 255, 255, 0.22);
  border: 1px solid rgba(255, 255, 255, 0.34);
  border-radius: 999px;
  padding: 5px 11px;
  color: #ffffff;
  font-size: 12px;
  outline: none;
}
.todo-input::placeholder { color: rgba(255, 255, 255, 0.75); }
.plus-circle {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.45);
  background: rgba(255, 255, 255, 0.25);
  color: #ffffff;
  font-size: 16px;
  line-height: 1;
  cursor: pointer;
}
.plus-circle:hover { background: rgba(255, 255, 255, 0.38); }

/* Bottom-Left: Recently Visited Glass Card */
.recent-card {
  grid-row: 3;
  grid-column: 1;
  justify-self: start;
  align-self: end;
  width: 215px;
  min-height: 185px;
  padding: 16px;
  display: flex;
  flex-direction: column;
}
.recent-empty {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  text-align: center;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.72);
}
.recent-list {
  margin-top: 10px;
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.recent-link {
  display: block;
  padding: 6px 8px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.14);
  color: #ffffff;
  text-decoration: none;
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.recent-link:hover { background: rgba(255, 255, 255, 0.26); }

/* Bottom-Right: Date Card + Compact Glass Search/Shield Bar */
.bottom-right-wrap {
  grid-row: 3;
  grid-column: 2;
  justify-self: end;
  align-self: end;
  display: flex;
  align-items: flex-end;
  gap: 16px;
}
.date-card {
  width: 158px;
  height: 164px;
  padding: 18px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  background: linear-gradient(155deg, rgba(24, 152, 240, 0.68), rgba(168, 222, 255, 0.34));
}
.date-day {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 1px;
  text-transform: uppercase;
  opacity: 0.92;
}
.date-num {
  font-size: 46px;
  font-weight: 800;
  line-height: 1.05;
  margin: 4px 0;
}
.date-month {
  font-size: 14px;
  font-weight: 700;
  letter-spacing: 1.2px;
  text-transform: uppercase;
  opacity: 0.92;
}

.dock-bar {
  position: fixed;
  left: 50%;
  bottom: 28px;
  transform: translateX(-50%);
  z-index: 2;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 14px;
  border-radius: 999px;
  min-width: 540px;
  max-width: 680px;
}
.dock-search {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 8px;
}
.dock-input {
  flex: 1;
  background: transparent;
  border: none;
  color: #ffffff;
  font-size: 13.5px;
  outline: none;
}
.dock-input::placeholder { color: rgba(255, 255, 255, 0.78); }
.shield-chip {
  background: rgba(16, 26, 44, 0.45);
  border: 1px solid rgba(255, 255, 255, 0.24);
  border-radius: 999px;
  padding: 4px 10px;
  font-size: 11px;
  font-weight: 600;
  white-space: nowrap;
}
.wp-btn {
  color: #ffffff;
  text-decoration: none;
  font-size: 11px;
  font-weight: 600;
  padding: 4px 10px;
  border-radius: 999px;
  background: rgba(16, 26, 44, 0.35);
  border: 1px solid rgba(255, 255, 255, 0.25);
}
.wp-btn:hover { background: rgba(255, 255, 255, 0.28); }
"""

_DARK_RESULTS_CSS = """
:root {
  --bg: #0b0f14;
  --surface: #121821;
  --surface-2: #18212d;
  --border: #253142;
  --text: #e6edf3;
  --muted: #8b949e;
  --accent: #58a6ff;
  --green: #3fb950;
  --amber: #d29922;
  --red: #f85149;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif;
  background: radial-gradient(circle at top, #131c28 0%, var(--bg) 55%);
  color: var(--text);
  min-height: 100vh;
}
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
.wrap { max-width: 920px; margin: 0 auto; padding: 30px 24px 64px; }
.topbar { display: flex; align-items: center; gap: 14px; margin-bottom: 22px; }
.topbar-logo { font-weight: 800; font-size: 20px; letter-spacing: 3px; color: var(--accent); }
.search-form { display: flex; gap: 10px; margin: 0; flex: 1; }
.search-input {
  flex: 1; padding: 12px 16px; border-radius: 12px;
  border: 1px solid var(--border); background: var(--surface);
  color: var(--text); font-size: 14px; outline: none;
}
.search-input:focus { border-color: var(--accent); box-shadow: 0 0 0 3px rgba(88,166,255,0.18); }
.search-btn {
  padding: 0 20px; border-radius: 12px; border: none; cursor: pointer;
  background: var(--accent); color: #081018; font-weight: 700; font-size: 14px;
}
.result-card {
  background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
  padding: 16px 18px; margin-bottom: 12px;
}
.result-card:hover { border-color: #36475e; }
.result-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
.result-title { font-size: 17px; font-weight: 600; }
.result-url { font-size: 12px; color: var(--green); margin: 4px 0 8px; word-break: break-all; }
.result-snippet { font-size: 14px; color: #c9d1d9; line-height: 1.5; margin: 0 0 10px; }
.result-meta { display: flex; align-items: center; gap: 10px; font-size: 12px; color: var(--muted); }
.badge { padding: 2px 8px; border-radius: 999px; font-weight: 600; font-size: 11px; }
.grade-A { background: rgba(63,185,80,0.15); color: var(--green); border: 1px solid rgba(63,185,80,0.35); }
.grade-B { background: rgba(210,153,34,0.15); color: var(--amber); border: 1px solid rgba(210,153,34,0.35); }
.grade-C { background: rgba(248,81,73,0.15); color: var(--red); border: 1px solid rgba(248,81,73,0.35); }
.preview-btn {
  padding: 5px 11px; border-radius: 8px; border: 1px solid var(--border);
  background: var(--surface-2); color: var(--text); font-size: 12px; cursor: pointer;
}
.preview-btn:hover { border-color: var(--accent); color: var(--accent); text-decoration: none; }
.notice {
  background: rgba(210,153,34,0.12); border: 1px solid rgba(210,153,34,0.4);
  border-radius: 12px; padding: 18px; color: #f2cc60; line-height: 1.5;
}
"""

_DEFAULT_FAVORITES: tuple[tuple[str, str, str, str], ...] = (
    ("YouTube", "https://www.youtube.com", "#ff0033", "▶"),
    ("GitHub", "https://github.com", "#1f2328", "GH"),
    ("Stack Overflow", "https://stackoverflow.com", "#f48024", "SO"),
    ("DuckDuckGo", "https://duckduckgo.com", "#de5833", "DDG"),
    ("Wikipedia", "https://en.wikipedia.org", "#2c3e50", "W"),
    ("Reddit", "https://www.reddit.com", "#ff4500", "R"),
    ("X", "https://x.com", "#0f1419", "𝕏"),
)


def render_newtab_html(
    stats: dict[str, object],
    rule_count: int,
    db: BrowserDatabase,
) -> str:
    blocked = int(stats.get("blocked_count", 0))
    mb_saved = float(stats.get("mb_saved", 0.0))

    bookmarks = [] if db.is_closed else db.list_bookmarks()[:8]
    recent_items = [] if db.is_closed else db.search_history(limit=4)
    todos: list[dict[str, object]] = (
        [] if db.is_closed else (db.get_state("newtab_todos", []) or [])
    )

    # Favorites tiles (bookmarks + curated defaults)
    tiles: list[str] = []
    if bookmarks:
        palette = ("#2563eb", "#7c3aed", "#059669", "#db2777", "#ea580c", "#0891b2", "#4f46e5", "#16a34a")
        for i, bm in enumerate(bookmarks):
            letter = (bm.title.strip()[:2] or "★").upper()
            bg = palette[i % len(palette)]
            tiles.append(
                f'<a class="fav-tile" style="background:{bg};" href="{html.escape(bm.url)}" '
                f'title="{html.escape(bm.title)}">{html.escape(letter)}</a>'
            )
    else:
        for title, url, bg, icon in _DEFAULT_FAVORITES:
            tiles.append(
                f'<a class="fav-tile" style="background:{bg};" href="{url}" '
                f'title="{title}">{icon}</a>'
            )

    # To-Do items
    pending_count = sum(1 for t in todos if not t.get("done"))
    todo_rows: list[str] = []
    for idx, task in enumerate(todos):
        text = html.escape(str(task.get("text", "")))
        done = bool(task.get("done"))
        cls = "todo-item done" if done else "todo-item"
        mark = "☑" if done else "☐"
        todo_rows.append(
            f'<li class="{cls}">'
            f'<a class="task-link" href="lfr://todo?action=toggle&idx={idx}">{mark} {text}</a>'
            f'<a class="todo-del" href="lfr://todo?action=del&idx={idx}" title="Remove">×</a>'
            f"</li>"
        )
    todo_list_html = (
        "".join(todo_rows)
        if todo_rows
        else '<li class="todo-item" style="opacity:0.75;">Inbox zero — add a task below</li>'
    )

    # Recently Visited
    if recent_items:
        recent_html = '<div class="recent-list">' + "".join(
            f'<a class="recent-link" href="{html.escape(item.url)}" title="{html.escape(item.url)}">'
            f"{html.escape(item.title or item.url)}</a>"
            for item in recent_items
        ) + "</div>"
    else:
        recent_html = '<div class="recent-empty">No recently visited sites</div>'

    now = datetime.now()
    day_name = now.strftime("%A").upper()
    day_num = now.strftime("%d").lstrip("0") or "1"
    month_name = now.strftime("%b").upper()

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>New Tab</title>
<style>{_GLASS_NEWTAB_CSS}</style>
</head>
<body>
  <div class="scrim"></div>
  <div class="canvas">
    <section class="glass favorites-card">
      <div class="card-title">Favorites</div>
      <div class="fav-row">{"".join(tiles)}</div>
    </section>

    <section class="glass todo-card">
      <div class="todo-head">
        <div class="card-title">To do</div>
      </div>
      <div class="todo-pills">
        <span class="pill">All {len(todos)}</span>
        <span class="pill">Inbox {pending_count}</span>
      </div>
      <ul class="todo-list">{todo_list_html}</ul>
      <div class="todo-footer">
        <form class="todo-add-form" onsubmit="event.preventDefault(); const v=document.getElementById('todo-in').value.trim(); if(v) location.href='lfr://todo?action=add&text='+encodeURIComponent(v);">
          <input id="todo-in" class="todo-input" type="text" placeholder="Add task..." />
          <button class="plus-circle" type="submit" title="Add Task">+</button>
        </form>
      </div>
    </section>

    <section class="glass recent-card">
      <div class="card-title">Recently Visited</div>
      {recent_html}
    </section>

    <div class="bottom-right-wrap">
      <section class="glass date-card">
        <div class="date-day">{day_name}</div>
        <div class="date-num">{day_num}</div>
        <div class="date-month">{month_name}</div>
      </section>
    </div>
  </div>

  <div class="glass dock-bar">
    <form class="dock-search" onsubmit="event.preventDefault(); const q=document.getElementById('q').value.trim(); if(q) location.href='lfr://search?q='+encodeURIComponent(q);">
      <span>⌕</span>
      <input id="q" class="dock-input" type="text" placeholder="Search SearXNG (!gh, !so, !yt)..." />
    </form>
    <span class="shield-chip">🛡 {blocked:,} &bull; {mb_saved:.2f} MB &bull; {rule_count:,} rules</span>
    <a class="wp-btn" href="lfr://pick-wallpaper" title="Choose custom background wallpaper">Wallpaper</a>
  </div>
</body>
</html>"""


def render_search_results_html(response: SearchResponse) -> str:
    safe_query = html.escape(response.query)
    if not response.backend_online:
        body_html = f"""
        <div class="notice">
          <strong>Local SearXNG is not reachable on http://localhost:8080.</strong><br>
          Start it with <code>docker compose -f searxng/docker-compose.yml up -d</code>.<br><br>
          Error: <code>{html.escape(response.error_message)}</code><br><br>
          You can still use instant bang shortcuts directly from the search box:
          <a href="https://github.com/search?q={quote_plus(response.query)}">!gh GitHub</a> &bull;
          <a href="https://stackoverflow.com/search?q={quote_plus(response.query)}">!so Stack Overflow</a> &bull;
          <a href="https://www.youtube.com/results?search_query={quote_plus(response.query)}">!yt YouTube</a>
        </div>"""
    elif not response.results:
        body_html = '<div class="notice">No results returned from SearXNG for this query.</div>'
    else:
        cards: list[str] = []
        for item in response.results:
            grade_cls = f"grade-{item.privacy.grade}"
            preview_href = f"lfr://preview?url={quote_plus(item.url)}&title={quote_plus(item.title)}"
            cards.append(
                f"""
                <div class="result-card">
                  <div class="result-head">
                    <a class="result-title" href="{html.escape(item.url)}">{html.escape(item.title)}</a>
                    <div style="display:flex;gap:8px;align-items:center;">
                      <span class="badge {grade_cls}">Privacy {html.escape(item.privacy.grade)} &bull; {html.escape(item.privacy.label)}</span>
                      <a class="preview-btn" href="{preview_href}">Zero-Click Preview</a>
                    </div>
                  </div>
                  <div class="result-url">{html.escape(item.url)}</div>
                  <p class="result-snippet">{html.escape(item.snippet)}</p>
                  <div class="result-meta">
                    <span>Engine: {html.escape(item.engine)}</span>
                    <span>Domain: {html.escape(item.privacy.domain)}</span>
                  </div>
                </div>"""
            )
        body_html = "\n".join(cards)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{safe_query} — LFR Search</title>
<style>{_DARK_RESULTS_CSS}</style>
</head>
<body>
  <div class="wrap">
    <div class="topbar">
      <a class="topbar-logo" href="lfr://newtab">LFR</a>
      <form class="search-form" onsubmit="event.preventDefault(); const q=document.getElementById('q').value.trim(); if(q) location.href='lfr://search?q='+encodeURIComponent(q);">
        <input id="q" class="search-input" type="text" value="{safe_query}" />
        <button class="search-btn" type="submit">Search</button>
      </form>
    </div>
    {body_html}
  </div>
</body>
</html>"""


class LfrUrlSchemeHandler(QWebEngineUrlSchemeHandler):
    """Serves lfr://newtab, lfr://wallpaper, lfr://todo, lfr://search, and lfr://preview."""

    preview_requested = Signal(str, str)
    wallpaper_pick_requested = Signal()

    def __init__(
        self,
        searxng_client: SearXNGClient,
        filter_engine_provider: Callable[[], CompiledFilterEngine],
        stats_provider: Callable[[], dict[str, object]],
        db: BrowserDatabase,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._searxng = searxng_client
        self._get_engine = filter_engine_provider
        self._get_stats = stats_provider
        self._db = db
        self._buffers: list[QBuffer] = []

    def requestStarted(self, job: QWebEngineUrlRequestJob) -> None:  # noqa: N802
        if self._db.is_closed:
            job.fail(QWebEngineUrlRequestJob.Error.RequestAborted)
            return
        url = job.requestUrl()
        host = url.host().lower()
        qs = parse_qs(url.query())

        if host == "wallpaper":
            self._serve_wallpaper(job)
            return

        if host == "pick-wallpaper":
            self.wallpaper_pick_requested.emit()
            job.fail(QWebEngineUrlRequestJob.Error.RequestAborted)
            return

        if host == "todo":
            self._handle_todo_action(qs)
            job.redirect(QUrl("lfr://newtab"))
            return

        if host == "preview":
            target = (qs.get("url") or [""])[0]
            title = (qs.get("title") or ["Preview"])[0]
            if target:
                self.preview_requested.emit(target, title)
            job.fail(QWebEngineUrlRequestJob.Error.RequestAborted)
            return

        if host == "search":
            query = (qs.get("q") or [""])[0].strip()
            bang = resolve_bang(query)
            if bang is not None:
                job.redirect(QUrl(bang.target_url))
                return
            engine = self._get_engine()
            response = self._searxng.search(query, filter_engine=engine)
            self._reply_bytes(job, b"text/html; charset=utf-8", render_search_results_html(response).encode("utf-8"))
            return

        # Default: lfr://newtab
        engine = self._get_engine()
        html_doc = render_newtab_html(
            stats=self._get_stats(),
            rule_count=engine.rule_count,
            db=self._db,
        )
        self._reply_bytes(job, b"text/html; charset=utf-8", html_doc.encode("utf-8"))

    def _serve_wallpaper(self, job: QWebEngineUrlRequestJob) -> None:
        custom = self._db.get_state("wallpaper_path", "")
        path = Path(custom) if custom and Path(custom).is_file() else _default_wallpaper_path()
        if not path.is_file():
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        mime, _ = mimetypes.guess_type(str(path))
        content_type = (mime or "image/jpeg").encode("ascii")
        self._reply_bytes(job, content_type, path.read_bytes())

    def _handle_todo_action(self, qs: dict[str, list[str]]) -> None:
        action = (qs.get("action") or [""])[0]
        todos: list[dict[str, object]] = list(self._db.get_state("newtab_todos", []) or [])
        if action == "add":
            text = (qs.get("text") or [""])[0].strip()
            if text:
                todos.append({"text": text, "done": False})
        elif action == "toggle":
            try:
                idx = int((qs.get("idx") or ["-1"])[0])
                if 0 <= idx < len(todos):
                    todos[idx]["done"] = not bool(todos[idx].get("done"))
            except ValueError:
                pass
        elif action == "del":
            try:
                idx = int((qs.get("idx") or ["-1"])[0])
                if 0 <= idx < len(todos):
                    todos.pop(idx)
            except ValueError:
                pass
        self._db.set_state("newtab_todos", todos)

    def _reply_bytes(self, job: QWebEngineUrlRequestJob, mime_type: bytes, data: bytes) -> None:
        buf = QBuffer(job)
        buf.setData(data)
        buf.open(QIODevice.OpenModeFlag.ReadOnly)
        self._buffers.append(buf)
        job.destroyed.connect(lambda: self._buffers.remove(buf) if buf in self._buffers else None)
        job.reply(mime_type, buf)
