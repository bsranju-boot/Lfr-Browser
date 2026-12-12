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
  --glass-bg: rgba(255, 255, 255, 0.14);
  --glass-border: rgba(255, 255, 255, 0.25);
  --glass-shadow: 0 18px 42px rgba(6, 16, 36, 0.28);
  --text-light: #ffffff;
}
* { box-sizing: border-box; }
html, body {
  margin: 0;
  padding: 0;
  width: 100%;
  height: 100%;
  overflow: auto;
  font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif;
  color: var(--text-light);
}
body {
  background: #166cb8 url('lfr://wallpaper') center center / cover no-repeat fixed;
  position: relative;
}
.scrim {
  position: fixed;
  inset: 0;
  background: radial-gradient(circle at center, rgba(10, 28, 56, 0.03) 0%, rgba(8, 20, 44, 0.22) 100%);
  pointer-events: none;
}
.canvas {
  position: relative;
  z-index: 1;
  width: 100%;
  min-height: 100vh;
  padding: 36px 46px 30px;
  display: grid;
  grid-template-columns: 1fr 1fr;
  grid-template-rows: auto 1fr auto;
  gap: 24px;
  align-items: start;
}
.glass {
  background: var(--glass-bg);
  backdrop-filter: blur(20px) saturate(160%);
  -webkit-backdrop-filter: blur(20px) saturate(160%);
  border: 1px solid var(--glass-border);
  border-radius: 22px;
  box-shadow: var(--glass-shadow);
}
.card-title {
  font-size: 13px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.95);
  letter-spacing: 0.2px;
  text-shadow: 0 1px 4px rgba(0, 0, 0, 0.22);
}

/* Top-Left: Favorites Glass Dock */
.favorites-card {
  grid-row: 1;
  grid-column: 1;
  justify-self: start;
  padding: 15px 18px 18px;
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
  width: 44px;
  height: 44px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  text-decoration: none;
  color: #ffffff;
  font-weight: 700;
  font-size: 14px;
  box-shadow: 0 8px 18px rgba(0, 0, 0, 0.24);
  transition: transform 0.16s ease, box-shadow 0.16s ease;
}
.fav-tile svg {
  width: 22px;
  height: 22px;
  display: block;
}
.fav-tile:hover {
  transform: translateY(-3px) scale(1.06);
  box-shadow: 0 12px 24px rgba(0, 0, 0, 0.32);
}

