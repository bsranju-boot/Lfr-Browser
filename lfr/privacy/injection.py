"""DocumentCreation JS fingerprint noise & cosmetic CSS popup/ad hiding injection."""

from __future__ import annotations

import json
import secrets

from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineScript


def build_fingerprint_noise_js(session_seed: int | None = None) -> str:
    """Return JS injected at DocumentCreation to add deterministic Canvas/WebGL noise."""
    seed = session_seed if session_seed is not None else secrets.randbelow(10_000) + 1
    return f"""
(() => {{
  'use strict';
  if (window.__lfrFpProtected) return;
  Object.defineProperty(window, '__lfrFpProtected', {{ value: true, enumerable: false }});

  const SEED = {seed};
  const noiseDelta = ((SEED % 3) + 1) * (SEED % 2 === 0 ? 1 : -1);

  // Canvas 2D pixel noise on readback
  const origGetImageData = CanvasRenderingContext2D.prototype.getImageData;
  CanvasRenderingContext2D.prototype.getImageData = function(sx, sy, sw, sh) {{
    const img = origGetImageData.apply(this, arguments);
    if (img && img.data && img.data.length >= 4) {{
      img.data[0] = (img.data[0] + noiseDelta + 256) % 256;
    }}
    return img;
  }};

  const origToDataURL = HTMLCanvasElement.prototype.toDataURL;
  HTMLCanvasElement.prototype.toDataURL = function() {{
    try {{
      const ctx = this.getContext('2d');
      if (ctx && this.width > 0 && this.height > 0) {{
        const px = origGetImageData.call(ctx, 0, 0, 1, 1);
        px.data[3] = Math.max(1, (px.data[3] + noiseDelta + 256) % 256);
        ctx.putImageData(px, 0, 0);
      }}
    }} catch (_) {{}}
    return origToDataURL.apply(this, arguments);
  }};

  // WebGL vendor/renderer spoofing
  const patchWebGL = (proto) => {{
    if (!proto || !proto.getParameter) return;
    const origGetParam = proto.getParameter;
    proto.getParameter = function(param) {{
      // UNMASKED_VENDOR_WEBGL (0x9245) & UNMASKED_RENDERER_WEBGL (0x9246)
      if (param === 0x9245) return 'LFR Privacy Virtual GPU';
      if (param === 0x9246) return 'ANGLE (Generic WebGL Renderer)';
      return origGetParam.apply(this, arguments);
    }};
  }};
  if (typeof WebGLRenderingContext !== 'undefined') patchWebGL(WebGLRenderingContext.prototype);
  if (typeof WebGL2RenderingContext !== 'undefined') patchWebGL(WebGL2RenderingContext.prototype);
}})();
"""


def build_cosmetic_injection_js(css_rules: str, lite_mode: bool = False) -> str:
    """Return JS that injects cosmetic CSS hiding rules and optionally pauses autoplay media."""
    css_json = json.dumps(css_rules)
    lite_flag = "true" if lite_mode else "false"
    return f"""
(() => {{
  'use strict';
  const cssText = {css_json};
  const liteMode = {lite_flag};

  const applyCosmeticCss = () => {{
    if (!cssText) return;
    let style = document.getElementById('__lfr_cosmetic_style');
    if (!style) {{
      style = document.createElement('style');
      style.id = '__lfr_cosmetic_style';
      (document.head || document.documentElement).appendChild(style);
    }}
    if (style.textContent !== cssText) {{
      style.textContent = cssText;
    }}
  }};

  const blockAutoplay = () => {{
    if (!liteMode) return;
    document.querySelectorAll('video, audio').forEach((el) => {{
      el.autoplay = false;
      el.removeAttribute('autoplay');
      if (!el.paused) el.pause();
    }});
  }};

  if (document.documentElement) {{
    applyCosmeticCss();
  }} else {{
    document.addEventListener('DOMContentLoaded', applyCosmeticCss, {{ once: true }});
  }}

  if (liteMode) {{
    document.addEventListener('DOMContentLoaded', blockAutoplay, {{ once: true }});
    document.addEventListener('play', (ev) => {{
      if (liteMode && ev.target && typeof ev.target.pause === 'function' && !navigator.userActivation?.isActive) {{
        ev.target.pause();
      }}
    }}, true);
  }}
}})();
"""


def install_privacy_scripts_on_profile(
    profile: QWebEngineProfile,
    cosmetic_css: str = "",
    lite_mode: bool = False,
    session_seed: int | None = None,
) -> None:
    """Register DocumentCreation fingerprint & cosmetic scripts on a QWebEngineProfile."""
    scripts = profile.scripts()
    for name in ("lfr_fingerprint_noise", "lfr_cosmetic_css"):
        for existing in scripts.find(name):
            scripts.remove(existing)

    fp_script = QWebEngineScript()
    fp_script.setName("lfr_fingerprint_noise")
    fp_script.setSourceCode(build_fingerprint_noise_js(session_seed))
    fp_script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
    fp_script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
    fp_script.setRunsOnSubFrames(True)
    scripts.insert(fp_script)

    if cosmetic_css or lite_mode:
        cos_script = QWebEngineScript()
        cos_script.setName("lfr_cosmetic_css")
        cos_script.setSourceCode(build_cosmetic_injection_js(cosmetic_css, lite_mode=lite_mode))
        cos_script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        cos_script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        cos_script.setRunsOnSubFrames(False)
        scripts.insert(cos_script)


def inject_cosmetic_into_page(
    page: QWebEnginePage,
    cosmetic_css: str,
    lite_mode: bool = False,
) -> None:
    """Dynamically inject domain-specific cosmetic CSS & Lite Mode media guard into a loaded page."""
    if not cosmetic_css and not lite_mode:
        return
    page.runJavaScript(build_cosmetic_injection_js(cosmetic_css, lite_mode=lite_mode))
