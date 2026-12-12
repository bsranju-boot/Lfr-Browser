"""Isolated QWebEngineProfile tab containers (Default, Work, Shopping, Ephemeral)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject
from PySide6.QtWebEngineCore import QWebEngineProfile

from lfr.privacy.cookies import CookiePolicyState, attach_third_party_cookie_filter
from lfr.privacy.interceptor import ShieldRequestInterceptor


@dataclass(frozen=True, slots=True)
class ContainerSpec:
    id: str
    label: str
    accent_color: str
    ephemeral: bool = False


CONTAINERS: tuple[ContainerSpec, ...] = (
    ContainerSpec(id="default", label="Default", accent_color="#58a6ff", ephemeral=False),
    ContainerSpec(id="work", label="Work", accent_color="#3fb950", ephemeral=False),
    ContainerSpec(id="shopping", label="Shopping", accent_color="#d29922", ephemeral=False),
    ContainerSpec(id="ephemeral", label="Private Tab", accent_color="#bc8cff", ephemeral=True),
)


class ContainerRegistry(QObject):
    """Creates and manages isolated QWebEngineProfile instances per container."""

    def __init__(
        self,
        storage_root: Path,
        interceptor: ShieldRequestInterceptor,
        cookie_policy: CookiePolicyState,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.storage_root = Path(storage_root)
        self.storage_root.mkdir(parents=True, exist_ok=True)
        self._interceptor = interceptor
        self._cookie_policy = cookie_policy
        self._profiles: dict[str, QWebEngineProfile] = {}
        self._specs: dict[str, ContainerSpec] = {c.id: c for c in CONTAINERS}

    def get_spec(self, container_id: str) -> ContainerSpec:
        return self._specs.get(container_id, self._specs["default"])

    def get_profile(self, container_id: str = "default") -> QWebEngineProfile:
        spec = self.get_spec(container_id)
        if spec.id in self._profiles:
            return self._profiles[spec.id]

        if spec.ephemeral:
            # Off-the-record profile (no parent storage name -> purely in-memory).
            profile = QWebEngineProfile(self)
        else:
            profile_dir = self.storage_root / f"container_{spec.id}"
            profile_dir.mkdir(parents=True, exist_ok=True)
            profile = QWebEngineProfile(f"lfr_{spec.id}", self)
            profile.setPersistentStoragePath(str(profile_dir / "storage"))
            profile.setCachePath(str(profile_dir / "cache"))
            profile.setPersistentCookiesPolicy(
                QWebEngineProfile.PersistentCookiesPolicy.AllowPersistentCookies
            )

        profile.setHttpUserAgent(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )
        profile.setUrlRequestInterceptor(self._interceptor)
        attach_third_party_cookie_filter(profile, self._cookie_policy)
        self._profiles[spec.id] = profile
        return profile

    def all_profiles(self) -> list[QWebEngineProfile]:
        return list(self._profiles.values())
