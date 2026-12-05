from __future__ import annotations

from PySide6.QtCore import QPoint, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .config import Config, Target
from .probe import ProbeResult
from .status import UNKNOWN, format_latency, overall_color, result_color

EXPANDED_WIDTH = 280
COMPACT_WIDTH = 224

STYLESHEET = """
#container {
    background-color: rgba(22, 27, 34, 235);
    border: 1px solid rgba(255, 255, 255, 26);
    border-radius: 14px;
}
#title {
    color: #e6edf3;
    font-size: 12px;
    font-weight: 600;
}
#compactName {
    color: #c9d1d9;
    font-size: 12px;
}
#compactValue {
    font-size: 12px;
    font-weight: 600;
}
#rowName {
    color: #9aa4b2;
    font-size: 12px;
}
#rowValue {
    font-size: 12px;
    font-weight: 600;
}
#rowRoute {
    color: #6e7681;
    font-size: 10px;
    padding-left: 16px;
}
QPushButton#iconButton {
    color: #8b949e;
    border: none;
    background: transparent;
    border-radius: 6px;
    font-size: 13px;
}
QPushButton#iconButton:hover {
    background-color: rgba(255, 255, 255, 28);
    color: #e6edf3;
}
QPushButton#iconButton:pressed {
    background-color: rgba(255, 255, 255, 42);
}
"""


def dot_style(color: str) -> str:
    return f"background-color: {color}; border-radius: 4px;"


def make_dot() -> QLabel:
    dot = QLabel()
    dot.setFixedSize(8, 8)
    dot.setStyleSheet(dot_style(UNKNOWN))
    return dot


def make_icon_button(text: str, tooltip: str) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName("iconButton")
    button.setFixedSize(22, 22)
    button.setToolTip(tooltip)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


def format_compact(result: ProbeResult | None) -> str:
    if result is None:
        return "–"
    if not result.ok or result.latency_ms is None:
        return "失败"
    return format_latency(result)


class TargetRow(QWidget):
    def __init__(self, target: Target, config: Config):
        super().__init__()
        self._target = target
        self._config = config

        root = QVBoxLayout(self)
        root.setContentsMargins(2, 3, 2, 3)
        root.setSpacing(0)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)

        self._dot = make_dot()
        name = QLabel(target.name)
        name.setObjectName("rowName")
        self._value = QLabel("检测中…")
        self._value.setObjectName("rowValue")
        self._value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._value.setMinimumWidth(96)

        top.addWidget(self._dot)
        top.addWidget(name)
        top.addStretch(1)
        top.addWidget(self._value)
        root.addLayout(top)

        self._route = QLabel("—")
        self._route.setObjectName("rowRoute")
        root.addWidget(self._route)

        self.update_result(None)

    def update_result(self, result: ProbeResult | None) -> None:
        color = result_color(result, self._config)
        self._dot.setStyleSheet(dot_style(color))
        self._value.setText(format_latency(result))
        self._value.setStyleSheet(f"color: {color};")
        route = result.route if result is not None else None
        route_text = route or "—"
        metrics = self._route.fontMetrics()
        self._route.setText(
            metrics.elidedText(route_text, Qt.TextElideMode.ElideRight, EXPANDED_WIDTH - 60)
        )
        detail = "等待检测" if result is None else result.detail
        route_line = f"\n线路：{route}" if route else ""
        self.setToolTip(f"{self._target.url}\n{detail}{route_line}")


