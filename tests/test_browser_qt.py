"""Qt/PySide6 integration tests for MainWindow, privacy shield, cookies, JS injection & UI."""

from __future__ import annotations

import http.server
import socketserver
import threading
from pathlib import Path

import pytest
from PySide6.QtCore import QEventLoop, QTimer, QUrl
from PySide6.QtWidgets import QApplication

from lfr.extensions.manager import ExtensionController
from lfr.privacy.containers import ContainerRegistry
from lfr.privacy.cookies import CookiePolicyState
from lfr.privacy.filter_lists import FilterListManager
from lfr.privacy.interceptor import ShieldRequestInterceptor
from lfr.search.pages import LfrUrlSchemeHandler, register_lfr_url_scheme
from lfr.search.searxng_client import SearXNGClient
from lfr.storage.db import BrowserDatabase
from lfr.storage.session import SessionStore
from lfr.ui.main_window import MainWindow


@pytest.fixture(scope="module")
def qt_app():
    register_lfr_url_scheme()
    app = QApplication.instance() or QApplication([])
    yield app


def _wait_for_load(view, timeout_ms: int = 8000) -> bool:
    loop = QEventLoop()
    loaded = {"ok": False}

    def _done(ok: bool) -> None:
        loaded["ok"] = ok
        loop.quit()

    view.loadFinished.connect(_done)
    QTimer.singleShot(timeout_ms, loop.quit)
    loop.exec()
    try:
        view.loadFinished.disconnect(_done)
    except RuntimeError:
        pass
    return loaded["ok"]


def _run_js_sync(page, script: str, timeout_ms: int = 3000):
    loop = QEventLoop()
    result_box: dict[str, object] = {"value": None}

    def _cb(val) -> None:
        result_box["value"] = val
        loop.quit()

    page.runJavaScript(script, _cb)
    QTimer.singleShot(timeout_ms, loop.quit)
    loop.exec()
    return result_box["value"]


def _start_test_http_servers():
    """Start two local servers on different ports to test first-party vs third-party cookies."""

    class FirstPartyHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            html = f"""<!DOCTYPE html>
            <html><head><title>Ad-Heavy Test Site</title></head>
            <body>
              <div id="banner" class="cookie-banner">Accept all cookies!</div>
              <article><h1>Main Article</h1><p>Clean readable body content.</p></article>
              <script src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js"></script>
              <script src="https://www.google-analytics.com/analytics.js"></script>
              <img src="https://googleads.g.doubleclick.net/pagead/viewthroughconversion/1/" />
              <img src="http://127.0.0.1:{tp_port}/set-3p-cookie" />
              <canvas id="c" width="16" height="16"></canvas>
            </body></html>"""
            body = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Set-Cookie", "fp_session=ok; Path=/")
            self.send_header("Connection", "close")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):  # noqa: A002
            pass

    class ThirdPartyHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            # 1x1 transparent GIF + third-party Set-Cookie header
            gif = b"GIF89a\x01\x00\x01\x00\x80\x00\x00\xff\xff\xff\x00\x00\x00!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
            self.send_response(200)
            self.send_header("Content-Type", "image/gif")
            self.send_header("Set-Cookie", "tp_tracker=evil123; Path=/")
            self.send_header("Connection", "close")
            self.send_header("Content-Length", str(len(gif)))
            self.end_headers()
            self.wfile.write(gif)

        def log_message(self, format, *args):  # noqa: A002
            pass

    tp_server = http.server.HTTPServer(("127.0.0.1", 0), ThirdPartyHandler)
    tp_server.timeout = 0.05
    tp_port = tp_server.server_address[1]
    fp_server = http.server.HTTPServer(("localhost", 0), FirstPartyHandler)
    fp_server.timeout = 0.05
    fp_port = fp_server.server_address[1]

    stop_event = threading.Event()

    def _serve(srv: http.server.HTTPServer) -> None:
        while not stop_event.is_set():
            srv.handle_request()

    t1 = threading.Thread(target=_serve, args=(tp_server,), daemon=True)
    t2 = threading.Thread(target=_serve, args=(fp_server,), daemon=True)
    t1.start()
    t2.start()

    def _cleanup() -> None:
        stop_event.set()
        t1.join(timeout=1.0)
        t2.join(timeout=1.0)
        tp_server.server_close()
        fp_server.server_close()

    return _cleanup, fp_port, tp_port


