"""Dark HTML/CSS New-Tab and SearXNG Results UI served over the custom lfr:// scheme."""

from __future__ import annotations

import html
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


_DARK_BASE_CSS = """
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
.wrap { max-width: 920px; margin: 0 auto; padding: 36px 24px 64px; }
.hero { text-align: center; padding-top: 48px; }
.logo {
  font-size: 52px; font-weight: 800; letter-spacing: 6px;
  background: linear-gradient(135deg, #58a6ff, #3fb950);
  -webkit-background-clip: text; -webkit-text-fill-color: transparent;
  margin-bottom: 8px;
}
.subtitle { color: var(--muted); font-size: 14px; margin-bottom: 28px; }
.search-form {
  display: flex; gap: 10px; max-width: 720px; margin: 0 auto 18px;
}
.search-input {
  flex: 1; padding: 14px 18px; border-radius: 12px;
  border: 1px solid var(--border); background: var(--surface);
  color: var(--text); font-size: 15px; outline: none;
}
.search-input:focus { border-color: var(--accent); box-shadow: 0 0 0 3px rgba(88,166,255,0.18); }
.search-btn {
  padding: 0 22px; border-radius: 12px; border: none; cursor: pointer;
  background: var(--accent); color: #081018; font-weight: 700; font-size: 14px;
}
.chips { display: flex; justify-content: center; gap: 8px; flex-wrap: wrap; margin-bottom: 28px; }
.chip {
  padding: 5px 12px; border-radius: 999px; font-size: 12px;
  background: var(--surface-2); border: 1px solid var(--border); color: var(--muted);
  cursor: pointer;
}
.chip:hover { color: var(--text); border-color: var(--accent); }
.stats-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: 14px; margin: 28px 0;
}
.stat-card {
  background: var(--surface); border: 1px solid var(--border);
  border-radius: 12px; padding: 16px;
}
.stat-val { font-size: 24px; font-weight: 700; color: var(--text); }
.stat-lbl { font-size: 12px; color: var(--muted); margin-top: 4px; }
.bookmarks { margin-top: 28px; }
.section-title { font-size: 13px; text-transform: uppercase; letter-spacing: 1px; color: var(--muted); margin-bottom: 12px; }
.bm-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 10px; }
.bm-card {
  display: block; padding: 12px 14px; border-radius: 10px;
  background: var(--surface); border: 1px solid var(--border);
  color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.bm-card:hover { border-color: var(--accent); text-decoration: none; }
.bm-url { display: block; font-size: 11px; color: var(--muted); margin-top: 3px; overflow: hidden; text-overflow: ellipsis; }
.topbar { display: flex; align-items: center; gap: 14px; margin-bottom: 22px; }
.topbar-logo { font-weight: 800; font-size: 20px; letter-spacing: 3px; color: var(--accent); }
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


def render_newtab_html(
    stats: dict[str, object],
    rule_count: int,
    db: BrowserDatabase,
) -> str:
    blocked = int(stats.get("blocked_count", 0))
    mb_saved = float(stats.get("mb_saved", 0.0))
    params_stripped = int(stats.get("params_stripped", 0))
    https_upgrades = int(stats.get("https_upgrades", 0))

    bookmarks = [] if db.is_closed else db.list_bookmarks()[:8]
    if bookmarks:
        bm_cards = "\n".join(
            f'<a class="bm-card" href="{html.escape(b.url)}">'
            f'<div>{html.escape(b.title)}</div>'
            f'<span class="bm-url">{html.escape(b.url)}</span></a>'
            for b in bookmarks
        )
    else:
        defaults = [
            ("GitHub", "https://github.com"),
            ("DuckDuckGo", "https://duckduckgo.com"),
            ("Stack Overflow", "https://stackoverflow.com"),
            ("Wikipedia", "https://en.wikipedia.org"),
        ]
        bm_cards = "\n".join(
            f'<a class="bm-card" href="{url}"><div>{title}</div>'
            f'<span class="bm-url">{url}</span></a>'
            for title, url in defaults
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>LFR — New Tab</title>
<style>{_DARK_BASE_CSS}</style>
</head>
<body>
  <div class="wrap">
    <div class="hero">
      <div class="logo">LFR</div>
      <div class="subtitle">Brave-Style Privacy Shield &bull; Self-Hosted SearXNG &bull; {rule_count:,} Active Rules</div>
      <form class="search-form" onsubmit="event.preventDefault(); const q=document.getElementById('q').value.trim(); if(q) location.href='lfr://search?q='+encodeURIComponent(q);">
        <input id="q" class="search-input" type="text" placeholder="Search privately with SearXNG or use !gh, !so, !yt..." autofocus />
        <button class="search-btn" type="submit">Search</button>
      </form>
      <div class="chips">
        <span class="chip" onclick="const i=document.getElementById('q'); i.value='!gh '; i.focus();">!gh GitHub</span>
        <span class="chip" onclick="const i=document.getElementById('q'); i.value='!so '; i.focus();">!so StackOverflow</span>
        <span class="chip" onclick="const i=document.getElementById('q'); i.value='!yt '; i.focus();">!yt YouTube</span>
      </div>
    </div>

    <div class="stats-grid">
      <div class="stat-card"><div class="stat-val">{blocked:,}</div><div class="stat-lbl">Trackers &amp; Ads Blocked</div></div>
      <div class="stat-card"><div class="stat-val">{mb_saved:.2f} MB</div><div class="stat-lbl">Bandwidth Saved</div></div>
      <div class="stat-card"><div class="stat-val">{params_stripped:,}</div><div class="stat-lbl">Tracking Params Stripped</div></div>
      <div class="stat-card"><div class="stat-val">{https_upgrades:,}</div><div class="stat-lbl">HTTPS Upgrades</div></div>
    </div>

    <div class="bookmarks">
      <div class="section-title">Quick Access</div>
      <div class="bm-grid">{bm_cards}</div>
    </div>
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
<style>{_DARK_BASE_CSS}</style>
</head>
<body>
  <div class="wrap">
    <div class="topbar">
      <a class="topbar-logo" href="lfr://newtab">LFR</a>
      <form class="search-form" style="margin:0;flex:1;" onsubmit="event.preventDefault(); const q=document.getElementById('q').value.trim(); if(q) location.href='lfr://search?q='+encodeURIComponent(q);">
        <input id="q" class="search-input" type="text" value="{safe_query}" />
        <button class="search-btn" type="submit">Search</button>
      </form>
    </div>
    {body_html}
  </div>
</body>
</html>"""


class LfrUrlSchemeHandler(QWebEngineUrlSchemeHandler):
    """Serves lfr://newtab, lfr://search, and dispatches lfr://preview requests."""

    preview_requested = Signal(str, str)  # url, title
    external_redirect_requested = Signal(str)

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
            html_doc = render_search_results_html(response)
            self._reply_html(job, html_doc)
            return

        # Default: lfr://newtab
        engine = self._get_engine()
        html_doc = render_newtab_html(
            stats=self._get_stats(),
            rule_count=engine.rule_count,
            db=self._db,
        )
        self._reply_html(job, html_doc)

    def _reply_html(self, job: QWebEngineUrlRequestJob, html_doc: str) -> None:
        buf = QBuffer(job)
        buf.setData(html_doc.encode("utf-8"))
        buf.open(QIODevice.OpenModeFlag.ReadOnly)
        self._buffers.append(buf)
        job.destroyed.connect(lambda: self._buffers.remove(buf) if buf in self._buffers else None)
        job.reply(b"text/html; charset=utf-8", buf)