class FloatingWindow(QWidget):
    close_requested = Signal()
    refresh_requested = Signal()
    open_config_requested = Signal()
    reload_config_requested = Signal()
    quit_requested = Signal()

    def __init__(self, config: Config):
        super().__init__()
        self._config = config
        self._results: dict[str, ProbeResult] = {}
        self._rows: dict[str, TargetRow] = {}
        self._drag_offset: QPoint | None = None
        self._compact_index = 0
        self._collapsed = False
        self._settings = QSettings("net-monitor", "net-monitor")

        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if config.always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowOpacity(config.opacity)
        self.setWindowTitle("网络监控")
        self.setStyleSheet(STYLESHEET)

        self._cycle_timer = QTimer(self)
        self._cycle_timer.timeout.connect(self._cycle_compact)
        self._build_ui()
        self._rebuild_rows()
        self._apply_collapsed(self._settings.value("window/collapsed", False, type=bool))
        self._restore_position()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 8, 10, 12)
        self._container = QFrame(self)
        self._container.setObjectName("container")
        outer.addWidget(self._container)

        shadow = QGraphicsDropShadowEffect(self._container)
        shadow.setBlurRadius(22)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 0, 0, 110))
        self._container.setGraphicsEffect(shadow)

        container_layout = QVBoxLayout(self._container)
        container_layout.setContentsMargins(12, 7, 8, 8)
        container_layout.setSpacing(2)

        self._expanded_header = QWidget(self._container)
        header_layout = QHBoxLayout(self._expanded_header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(7)
        self._header_dot = make_dot()
        self._title_label = QLabel("网络监控")
        self._title_label.setObjectName("title")
        self._title_label.setToolTip(self._title_tooltip())
        collapse_button = make_icon_button("▲", "折叠为单行")
        collapse_button.clicked.connect(lambda: self._apply_collapsed(True))
        close_button = make_icon_button("×", "隐藏到托盘")
        close_button.clicked.connect(self.close_requested.emit)
        header_layout.addWidget(self._header_dot)
        header_layout.addWidget(self._title_label)
        header_layout.addStretch(1)
        header_layout.addWidget(collapse_button)
        header_layout.addWidget(close_button)
        container_layout.addWidget(self._expanded_header)

        self._compact_row = QWidget(self._container)
        compact_layout = QHBoxLayout(self._compact_row)
        compact_layout.setContentsMargins(0, 0, 0, 0)
        compact_layout.setSpacing(7)
        self._compact_dot = make_dot()
        self._compact_name = QLabel("等待检测")
        self._compact_name.setObjectName("compactName")
        self._compact_value = QLabel("–")
        self._compact_value.setObjectName("compactValue")
        expand_button = make_icon_button("▼", "展开列表")
        expand_button.clicked.connect(lambda: self._apply_collapsed(False))
        compact_close = make_icon_button("×", "隐藏到托盘")
        compact_close.clicked.connect(self.close_requested.emit)
        compact_layout.addWidget(self._compact_dot)
        compact_layout.addWidget(self._compact_name)
        compact_layout.addWidget(self._compact_value)
        compact_layout.addStretch(1)
        compact_layout.addWidget(expand_button)
        compact_layout.addWidget(compact_close)
        container_layout.addWidget(self._compact_row)

        self._rows_widget = QWidget(self._container)
        self._rows_layout = QVBoxLayout(self._rows_widget)
        self._rows_layout.setContentsMargins(0, 2, 0, 0)
        self._rows_layout.setSpacing(0)
        container_layout.addWidget(self._rows_widget)

    def _title_tooltip(self) -> str:
        return (
            f"检测间隔 {self._config.interval_seconds:g}s · "
            f"超时 {self._config.timeout_seconds:g}s · 双击折叠/展开"
        )

    def _rebuild_rows(self) -> None:
        while self._rows_layout.count():
            item = self._rows_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        self._rows.clear()
        for target in self._config.targets:
            row = TargetRow(target, self._config)
            self._rows_layout.addWidget(row)
            self._rows[target.name] = row
        self._refresh_rows()

    def _refresh_rows(self) -> None:
        for name, row in self._rows.items():
            row.update_result(self._results.get(name))

    def apply_results(self, results: list[ProbeResult]) -> None:
        self._results = {result.name: result for result in results}
        self._refresh_rows()
        self._update_overall()
        if self._collapsed:
            self._show_compact(advance=False)

    def apply_config(self, config: Config) -> None:
        self._config = config
        visible = self.isVisible()
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if config.always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setWindowOpacity(config.opacity)
        self._title_label.setToolTip(self._title_tooltip())
        self._results.clear()
        self._rebuild_rows()
        self._update_overall()
        self._apply_collapsed(self._collapsed)
        if visible:
            self.show()

    def _update_overall(self) -> None:
        ordered = [self._results.get(target.name) for target in self._config.targets]
        color = overall_color(ordered, self._config)
        self._header_dot.setStyleSheet(dot_style(color))

    def _show_compact(self, advance: bool) -> None:
        targets = self._config.targets
        if not targets:
            return
        if advance:
            self._compact_index = (self._compact_index + 1) % len(targets)
        self._compact_index %= len(targets)
        target = targets[self._compact_index]
        result = self._results.get(target.name)
        color = result_color(result, self._config)
        self._compact_dot.setStyleSheet(dot_style(color))
        self._compact_name.setText(target.name)
        self._compact_value.setText(format_compact(result))
        self._compact_value.setStyleSheet(f"color: {color};")
        detail = "等待检测" if result is None else result.detail
        route = result.route if result is not None else None
        route_line = f"\n线路：{route}" if route else ""
        self.setToolTip(f"{target.url}\n{detail}{route_line}")

    def _cycle_compact(self) -> None:
        if self._collapsed:
            self._show_compact(advance=True)

    def _apply_collapsed(self, collapsed: bool) -> None:
        self._collapsed = collapsed
        self._expanded_header.setVisible(not collapsed)
        self._rows_widget.setVisible(not collapsed)
        self._compact_row.setVisible(collapsed)
        if collapsed:
            self._compact_index = 0
            self._show_compact(advance=False)
            interval = max(500, int(self._config.cycle_seconds * 1000))
            self._cycle_timer.start(interval)
            self._resize_to_fit(COMPACT_WIDTH)
        else:
            self._cycle_timer.stop()
            self.setToolTip("")
            self._resize_to_fit(EXPANDED_WIDTH)
        self._settings.setValue("window/collapsed", collapsed)

    def _resize_to_fit(self, width: int) -> None:
        self.setFixedWidth(width)
        layout = self.layout()
        if layout is not None:
            layout.activate()
        self.resize(width, self.sizeHint().height())

    def _restore_position(self) -> None:
        width = COMPACT_WIDTH if self._collapsed else EXPANDED_WIDTH
        self._resize_to_fit(width)
        screen = QGuiApplication.primaryScreen()
        saved = self._settings.value("window/pos")
        if screen is None:
            return
        rect = screen.availableGeometry()
        if not isinstance(saved, QPoint):
            self.move(rect.right() - self.width() - 24, rect.top() + 24)
            return
        self.move(saved)
        x = min(max(self.x(), rect.left()), max(rect.left(), rect.right() - self.width()))
        y = min(max(self.y(), rect.top()), max(rect.top(), rect.bottom() - self.height()))
        self.move(x, y)

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)
        menu.addAction("立即检测", self.refresh_requested.emit)
        fold_text = "展开列表" if self._collapsed else "折叠为单行"
        menu.addAction(fold_text, lambda: self._apply_collapsed(not self._collapsed))
        menu.addSeparator()
        menu.addAction("打开配置文件", self.open_config_requested.emit)
        menu.addAction("重载配置", self.reload_config_requested.emit)
        menu.addSeparator()
        menu.addAction("隐藏到托盘", self.close_requested.emit)
        menu.addAction("退出", self.quit_requested.emit)
        menu.exec(event.globalPos())

    def closeEvent(self, event) -> None:
        self._settings.setValue("window/pos", self.pos())
        event.ignore()
        self.close_requested.emit()

    def hideEvent(self, event) -> None:
        self._settings.setValue("window/pos", self.pos())
        super().hideEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._drag_offset is not None:
            self._drag_offset = None
            self._settings.setValue("window/pos", self.pos())
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._apply_collapsed(not self._collapsed)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)
