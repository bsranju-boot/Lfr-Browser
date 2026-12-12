"""QWebEngineUrlRequestInterceptor for ad/tracker blocking, param stripping, HTTPS upgrades & Lite Mode."""

from __future__ import annotations

import ipaddress
import time
from dataclasses import dataclass
from threading import Lock
from typing import Callable
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtWebEngineCore import QWebEngineUrlRequestInfo, QWebEngineUrlRequestInterceptor

from lfr.privacy.filter_lists import CompiledFilterEngine

TRACKING_PARAMS: frozenset[str] = frozenset(
    {
        "fbclid",
        "gclid",
        "dclid",
        "gbraid",
        "wbraid",
        "msclkid",
        "twclid",
        "igshid",
        "mc_cid",
        "mc_eid",
        "oly_anon_id",
        "oly_enc_id",
        "vero_id",
        "_hsenc",
        "_hsmi",
        "mkt_tok",
        "yclid",
    }
)

# Estimated average payload bytes saved per blocked resource type.
ESTIMATED_BYTES_BY_RESOURCE: dict[str, int] = {
    "script": 48 * 1024,
    "image": 72 * 1024,
    "stylesheet": 22 * 1024,
    "font": 90 * 1024,
    "subframe": 40 * 1024,
    "xhr": 28 * 1024,
    "media": 180 * 1024,
    "ping": 4 * 1024,
    "other": 18 * 1024,
}


@dataclass(frozen=True, slots=True)
class WaterfallEvent:
    timestamp: float
    url: str
    domain: str
    first_party_domain: str
    resource_type: str
    action: str  # "blocked", "upgraded", "stripped", "lite_blocked", "allowed"
    rule: str
    bytes_saved: int


def is_local_or_private_host(hostname: str) -> bool:
    """Return True for localhost, .local, or RFC1918/loopback IPs that must stay HTTP."""
    host = hostname.strip().lower().strip("[]")
    if not host or host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_loopback or ip.is_private or ip.is_link_local
    except ValueError:
        return False


def strip_tracking_params(url: str) -> tuple[str, list[str]]:
    """Strip utm_*, fbclid, gclid, and common tracking query parameters.

    Returns:
        (cleaned_url, list_of_stripped_param_names)
    """
    parsed = urlparse(url)
    if not parsed.query:
        return url, []

    kept: list[tuple[str, str]] = []
    removed: list[str] = []
    for key, value in parse_qsl(parsed.query, keep_blank_values=True):
        lower = key.lower()
        if lower.startswith("utm_") or lower in TRACKING_PARAMS:
            removed.append(key)
        else:
            kept.append((key, value))

    if not removed:
        return url, []

    new_query = urlencode(kept, doseq=True)
    cleaned = urlunparse(
        (parsed.scheme, parsed.netloc, parsed.path, parsed.params, new_query, parsed.fragment)
    )
    return cleaned, removed


def upgrade_http_to_https(url: str) -> tuple[str, bool]:
    """Upgrade eligible http:// URLs to https://, skipping localhost/LAN addresses."""
    parsed = urlparse(url)
    if parsed.scheme.lower() != "http":
        return url, False
    host = parsed.hostname or ""
    if is_local_or_private_host(host):
        return url, False
    upgraded = urlunparse(
        ("https", parsed.netloc, parsed.path, parsed.params, parsed.query, parsed.fragment)
    )
    return upgraded, True


def _map_resource_type(rtype: QWebEngineUrlRequestInfo.ResourceType) -> str:
    RT = QWebEngineUrlRequestInfo.ResourceType
    mapping = {
        RT.ResourceTypeMainFrame: "main_frame",
        RT.ResourceTypeSubFrame: "subframe",
        RT.ResourceTypeStylesheet: "stylesheet",
        RT.ResourceTypeScript: "script",
        RT.ResourceTypeImage: "image",
        RT.ResourceTypeFontResource: "font",
        RT.ResourceTypeSubResource: "other",
        RT.ResourceTypeObject: "other",
        RT.ResourceTypeMedia: "media",
        RT.ResourceTypeWorker: "script",
        RT.ResourceTypeSharedWorker: "script",
        RT.ResourceTypePrefetch: "other",
        RT.ResourceTypeFavicon: "image",
        RT.ResourceTypeXhr: "xhr",
        RT.ResourceTypePing: "ping",
        RT.ResourceTypeServiceWorker: "script",
        RT.ResourceTypeCspReport: "ping",
        RT.ResourceTypePluginResource: "other",
    }
    return mapping.get(rtype, "other")


class PrivacySignalBus(QObject):
    """Qt signal emitter decoupled from QWebEngineUrlRequestInterceptor for clean threading."""

    event_recorded = Signal(object)  # WaterfallEvent