/* Top-Right: To-Do Glass Widget */
.todo-card {
  grid-row: 1;
  grid-column: 2;
  justify-self: end;
  width: 324px;
  min-height: 204px;
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  background: linear-gradient(145deg, rgba(24, 134, 224, 0.38), rgba(255, 255, 255, 0.14));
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
.pill-btn {
  background: rgba(255, 255, 255, 0.18);
  border: 1px solid rgba(255, 255, 255, 0.25);
  border-radius: 999px;
  padding: 2px 10px;
  font-size: 11px;
  font-weight: 600;
  color: #ffffff;
  cursor: pointer;
}
.pill-btn.active {
  background: rgba(255, 255, 255, 0.36);
  border-color: rgba(255, 255, 255, 0.55);
}
.todo-list {
  margin: 12px 0 0;
  padding: 0;
  list-style: none;
  flex: 1;
  max-height: 112px;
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
  opacity: 0.62;
}
.todo-del {
  color: rgba(255, 255, 255, 0.72);
  text-decoration: none;
  font-size: 14px;
  padding: 0 4px;
}
.todo-del:hover { color: #ffffff; }
.todo-footer {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 10px;
}
.todo-add-form {
  display: flex;
  gap: 7px;
  flex: 1;
}
.todo-input {
  flex: 1;
  min-width: 0;
  background: rgba(255, 255, 255, 0.18);
  border: 1px solid rgba(255, 255, 255, 0.3);
  border-radius: 999px;
  padding: 6px 12px;
  color: #ffffff;
  font-size: 12px;
  outline: none;
}
.todo-input::placeholder { color: rgba(255, 255, 255, 0.76); }
.plus-circle {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.45);
  background: rgba(255, 255, 255, 0.24);
  color: #ffffff;
  font-size: 16px;
  line-height: 1;
  cursor: pointer;
}
.plus-circle:hover { background: rgba(255, 255, 255, 0.4); }

/* Bottom-Left: Recently Visited Glass Card */
.recent-card {
  grid-row: 3;
  grid-column: 1;
  justify-self: start;
  align-self: end;
  width: 240px;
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
  color: rgba(255, 255, 255, 0.74);
}
.recent-list {
  margin-top: 10px;
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.recent-link {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 9px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.14);
  color: #ffffff;
  text-decoration: none;
  font-size: 12px;
}
.recent-link span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.recent-link:hover { background: rgba(255, 255, 255, 0.26); }
.recent-fav {
  width: 15px;
  height: 15px;
  border-radius: 4px;
  flex-shrink: 0;
}

/* Bottom-Right: Date Tile + Live Shield Pill + Change Wallpaper */
.bottom-right-wrap {
  grid-row: 3;
  grid-column: 2;
  justify-self: end;
  align-self: end;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 12px;
}
.bottom-right-row {
  display: flex;
  align-items: flex-end;
  gap: 12px;
}
.shield-telemetry-pill {
  padding: 12px 15px;
  border-radius: 18px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 172px;
  background: rgba(14, 34, 64, 0.34);
  text-shadow: 0 1px 3px rgba(0, 0, 0, 0.35);
}
.shield-pill-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.7px;
  opacity: 0.92;
}
.shield-pill-metrics {
  font-size: 14px;
  font-weight: 700;
}
.shield-pill-sub {
  font-size: 11px;
  opacity: 0.82;
}
.date-card {
  width: 158px;
  height: 162px;
  padding: 18px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  background: linear-gradient(155deg, rgba(24, 152, 240, 0.56), rgba(255, 255, 255, 0.16));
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
.wp-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #ffffff;
  text-decoration: none;
  font-size: 11.5px;
  font-weight: 600;
  padding: 7px 13px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.16);
  backdrop-filter: blur(18px) saturate(160%);
  border: 1px solid rgba(255, 255, 255, 0.28);
  box-shadow: 0 8px 20px rgba(0, 0, 0, 0.22);
}
.wp-btn:hover { background: rgba(255, 255, 255, 0.28); }

