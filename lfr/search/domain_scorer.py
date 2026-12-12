"""Scores search result domains against EasyPrivacy & EasyList tracker rules."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse

from lfr.privacy.filter_lists import CompiledFilterEngine

# Well-known tracker-heavy / ad-heavy host hints for richer domain scoring when full lists aren't cached yet.
KNOWN_TRACKER_DOMAINS: frozenset[str] = frozenset(
    {
        "doubleclick.net",
        "google-analytics.com",
        "googletagmanager.com",
        "facebook.com",
        "instagram.com",
        "tiktok.com",
        "taboola.com",
        "outbrain.com",
        "criteo.com",
        "forbes.com",
        "fandom.com",
    }
)


@dataclass(frozen=True, slots=True)
class DomainPrivacyScore:
    domain: str
    grade: str  # "A", "B", "C"
    label: str
    is_tracker_domain: bool


def score_result_domain(url: str, engine: CompiledFilterEngine | None) -> DomainPrivacyScore:
    """Score a search result URL's domain against EasyPrivacy rules."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]

    if not host:
        return DomainPrivacyScore(domain="", grade="B", label="Unknown", is_tracker_domain=False)

    flagged_by_list = engine.is_privacy_flagged_domain(host) if engine else False
    flagged_known = any(
        host == dom or host.endswith("." + dom) for dom in KNOWN_TRACKER_DOMAINS
    )

    if flagged_by_list:
        return DomainPrivacyScore(
            domain=host,
            grade="C",
            label="EasyPrivacy Flagged",
            is_tracker_domain=True,
        )
    if flagged_known:
        return DomainPrivacyScore(
            domain=host,
            grade="B",
            label="Known Telemetry Ecosystem",
            is_tracker_domain=False,
        )
    if parsed.scheme == "https":
        return DomainPrivacyScore(
            domain=host,
            grade="A",
            label="Clean / HTTPS",
            is_tracker_domain=False,
        )
    return DomainPrivacyScore(
        domain=host,
        grade="B",
        label="HTTP (Upgraded)",
        is_tracker_domain=False,
    )
