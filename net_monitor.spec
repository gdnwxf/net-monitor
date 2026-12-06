# -*- mode: python ; coding: utf-8 -*-
import tomllib
from pathlib import Path

root = Path(SPECPATH).resolve()
version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]

analysis = Analysis(
    [str(root / "packaging" / "launcher.py")],
    pathex=[str(root)],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter"],
    noarchive=False,
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="NetMonitor",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
collection = COLLECT(
    exe,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=False,
    name="NetMonitor",
)
app = BUNDLE(
    collection,
    name="Net Monitor.app",
    icon=str(root / "build" / "net-monitor.icns"),
    bundle_identifier="com.gdnwxf.net-monitor",
    info_plist={
        "CFBundleName": "Net Monitor",
        "CFBundleDisplayName": "网络监控",
        "CFBundleShortVersionString": version,
        "CFBundleVersion": version,
        "LSMinimumSystemVersion": "14.0",
        "NSHighResolutionCapable": True,
    },
)
