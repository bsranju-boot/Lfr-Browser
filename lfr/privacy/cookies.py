"""Third-party cookie blocking via QWebEngineCookieStore."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6.QtWebEngineCore import QWebEngineCookieStore, QWebEngineProfile


@dataclass(slots=True)
class CookiePolicyState:
    block_third_party: bool = True
    blocked_cookie_attempts: int = 0


def attach_third_party_cookie_filter(
    profile: QWebEngineProfile,
    policy: CookiePolicyState,
    on_blocked: Callable[[str, str], None] | None = None,
) -> None:
    """Install QWebEngineCookieStore cookie filter that rejects third-party cookies."""
    store: QWebEngineCookieStore = profile.cookieStore()

    def _filter(request: QWebEngineCookieStore.FilterRequest) -> bool:
        if policy.block_third_party and request.thirdParty:
            policy.blocked_cookie_attempts += 1
            if on_blocked is not None:
                on_blocked(request.origin.host(), request.firstPartyUrl.host())
            return False
        return True

    # Keep reference on profile to prevent garbage collection of callback state.
    profile._lfr_cookie_policy = policy  # type: ignore[attr-defined]
    profile._lfr_cookie_filter = _filter  # type: ignore[attr-defined]
    store.setCookieFilter(_filter)
