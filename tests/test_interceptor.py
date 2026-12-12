"""Tests for privacy filter lists, URL parameter stripping, HTTPS upgrades & interceptor."""

from __future__ import annotations

from lfr.privacy.filter_lists import BUILTIN_FALLBACK_RULES, compile_filter_lines
from lfr.privacy.interceptor import (
    is_local_or_private_host,
    strip_tracking_params,
    upgrade_http_to_https,
)


def test_strip_tracking_params_removes_utm_fbclid_gclid() -> None:
    url = "https://example.com/article?id=42&utm_source=twitter&utm_medium=social&fbclid=abc123&gclid=xyz&keep=1"
    cleaned, removed = strip_tracking_params(url)
    assert removed == ["utm_source", "utm_medium", "fbclid", "gclid"]
    assert cleaned == "https://example.com/article?id=42&keep=1"


def test_strip_tracking_params_noop_when_clean() -> None:
    url = "https://example.com/search?q=pyside6"
    cleaned, removed = strip_tracking_params(url)
    assert cleaned == url
    assert removed == []


def test_upgrade_http_to_https_skips_localhost_and_lan() -> None:
    assert upgrade_http_to_https("http://example.com/path?a=1") == (
        "https://example.com/path?a=1",
        True,
    )
    assert upgrade_http_to_https("http://localhost:8080/search?q=test") == (
        "http://localhost:8080/search?q=test",
        False,
    )
    assert upgrade_http_to_https("http://127.0.0.1:8080/") == (
        "http://127.0.0.1:8080/",
        False,
    )
    assert upgrade_http_to_https("http://192.168.1.10/admin") == (
        "http://192.168.1.10/admin",
        False,
    )
    assert is_local_or_private_host("localhost")
    assert not is_local_or_private_host("github.com")


def test_compiled_filter_engine_blocks_ads_trackers_and_builds_cosmetic_css() -> None:
    engine = compile_filter_lines(
        {
            "builtin": BUILTIN_FALLBACK_RULES,
            "easyprivacy.txt": ["||telemetry.example.org^", "||tracker.adnet.com^$third-party"],
        }
    )
    blocked, rule = engine.match_url("https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js", third_party=True)
    assert blocked is True
    assert rule == "||googlesyndication.com^"

    blocked_tp, _ = engine.match_url("https://sub.tracker.adnet.com/pixel.gif", third_party=True)
    assert blocked_tp is True

    allowed_fp, _ = engine.match_url("https://sub.tracker.adnet.com/pixel.gif", third_party=False)
    assert allowed_fp is False

    allowed_clean, _ = engine.match_url("https://docs.python.org/3/", third_party=False)
    assert allowed_clean is False

    assert engine.is_privacy_flagged_domain("sub.telemetry.example.org") is True
    css = engine.build_cosmetic_css()
    assert ".cookie-banner" in css
    assert "display: none !important" in css