def test_mainwindow_privacy_shield_split_hibernation_and_extensions(qt_app, tmp_path: Path) -> None:
    db = BrowserDatabase(tmp_path / "lfr.db")
    session = SessionStore(db)
    fm = FilterListManager(tmp_path / "filters")
    fm.load_cached_or_builtin()
    interceptor = ShieldRequestInterceptor(lambda: fm.engine)
    cookie_policy = CookiePolicyState(block_third_party=True)
    containers = ContainerRegistry(tmp_path / "profiles", interceptor, cookie_policy)
    searxng = SearXNGClient("http://localhost:8080")
    scheme_handler = LfrUrlSchemeHandler(
        searxng_client=searxng,
        filter_engine_provider=lambda: fm.engine,
        stats_provider=interceptor.get_snapshot_stats,
        db=db,
    )

    win = MainWindow(
        data_dir=tmp_path,
        db=db,
        session_store=session,
        filter_manager=fm,
        interceptor=interceptor,
        cookie_policy=cookie_policy,
        container_registry=containers,
        scheme_handler=scheme_handler,
        auto_download_filters=False,
    )

    assert win._tabs.count() == 1
    pane = win._tabs.current_pane()
    assert pane is not None
    assert pane.is_split() is False

    # Load local ad-heavy / tracker-heavy page with utm_source param
    cleanup_servers, fp_port, _tp_port = _start_test_http_servers()
    try:
        view = pane.active_view()
        assert view is not None
        view.load(QUrl(f"http://localhost:{fp_port}/article?utm_source=ad&fbclid=bad&keep=1"))
        assert _wait_for_load(view) is True

        # Wait briefly for subresource blocks & cosmetic JS injection
        loop = QEventLoop()
        QTimer.singleShot(500, loop.quit)
        loop.exec()

        # Verify tracking params were stripped from final URL
        final_url = view.url().toString()
        assert "utm_source" not in final_url
        assert "fbclid" not in final_url
        assert "keep=1" in final_url

        # Verify ad & tracker domains were blocked
        stats = interceptor.get_snapshot_stats()
        assert int(stats["blocked_count"]) >= 3
        assert int(stats["bytes_saved"]) > 0

        # Verify third-party cookie from 127.0.0.1 was blocked while first-party localhost cookie worked
        assert cookie_policy.blocked_cookie_attempts >= 1

        # Verify DocumentCreation WebGL spoof + Canvas protection + cosmetic CSS hiding
        fp_protected = _run_js_sync(view.page(), "window.__lfrFpProtected === true")
        assert fp_protected is True
        banner_display = _run_js_sync(
            view.page(),
            "getComputedStyle(document.getElementById('banner')).display",
        )
        assert banner_display == "none"

        # Toggle waterfall inspector and confirm rows were recorded
        win._toggle_waterfall()
        assert win._waterfall.isHidden() is False
        assert win._waterfall._table.rowCount() >= 3

        # Verify DocumentCreation WebGL prototype patch is installed
        webgl_patched = _run_js_sync(
            view.page(),
            "typeof WebGLRenderingContext !== 'undefined' && WebGLRenderingContext.prototype.getParameter.toString().includes('LFR Privacy Virtual GPU')",
        )
        assert webgl_patched is True
    finally:
        cleanup_servers()

    # Toggle split-screen dual panes
    win._toggle_split_screen()
    assert pane.is_split() is True
    assert pane.secondary_view is not None

    # Open isolated container tab & hibernate previous inactive tab
    win._open_container_tab("work")
    assert win._tabs.count() == 2
    assert win._tabs.current_pane().container_spec.id == "work"

    hibernated = win._tabs.hibernate_idle_tabs(force_all_inactive=True)
    assert hibernated == 1
    assert pane.is_hibernated is True

    # Wake on switch
    win._tabs.setCurrentIndex(0)
    assert pane.is_hibernated is False

    # Verify QWebEngineExtensionManager wiring
    ext_ctrl = ExtensionController(containers.get_profile("default"))
    assert ext_ctrl.is_supported is True
    assert isinstance(ext_ctrl.list_extensions(), list)

    win.close()