class ShieldRequestInterceptor(QWebEngineUrlRequestInterceptor):
    """Intercepts QtWebEngine requests to enforce blocking, param stripping, HTTPS & Lite Mode."""

    def __init__(
        self,
        filter_engine_provider: Callable[[], CompiledFilterEngine],
        signal_bus: PrivacySignalBus | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._get_engine = filter_engine_provider
        self.signal_bus = signal_bus or PrivacySignalBus(self)
        self._lock = Lock()
        self.shields_enabled: bool = True
        self.lite_mode: bool = False
        self.https_upgrade_enabled: bool = True
        self.disabled_hosts: set[str] = set()
        self.session_blocked_count: int = 0
        self.session_bytes_saved: int = 0
        self.session_params_stripped: int = 0
        self.session_https_upgrades: int = 0
        self.blocked_by_domain: dict[str, int] = {}

    def set_host_shield(self, host: str, enabled: bool) -> None:
        clean = host.lower().strip()
        with self._lock:
            if enabled:
                self.disabled_hosts.discard(clean)
            else:
                self.disabled_hosts.add(clean)

    def is_host_shield_enabled(self, host: str) -> bool:
        with self._lock:
            return self.shields_enabled and host.lower().strip() not in self.disabled_hosts

    def _emit_event(
        self,
        url: str,
        domain: str,
        first_party_domain: str,
        resource_type: str,
        action: str,
        rule: str,
        bytes_saved: int = 0,
    ) -> None:
        event = WaterfallEvent(
            timestamp=time.time(),
            url=url,
            domain=domain,
            first_party_domain=first_party_domain,
            resource_type=resource_type,
            action=action,
            rule=rule,
            bytes_saved=bytes_saved,
        )
        self.signal_bus.event_recorded.emit(event)

    def interceptRequest(self, info: QWebEngineUrlRequestInfo) -> None:  # noqa: N802
        url_str = info.requestUrl().toString()
        if not url_str or url_str.startswith(("lfr://", "data:", "blob:", "about:", "chrome:")):
            return

        parsed = urlparse(url_str)
        req_host = (parsed.hostname or "").lower()
        first_party_url = info.firstPartyUrl().toString()
        first_party_host = (urlparse(first_party_url).hostname or req_host).lower()
        rtype = _map_resource_type(info.resourceType())

        if not self.is_host_shield_enabled(first_party_host):
            self._emit_event(url_str, req_host, first_party_host, rtype, "allowed", "shield-off")
            return

        # 1. Lite Mode: block heavy web fonts and media streams before network fetch.
        if self.lite_mode and rtype == "font":
            saved = ESTIMATED_BYTES_BY_RESOURCE["font"]
            self._record_block(req_host, saved)
            self._emit_event(
                url_str, req_host, first_party_host, rtype, "lite_blocked", "lite:block-fonts", saved
            )
            info.block(True)
            return

        # 2. EasyList / EasyPrivacy / Cookie-Banner network rule matching (never block main_frame).
        third_party = bool(first_party_host and req_host and first_party_host != req_host)
        if rtype != "main_frame":
            engine = self._get_engine()
            adblock_opt = "xmlhttprequest" if rtype == "xhr" else rtype
            blocked, matched_rule = engine.match_url(
                url_str, third_party=third_party, resource_type=adblock_opt
            )
            if blocked:
                saved = ESTIMATED_BYTES_BY_RESOURCE.get(rtype, ESTIMATED_BYTES_BY_RESOURCE["other"])
                self._record_block(req_host, saved)
                self._emit_event(
                    url_str,
                    req_host,
                    first_party_host,
                    rtype,
                    "blocked",
                    matched_rule or "filter-rule",
                    saved,
                )
                info.block(True)
                return

        # 3. Strip utm_*, fbclid, gclid & upgrade http:// -> https:// in a single redirect if needed.
        working_url = url_str
        redirected_reasons: list[str] = []

        cleaned_url, stripped = strip_tracking_params(working_url)
        if stripped:
            working_url = cleaned_url
            redirected_reasons.append(f"params:{','.join(stripped)}")
            with self._lock:
                self.session_params_stripped += len(stripped)

        if self.https_upgrade_enabled:
            upgraded_url, did_upgrade = upgrade_http_to_https(working_url)
            if did_upgrade:
                working_url = upgraded_url
                redirected_reasons.append("https-upgrade")
                with self._lock:
                    self.session_https_upgrades += 1

        if working_url != url_str:
            action = "stripped" if stripped and "https-upgrade" not in redirected_reasons else "upgraded"
            self._emit_event(
                working_url,
                req_host,
                first_party_host,
                rtype,
                action,
                "+".join(redirected_reasons),
            )
            info.redirect(QUrl(working_url))
            return

        self._emit_event(url_str, req_host, first_party_host, rtype, "allowed", "-")

    def _record_block(self, domain: str, bytes_saved: int) -> None:
        with self._lock:
            self.session_blocked_count += 1
            self.session_bytes_saved += bytes_saved
            if domain:
                self.blocked_by_domain[domain] = self.blocked_by_domain.get(domain, 0) + 1

    def get_snapshot_stats(self) -> dict[str, object]:
        with self._lock:
            top_domains = sorted(
                self.blocked_by_domain.items(), key=lambda kv: kv[1], reverse=True
            )[:10]
            return {
                "blocked_count": self.session_blocked_count,
                "bytes_saved": self.session_bytes_saved,
                "mb_saved": round(self.session_bytes_saved / (1024 * 1024), 2),
                "params_stripped": self.session_params_stripped,
                "https_upgrades": self.session_https_upgrades,
                "top_domains": top_domains,
            }
