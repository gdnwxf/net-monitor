"""生成 macOS 应用图标：Qt 渲染 PNG 序列后交给 iconutil 打包 icns。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QGuiApplication  # noqa: E402

from net_monitor.icons import icon_pixmap  # noqa: E402

# (尺寸, 倍率) 与 iconutil 要求的 iconset 文件名一一对应。
ICONSET_ENTRIES = [
    (16, 1),
    (16, 2),
    (32, 1),
    (32, 2),
    (128, 1),
    (128, 2),
    (256, 1),
    (256, 2),
    (512, 1),
    (512, 2),
]

ICON_COLOR = "#3fb950"


def _entry_name(base: int, scale: int) -> str:
    suffix = "@2x" if scale == 2 else ""
    return f"icon_{base}x{base}{suffix}.png"


def main() -> int:
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build" / "net-monitor.icns"
    app = QGuiApplication([])  # noqa: F841  QPixmap 需要 GUI 应用实例
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "net-monitor.iconset"
        iconset.mkdir()
        for base, scale in ICONSET_ENTRIES:
            pixmap = icon_pixmap(base * scale, ICON_COLOR)
            if not pixmap.save(str(iconset / _entry_name(base, scale)), "PNG"):
                print(f"图标渲染失败: {base}x{base}@{scale}x", file=sys.stderr)
                return 1
        subprocess.run(
            ["iconutil", "-c", "icns", str(iconset), "-o", str(output)],
            check=True,
        )
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
