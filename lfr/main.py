"""Application entry point for the LFR Privacy Browser."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from lfr import APP_NAME
from lfr.privacy.containers import ContainerRegistry
from lfr.privacy.cookies import CookiePolicyState
from lfr.privacy.filter_lists import FilterListManager
from lfr.privacy.interceptor import ShieldRequestInterceptor
from lfr.search.pages import LfrUrlSchemeHandler, register_lfr_url_scheme
from lfr.search.searxng_client import SearXNGClient
from lfr.storage.db import BrowserDatabase
from lfr.storage.session import SessionStore
from lfr.ui.main_window import MainWindow


def resolve_data_dir() -> Path:
    """Resolve persistent local data directory (workspace ./data in dev, LOCALAPPDATA when frozen)."""
    if getattr(sys, "frozen", False):
        base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "LFR"
    else:
        base = Path(__file__).resolve().parent.parent / "data"
    base.mkdir(parents=True, exist_ok=True)
    return base


def main(argv: list[str] | None = None) -> int:
    # Must register lfr:// before QApplication is created.
    register_lfr_url_scheme()

    app = QApplication(argv or sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("LFR")

    data_dir = resolve_data_dir()
    db = BrowserDatabase(data_dir / "lfr.db")
    session_store = SessionStore(db)

    filter_manager = FilterListManager(data_dir / "filters")
    filter_manager.load_cached_or_builtin()

    interceptor = ShieldRequestInterceptor(
        filter_engine_provider=lambda: filter_manager.engine
    )
    cookie_policy = CookiePolicyState(block_third_party=True)
    containers = ContainerRegistry(
        storage_root=data_dir / "profiles",
        interceptor=interceptor,
        cookie_policy=cookie_policy,
    )
    searxng = SearXNGClient(base_url=os.environ.get("LFR_SEARXNG_URL", "http://localhost:8080"))
    scheme_handler = LfrUrlSchemeHandler(
        searxng_client=searxng,
        filter_engine_provider=lambda: filter_manager.engine,
        stats_provider=interceptor.get_snapshot_stats,
        db=db,
    )

    window = MainWindow(
        data_dir=data_dir,
        db=db,
        session_store=session_store,
        filter_manager=filter_manager,
        interceptor=interceptor,
        cookie_policy=cookie_policy,
        container_registry=containers,
        scheme_handler=scheme_handler,
    )
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
