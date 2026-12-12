"""EasyList, EasyPrivacy, and Cookie-Banner filter list loader & rule engine."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable
from urllib.parse import urlparse

import requests
from adblockparser import AdblockRules

logger = logging.getLogger(__name__)

FILTER_LIST_URLS: dict[str, str] = {
    "easylist.txt": "https://easylist.to/easylist/easylist.txt",
    "easyprivacy.txt": "https://easylist.to/easylist/easyprivacy.txt",
    "easylist-cookie.txt": "https://secure.fanboy.co.nz/fanboy-cookiemonster.txt",
}

# Instant baseline rules so blocking works immediately offline / before download completes.
BUILTIN_FALLBACK_RULES: tuple[str, ...] = (
    "||doubleclick.net^",
    "||googlesyndication.com^",
    "||googleadservices.com^",
    "||adservice.google.com^",
    "||google-analytics.com^",
    "||analytics.google.com^",
    "||googletagmanager.com^",
    "||googletagservices.com^",
    "||connect.facebook.net^",
    "||pixel.facebook.com^",
    "||ads.yahoo.com^",
    "||adsystem.com^",
    "||amazon-adsystem.com^",
    "||scorecardresearch.com^",
    "||quantserve.com^",
    "||taboola.com^",
    "||outbrain.com^",
    "||criteo.com^",
    "||criteo.net^",
    "||pubmatic.com^",
    "||rubiconproject.com^",
    "||openx.net^",
    "||adnxs.com^",
    "||casalemedia.com^",
    "||hotjar.com^",
    "||mixpanel.com^",
    "||segment.io^",
    "||segment.com^",
    "||amplitude.com^",
    "||fullstory.com^",
    "||mouseflow.com^",
    "||clarity.ms^",
    "||bat.bing.com^",
    "||ads.twitter.com^",
    "||analytics.twitter.com^",
    "||ads-api.twitter.com^",
    "||snap.licdn.com^",
    "||px.ads.linkedin.com^",
    "||analytics.tiktok.com^",
    "||sentry.io^",
    "||browser-intake-datadoghq.com^",
    "||newrelic.com^",
    "||nr-data.net^",
    "||cookielaw.org^",
    "||onetrust.com^",
    "||cookiebot.com^",
    "||trustarc.com^",
    "||consensu.org^",
    "##.ad-banner",
    "##.advertisement",
    "##.sponsored-content",
    "##.cookie-banner",
    "##.cookie-consent",
    "###onetrust-banner-sdk",
    "###CybotCookiebotDialog",
    "##[id*='cookie-consent']",
    "##[class*='cookie-banner']",
)

_PURE_DOMAIN_RULE_RE = re.compile(r"^\|\|([a-z0-9.-]+\.[a-z]{2,})\^?$", re.IGNORECASE)
_PURE_DOMAIN_THIRDPARTY_RE = re.compile(
    r"^\|\|([a-z0-9.-]+\.[a-z]{2,})\^\$third-party$", re.IGNORECASE
)

# Cap complex AdblockRules compilation so startup stays snappy on large lists.
_MAX_COMPLEX_RULES = 6000
_MAX_GLOBAL_COSMETIC_SELECTORS = 800


def _iter_host_suffixes(hostname: str) -> Iterable[str]:
    parts = hostname.lower().strip(".").split(".")
    for idx in range(len(parts) - 1):
        yield ".".join(parts[idx:])


@dataclass
class CompiledFilterEngine:
    """Hybrid domain-set + adblockparser rule matcher + cosmetic CSS selector store."""

    blocked_domains: set[str] = field(default_factory=set)
    third_party_domains: set[str] = field(default_factory=set)
    privacy_domains: set[str] = field(default_factory=set)
    exception_domains: set[str] = field(default_factory=set)
    complex_rules: AdblockRules | None = None
    global_cosmetic_selectors: list[str] = field(default_factory=list)
    domain_cosmetic_selectors: dict[str, list[str]] = field(default_factory=dict)
    rule_count: int = 0

    def match_url(
        self,
        url: str,
        third_party: bool = False,
        resource_type: str = "",
    ) -> tuple[bool, str | None]:
        """Return (is_blocked, matched_rule_label) for a request URL."""
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if not host:
            return False, None

        for suffix in _iter_host_suffixes(host):
            if suffix in self.exception_domains:
                return False, None

        for suffix in _iter_host_suffixes(host):
            if suffix in self.blocked_domains:
                return True, f"||{suffix}^"
            if third_party and suffix in self.third_party_domains:
                return True, f"||{suffix}^$third-party"

        if self.complex_rules is not None:
            options: dict[str, object] = {"third-party": third_party}
            if resource_type:
                options[resource_type] = True
            if self.complex_rules.should_block(url, options):
                return True, "adblockparser-rule"

        return False, None

    def is_privacy_flagged_domain(self, domain: str) -> bool:
        host = domain.lower().strip(".")
        if not host:
            return False
        return any(suffix in self.privacy_domains for suffix in _iter_host_suffixes(host))

    def build_cosmetic_css(self, page_host: str = "") -> str:
        """Build CSS stylesheet hiding ad slots and cookie consent banners."""
        selectors: list[str] = list(self.global_cosmetic_selectors)
        if page_host:
            for suffix in _iter_host_suffixes(page_host):
                selectors.extend(self.domain_cosmetic_selectors.get(suffix, ()))

        # Deduplicate while preserving order.
        seen: set[str] = set()
        unique: list[str] = []
        for sel in selectors:
            if sel and sel not in seen:
                seen.add(sel)
                unique.append(sel)

        if not unique:
            return ""
        # Batch selectors into groups of 100 to avoid oversized single CSS rules.
        chunks: list[str] = []
        for i in range(0, len(unique), 100):
            group = ", ".join(unique[i : i + 100])
            chunks.append(f"{group} {{ display: none !important; visibility: hidden !important; }}")
        return "\n".join(chunks)


def compile_filter_lines(
    lines_by_source: dict[str, Iterable[str]],
) -> CompiledFilterEngine:
    """Parse raw Adblock Plus filter lines into a fast CompiledFilterEngine."""
    engine = CompiledFilterEngine()
    complex_candidates: list[str] = []
    global_cosmetic_seen: set[str] = set()

    for source_name, lines in lines_by_source.items():
        is_privacy_source = "privacy" in source_name.lower() or source_name == "builtin"
        for raw_line in lines:
            line = raw_line.strip()
            if not line or line.startswith(("!", "[")):
                continue

            engine.rule_count += 1

            # Cosmetic rules: ##selector or domain.com##selector
            if "##" in line and "#@#" not in line and "#?#" not in line:
                domains_part, selector = line.split("##", 1)
                selector = selector.strip()
                if not selector or len(selector) > 160:
                    continue
                if not domains_part:
                    if (
                        len(engine.global_cosmetic_selectors) < _MAX_GLOBAL_COSMETIC_SELECTORS
                        and selector not in global_cosmetic_seen
                    ):
                        global_cosmetic_seen.add(selector)
                        engine.global_cosmetic_selectors.append(selector)
                else:
                    for dom in domains_part.split(","):
                        dom = dom.strip().lower()
                        if dom and not dom.startswith("~"):
                            bucket = engine.domain_cosmetic_selectors.setdefault(dom, [])
                            if len(bucket) < 120 and selector not in bucket:
                                bucket.append(selector)
                continue

            # Ignore extended/cosmetic exceptions
            if "#@#" in line or "#?#" in line or "#$#" in line:
                continue

            # Exception domains: @@||domain^
            if line.startswith("@@"):
                exc_match = _PURE_DOMAIN_RULE_RE.match(line[2:])
                if exc_match:
                    engine.exception_domains.add(exc_match.group(1).lower())
                continue

            # Fast path for pure domain rules: ||domain.com^
            dom_match = _PURE_DOMAIN_RULE_RE.match(line)
            if dom_match:
                dom = dom_match.group(1).lower()
                engine.blocked_domains.add(dom)
                if is_privacy_source:
                    engine.privacy_domains.add(dom)
                continue

            # Fast path for pure domain + $third-party rules
            tp_match = _PURE_DOMAIN_THIRDPARTY_RE.match(line)
            if tp_match:
                dom = tp_match.group(1).lower()
                engine.third_party_domains.add(dom)
                if is_privacy_source:
                    engine.privacy_domains.add(dom)
                continue

            # Collect remaining network rules for AdblockRules (bounded for performance)
            if len(complex_candidates) < _MAX_COMPLEX_RULES:
                complex_candidates.append(line)

    if complex_candidates:
        engine.complex_rules = AdblockRules(
            complex_candidates,
            supported_options=("third-party", "script", "image", "stylesheet", "xmlhttprequest"),
        )
    return engine


class FilterListManager:
    """Downloads, caches, and compiles EasyList, EasyPrivacy, and Cookie-Banner lists."""

    def __init__(self, cache_dir: Path) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.engine: CompiledFilterEngine = compile_filter_lines(
            {"builtin": BUILTIN_FALLBACK_RULES}
        )

    def load_cached_or_builtin(self) -> CompiledFilterEngine:
        """Load cached filter lists from disk merged with built-in baseline rules."""
        sources: dict[str, Iterable[str]] = {"builtin": BUILTIN_FALLBACK_RULES}
        for filename in FILTER_LIST_URLS:
            path = self.cache_dir / filename
            if path.exists():
                try:
                    sources[filename] = path.read_text(
                        encoding="utf-8", errors="ignore"
                    ).splitlines()
                except OSError as exc:
                    logger.warning("Failed reading cached filter list %s: %s", path, exc)
        self.engine = compile_filter_lines(sources)
        return self.engine

    def download_lists(self, timeout: float = 20.0) -> dict[str, bool]:
        """Download EasyList, EasyPrivacy, and Cookie-Banner lists to cache_dir."""
        results: dict[str, bool] = {}
        headers = {"User-Agent": "LFR-Browser/0.1 (Privacy Filter Updater)"}
        for filename, url in FILTER_LIST_URLS.items():
            target = self.cache_dir / filename
            try:
                resp = requests.get(url, headers=headers, timeout=timeout)
                resp.raise_for_status()
                target.write_text(resp.text, encoding="utf-8")
                results[filename] = True
            except Exception as exc:  # noqa: BLE001
                logger.warning("Failed downloading %s from %s: %s", filename, url, exc)
                results[filename] = False
        self.load_cached_or_builtin()
        return results

    def list_status(self) -> dict[str, dict[str, object]]:
        """Return local cache file metadata for UI display."""
        status: dict[str, dict[str, object]] = {}
        for filename in FILTER_LIST_URLS:
            path = self.cache_dir / filename
            status[filename] = {
                "cached": path.exists(),
                "size_kb": round(path.stat().st_size / 1024, 1) if path.exists() else 0.0,
            }
        return status
