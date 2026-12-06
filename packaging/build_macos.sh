#!/usr/bin/env bash
# 打包 macOS .app 并生成可上传的 zip（仅在 macOS 上运行）
set -euo pipefail
cd "$(dirname "$0")/.."

version=$(uv run python -c "import pathlib,tomllib;print(tomllib.loads(pathlib.Path('pyproject.toml').read_text(encoding='utf-8'))['project']['version'])")
arch=$(uname -m)

uv sync --group dev
uv run python packaging/make_icns.py build/net-monitor.icns
rm -rf dist build/NetMonitor
uv run pyinstaller --noconfirm --clean net_monitor.spec

zip_name="net-monitor-mac-${version}-macos-${arch}.zip"
ditto -c -k --keepParent --norsrc --noextattr "dist/Net Monitor.app" "dist/${zip_name}"
echo "产物: dist/${zip_name} ($(du -h "dist/${zip_name}" | cut -f1))"
