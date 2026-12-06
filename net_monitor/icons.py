from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap

BACKGROUND = "#0d1117"
BASE_SIZE = 64
TRAY_ICON_SIZE = 64


def icon_pixmap(size: int, color: str) -> QPixmap:
    """按 64x64 的设计比例绘制圆角底 + 状态圆点图标。"""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    scale = size / BASE_SIZE
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(BACKGROUND))
    painter.drawRoundedRect(QRectF(0, 0, size, size), 16 * scale, 16 * scale)
    painter.setBrush(QColor(color))
    painter.drawEllipse(QRectF(16 * scale, 16 * scale, 32 * scale, 32 * scale))
    painter.end()
    return pixmap


def make_icon(color: str) -> QIcon:
    return QIcon(icon_pixmap(TRAY_ICON_SIZE, color))
