"""SearXNG API client and !gh / !so / !yt bang shortcut router."""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import quote_plus

import requests

from lfr.privacy.filter_lists import CompiledFilterEngine
from lfr.search.domain_scorer import DomainPrivacyScore, score_result_domain

BANG_TARGETS: dict[str, tuple[str, str]] = {
    "!gh": ("GitHub", "https://github.com/search?q={query}&type=repositories"),
    "!so": ("Stack Overflow", "https://stackoverflow.com/search?q={query}"),
    "!yt": ("YouTube", "https://www.youtube.com/results?search_query={query}"),
}


@dataclass(frozen=True, slots=True)
class BangResolution:
    bang: str
    label: str
    query: str
    target_url: str


@dataclass(frozen=True, slots=True)
class SearchResultItem:
    title: str
    url: str
    snippet: str
    engine: str
    privacy: DomainPrivacyScore


@dataclass(slots=True)
class SearchResponse:
    query: str
    results: list[SearchResultItem] = field(default_factory=list)
    backend_online: bool = True
    error_message: str = ""


def resolve_bang(raw_input: str) -> BangResolution | None:
    """Resolve !gh, !so, or !yt bang prefixes into direct search URLs."""
    text = raw_input.strip()
    if not text.startswith("!"):
        return None
    parts = text.split(maxsplit=1)
    bang = parts[0].lower()
    if bang not in BANG_TARGETS:
        return None
    label, template = BANG_TARGETS[bang]
    query = parts[1].strip() if len(parts) > 1 else ""
    if not query:
        base_urls = {
            "!gh": "https://github.com",
            "!so": "https://stackoverflow.com",
            "!yt": "https://www.youtube.com",
        }
        return BangResolution(bang=bang, label=label, query="", target_url=base_urls[bang])
    return BangResolution(
        bang=bang,
        label=label,
        query=query,
        target_url=template.format(query=quote_plus(query)),
    )


class SearXNGClient:
    """Queries local SearXNG JSON API at http://localhost:8080/search."""

    def __init__(self, base_url: str = "http://localhost:8080") -> None:
        self.base_url = base_url.rstrip("/")

    def search(
        self,
        query: str,
        filter_engine: CompiledFilterEngine | None = None,
        timeout: float = 6.0,
        limit: int = 20,
    ) -> SearchResponse:
        clean_query = query.strip()
        if not clean_query:
            return SearchResponse(query="", results=[], backend_online=True)

        try:
            resp = requests.get(
                f"{self.base_url}/search",
                params={"q": clean_query, "format": "json"},
                headers={"Accept": "application/json"},
                timeout=timeout,
            )
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:  # noqa: BLE001
            return SearchResponse(
                query=clean_query,
                results=[],
                backend_online=False,
                error_message=str(exc),
            )

        items: list[SearchResultItem] = []
        for entry in (payload.get("results") or [])[:limit]:
            url = str(entry.get("url") or "").strip()
            if not url:
                continue
            title = str(entry.get("title") or url).strip()
            snippet = str(entry.get("content") or "").strip()
            engines = entry.get("engines") or [entry.get("engine") or "searxng"]
            engine_label = ", ".join(str(e) for e in engines if e) or "searxng"
            privacy = score_result_domain(url, filter_engine)
            items.append(
                SearchResultItem(
                    title=title,
                    url=url,
                    snippet=snippet,
                    engine=engine_label,
                    privacy=privacy,
                )
            )
        return SearchResponse(query=clean_query, results=items, backend_online=True)
