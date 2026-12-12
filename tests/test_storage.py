"""Tests for SQLite history/bookmarks, crash recovery session store, and Markdown archiver."""

from __future__ import annotations

from pathlib import Path

from lfr.storage.archiver import archive_page_to_markdown, extract_readable_markdown
from lfr.storage.db import BrowserDatabase
from lfr.storage.session import SessionStore, TabSnapshot


def test_sqlite_history_bookmarks_and_metrics(tmp_path: Path) -> None:
    db = BrowserDatabase(tmp_path / "lfr.db")
    db.record_visit("https://example.com/docs", "Example Docs")
    db.record_visit("https://example.com/docs", "Example Docs Updated")
    entries = db.search_history("example")
    assert len(entries) == 1
    assert entries[0].visit_count == 2
    assert entries[0].title == "Example Docs Updated"

    db.add_bookmark("https://github.com", "GitHub", folder="Dev")
    assert db.is_bookmarked("https://github.com") is True
    assert len(db.list_bookmarks("GitHub")) == 1
    db.remove_bookmark("https://github.com")
    assert db.is_bookmarked("https://github.com") is False

    db.add_shield_metrics(blocked=5, bytes_saved=102400, params_stripped=2, https_upgrades=1)
    totals = db.get_shield_totals()
    assert totals["total_blocked"] == 5
    assert totals["total_bytes_saved"] == 102400
    db.close()


def test_session_crash_recovery(tmp_path: Path) -> None:
    db = BrowserDatabase(tmp_path / "lfr.db")
    store = SessionStore(db)
    store.mark_running()
    store.save_tabs(
        [
            TabSnapshot(
                primary_url="https://example.com",
                primary_title="Example",
                secondary_url="https://docs.python.org",
                container_id="work",
            )
        ],
        active_index=0,
    )
    # Simulate crash (did not call mark_clean_exit)
    assert store.had_unclean_exit() is True
    loaded = store.load_tabs()
    assert len(loaded) == 1
    assert loaded[0].secondary_url == "https://docs.python.org"
    assert loaded[0].container_id == "work"

    store.mark_clean_exit()
    assert store.had_unclean_exit() is False
    db.close()


def test_page_to_markdown_archiver(tmp_path: Path) -> None:
    sample_html = """
    <html><head><title>Privacy Engineering Notes</title></head>
    <body>
      <nav>Menu links here</nav>
      <article>
        <h1>Privacy Engineering Notes</h1>
        <p>Blocking third-party trackers and stripping utm_source parameters improves privacy.</p>
        <p>Self-hosted SearXNG avoids commercial search profiling.</p>
      </article>
      <script>console.log('ignored');</script>
    </body></html>
    """
    title, md = extract_readable_markdown(sample_html, url="https://example.org/privacy")
    assert "Privacy Engineering Notes" in title
    assert "url: https://example.org/privacy" in md
    assert "Blocking third-party trackers" in md
    assert "console.log" not in md

    out_file = archive_page_to_markdown(sample_html, "https://example.org/privacy", tmp_path / "archives")
    assert out_file.exists()
    assert out_file.suffix == ".md"
