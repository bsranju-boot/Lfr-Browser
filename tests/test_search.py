"""Tests for SearXNG client, !gh / !so / !yt bang routing, and privacy domain scoring."""

from __future__ import annotations

from unittest.mock import Mock, patch

from lfr.privacy.filter_lists import compile_filter_lines
from lfr.search.domain_scorer import score_result_domain
from lfr.search.searxng_client import SearXNGClient, resolve_bang
from lfr.ui.navbar import normalize_omnibox_input


def test_resolve_bangs() -> None:
    gh = resolve_bang("!gh pyside6 browser")
    assert gh is not None
    assert gh.bang == "!gh"
    assert gh.target_url == "https://github.com/search?q=pyside6+browser&type=repositories"

    so = resolve_bang("!so qwebengineurlrequestinterceptor")
    assert so is not None
    assert so.target_url == "https://stackoverflow.com/search?q=qwebengineurlrequestinterceptor"

    yt = resolve_bang("!yt qt6 tutorial")
    assert yt is not None
    assert yt.target_url == "https://www.youtube.com/results?search_query=qt6+tutorial"

    assert resolve_bang("regular search") is None


def test_normalize_omnibox_input() -> None:
    assert normalize_omnibox_input("!gh lfr") == "https://github.com/search?q=lfr&type=repositories"
    assert normalize_omnibox_input("localhost:8080") == "http://localhost:8080"
    assert normalize_omnibox_input("example.org") == "https://example.org"
    assert normalize_omnibox_input("privacy browser architecture") == "lfr://search?q=privacy+browser+architecture"


def test_domain_scorer_and_searxng_client() -> None:
    engine = compile_filter_lines({"easyprivacy.txt": ["||badtracker.io^"]})
    assert score_result_domain("https://badtracker.io/blog", engine).grade == "C"
    assert score_result_domain("https://docs.python.org/", engine).grade == "A"

    mock_resp = Mock()
    mock_resp.raise_for_status = Mock()
    mock_resp.json.return_value = {
        "results": [
            {
                "title": "Python Docs",
                "url": "https://docs.python.org/3/",
                "content": "Official Python documentation",
                "engines": ["duckduckgo"],
            },
            {
                "title": "Tracker Heavy",
                "url": "https://badtracker.io/post",
                "content": "Analytics post",
                "engines": ["wikipedia"],
            },
        ]
    }
    with patch("lfr.search.searxng_client.requests.get", return_value=mock_resp) as mock_get:
        client = SearXNGClient("http://localhost:8080")
        res = client.search("python", filter_engine=engine)
        mock_get.assert_called_once()
        assert res.backend_online is True
        assert len(res.results) == 2
        assert res.results[0].privacy.grade == "A"
        assert res.results[1].privacy.grade == "C"
