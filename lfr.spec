# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build specification for standalone LFR Privacy Browser executable."""

from PyInstaller.utils.hooks import collect_all

datas_r, binaries_r, hiddenimports_r = collect_all("readability")
datas_l, binaries_l, hiddenimports_l = collect_all("lxml_html_clean")

a = Analysis(
    ["lfr/main.py"],
    pathex=["."],
    binaries=binaries_r + binaries_l,
    datas=[
        ("searxng/settings.yml", "searxng"),
        ("searxng/docker-compose.yml", "searxng"),
        ("lfr/assets", "lfr/assets"),
    ] + datas_r + datas_l,
    hiddenimports=[
        "adblockparser",
        "markdownify",
        "bs4",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebEngineCore",
    ] + hiddenimports_r + hiddenimports_l,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LFR",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="LFR",
)