@media (max-width: 820px) {
  .canvas {
    grid-template-columns: 1fr;
    grid-template-rows: auto;
    padding: 20px;
  }
  .favorites-card, .todo-card, .recent-card, .bottom-right-wrap {
    grid-column: 1;
    grid-row: auto;
    justify-self: stretch;
    width: auto;
    align-items: flex-start;
  }
  .bottom-right-row { flex-wrap: wrap; }
}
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
    (
        "YouTube",
        "https://www.youtube.com",
        "linear-gradient(135deg, #ff1e3c, #c9001b)",
        '<svg viewBox="0 0 24 24" fill="#fff"><path d="M21.6 7.2a2.7 2.7 0 0 0-1.9-1.9C18 4.8 12 4.8 12 4.8s-6 0-7.7.5A2.7 2.7 0 0 0 2.4 7.2 28.4 28.4 0 0 0 2 12a28.4 28.4 0 0 0 .4 4.8 2.7 2.7 0 0 0 1.9 1.9c1.7.5 7.7.5 7.7.5s6 0 7.7-.5a2.7 2.7 0 0 0 1.9-1.9A28.4 28.4 0 0 0 22 12a28.4 28.4 0 0 0-.4-4.8zM10 15.2V8.8l5.6 3.2-5.6 3.2z"/></svg>',
    ),
    (
        "GitHub",
        "https://github.com",
        "linear-gradient(135deg, #2b3137, #161b22)",
        '<svg viewBox="0 0 24 24" fill="#fff"><path d="M12 2C6.48 2 2 6.58 2 12.23c0 4.52 2.87 8.35 6.84 9.7.5.09.68-.22.68-.49v-1.72c-2.78.62-3.37-1.37-3.37-1.37-.45-1.18-1.11-1.5-1.11-1.5-.91-.64.07-.63.07-.63 1 .07 1.53 1.06 1.53 1.06.9 1.57 2.35 1.12 2.92.85.09-.66.35-1.12.64-1.38-2.22-.26-4.55-1.14-4.55-5.06 0-1.12.39-2.03 1.03-2.75-.1-.26-.45-1.3.1-2.71 0 0 .84-.28 2.75 1.05A9.38 9.38 0 0 1 12 6.84c.85 0 1.71.12 2.51.35 1.91-1.33 2.75-1.05 2.75-1.05.55 1.41.2 2.45.1 2.71.64.72 1.03 1.63 1.03 2.75 0 3.93-2.33 4.8-4.56 5.05.36.32.68.94.68 1.9v2.82c0 .27.18.59.69.49A10.22 10.22 0 0 0 22 12.23C22 6.58 17.52 2 12 2z"/></svg>',
    ),
    (
        "Instagram",
        "https://www.instagram.com",
        "linear-gradient(135deg, #f58529, #dd2a7b 55%, #8134af)",
        '<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.5" cy="6.5" r="1" fill="#fff"/></svg>',
    ),
    (
        "ChatGPT",
        "https://chatgpt.com",
        "linear-gradient(135deg, #10a37f, #0b7a5e)",
        '<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="1.8"><path d="M12 3a4.5 4.5 0 0 1 3.9 2.25A4.5 4.5 0 0 1 19.8 12a4.5 4.5 0 0 1-3.9 6.75A4.5 4.5 0 0 1 8.1 18.75 4.5 4.5 0 0 1 4.2 12 4.5 4.5 0 0 1 8.1 5.25 4.5 4.5 0 0 1 12 3z"/><circle cx="12" cy="12" r="2.2"/></svg>',
    ),
    (
        "Gemini",
        "https://gemini.google.com",
        "linear-gradient(135deg, #4285f4, #9b72cb)",
        '<svg viewBox="0 0 24 24" fill="#fff"><path d="M12 2c.6 5.2 4.8 9.4 10 10-5.2.6-9.4 4.8-10 10-.6-5.2-4.8-9.4-10-10 5.2-.6 9.4-4.8 10-10z"/></svg>',
    ),
    (
        "WhatsApp",
        "https://web.whatsapp.com",
        "linear-gradient(135deg, #25d366, #128c7e)",
        '<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2"><path d="M21 11.5a8.5 8.5 0 0 1-12.4 7.5L3 20.5l1.6-5.3A8.5 8.5 0 1 1 21 11.5z"/><path d="M9.5 9.2c.2-.4.5-.4.8-.4h.6c.2 0 .4.1.5.4l.7 1.6c.1.2.1.5-.1.7l-.5.6a6.4 6.4 0 0 0 2.9 2.9l.6-.5c.2-.2.5-.2.7-.1l1.6.7c.3.1.4.3.4.5v.6c0 .3 0 .6-.4.8-.6.4-1.8.6-3.7-.3-1.9-.9-3.6-2.6-4.5-4.5-.9-1.9-.7-3.1-.3-3.7z" fill="#fff" stroke="none"/></svg>',
    ),
    (
        "X",
        "https://x.com",
        "linear-gradient(135deg, #1f242c, #090b0f)",
        '<svg viewBox="0 0 24 24" fill="#fff"><path d="M18.2 3h3l-6.6 7.5L22.3 21h-6l-4.7-6.2L6.2 21h-3l7-8L2 3h6.2l4.3 5.7L18.2 3zm-1 16h1.7L7.1 4.9H5.3L17.2 19z"/></svg>',
    ),
    (
        "Stack Overflow",
        "https://stackoverflow.com",
        "linear-gradient(135deg, #f48024, #d9640c)",
        '<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2"><path d="M5 14v5h14v-5"/><line x1="8" y1="16" x2="16" y2="16"/><line x1="8.4" y1="12.6" x2="16.2" y2="14"/><line x1="9.6" y1="9.3" x2="17" y2="12.2"/><line x1="12" y1="6" x2="18.2" y2="10.4"/></svg>',
    ),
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

    tiles: list[str] = []
    for title, url, bg, svg in _DEFAULT_FAVORITES:
        tiles.append(
            f'<a class="fav-tile" style="background:{bg};" href="{url}" '
            f'title="{title}">{svg}</a>'
        )
    if bookmarks:
        palette = (
            "linear-gradient(135deg,#2563eb,#1d4ed8)",
            "linear-gradient(135deg,#7c3aed,#5b21b6)",
            "linear-gradient(135deg,#059669,#047857)",
            "linear-gradient(135deg,#db2777,#be185d)",
        )
        for i, bm in enumerate(bookmarks[:4]):
            letter = (bm.title.strip()[:2] or "★").upper()
            bg = palette[i % len(palette)]
            tiles.append(
                f'<a class="fav-tile" style="background:{bg};" href="{html.escape(bm.url)}" '
                f'title="{html.escape(bm.title)}">{html.escape(letter)}</a>'
            )

    pending_count = sum(1 for t in todos if not t.get("done"))
    todo_rows: list[str] = []
    for idx, task in enumerate(todos):
        text = html.escape(str(task.get("text", "")))
        done = bool(task.get("done"))
        cls = "todo-item done" if done else "todo-item"
        mark = "☑" if done else "☐"
        todo_rows.append(
            f'<li class="{cls}" data-done="{"1" if done else "0"}">'
            f'<a class="task-link" href="lfr://todo?action=toggle&idx={idx}">{mark} {text}</a>'
            f'<a class="todo-del" href="lfr://todo?action=del&idx={idx}" title="Remove">×</a>'
            f"</li>"
        )
    todo_list_html = (
        "".join(todo_rows)
        if todo_rows
        else '<li class="todo-item" style="opacity:0.75;">Inbox zero — add a task below</li>'
    )

    if recent_items:
        recent_links: list[str] = []
        for item in recent_items:
            host = (urlparse(item.url).hostname or "").lower()
            fav_src = f"https://www.google.com/s2/favicons?domain={quote_plus(host)}&sz=32"
            recent_links.append(
                f'<a class="recent-link" href="{html.escape(item.url)}" title="{html.escape(item.url)}">'
                f'<img class="recent-fav" src="{fav_src}" onerror="this.style.display=\'none\'" alt="" />'
                f'<span>{html.escape(item.title or host or item.url)}</span></a>'
            )
        recent_html = '<div class="recent-list">' + "".join(recent_links) + "</div>"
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
        <button type="button" class="pill-btn active" onclick="filterTodos('all', this)">All {len(todos)}</button>
        <button type="button" class="pill-btn" onclick="filterTodos('inbox', this)">Inbox {pending_count}</button>
      </div>
      <ul class="todo-list" id="todo-list">{todo_list_html}</ul>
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
      <div class="bottom-right-row">
        <section class="glass shield-telemetry-pill">
          <div class="shield-pill-title">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="#7ee787" stroke-width="2.2"><path d="M12 2L4 5.5v6c0 5.1 3.4 9.8 8 11.4 4.6-1.6 8-6.3 8-11.4v-6L12 2z"/></svg>
            <span>LFR Shield</span>
          </div>
          <div class="shield-pill-metrics">{blocked:,} Blocked</div>
          <div class="shield-pill-sub">{mb_saved:.2f} MB saved &bull; {rule_count:,} rules</div>
        </section>

        <section class="glass date-card">
          <div class="date-day">{day_name}</div>
          <div class="date-num">{day_num}</div>
          <div class="date-month">{month_name}</div>
        </section>
      </div>
      <a class="wp-btn" href="lfr://pick-wallpaper" title="Choose custom background wallpaper">
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>
        <span>Change Wallpaper</span>
      </a>
    </div>
  </div>

  <script>
    function filterTodos(mode, btn) {{
      document.querySelectorAll('.pill-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      document.querySelectorAll('#todo-list .todo-item').forEach(li => {{
        if (!li.hasAttribute('data-done')) return;
        li.style.display = (mode === 'inbox' && li.getAttribute('data-done') === '1') ? 'none' : 'flex';
      }});
    }}
  </script>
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
