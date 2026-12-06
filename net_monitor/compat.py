from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont

IS_MACOS = sys.platform == "darwin"
IS_WINDOWS = sys.platform.startswith("win")

FONT_POINT_SIZE = 9

# 各平台优先使用的中文字体，未列出的平台沿用 Qt 系统默认字体。
UI_FONT_FAMILY = {"darwin": "PingFang SC", "win32": "Microsoft YaHei UI"}


def _font_key() -> str:
    if IS_MACOS:
        return "darwin"
    if IS_WINDOWS:
        return "win32"
    return ""


def ui_font() -> QFont:
    family = UI_FONT_FAMILY.get(_font_key())
    if not family:
        font = QFont()
        font.setPointSize(FONT_POINT_SIZE)
        return font
    return QFont(family, FONT_POINT_SIZE)


def floating_window_flags(always_on_top: bool) -> Qt.WindowType:
    """悬浮窗窗口标志。

    macOS 的 Qt.Tool 对应 NSPanel，应用失焦时会被系统隐藏，因此改用无边框普通窗口
    （同样无标题栏，但不随应用失焦隐藏）。
    """
    if IS_MACOS:
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window
    else:
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
    if always_on_top:
        flags |= Qt.WindowType.WindowStaysOnTopHint
    return flags
