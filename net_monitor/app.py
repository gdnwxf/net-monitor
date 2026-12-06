from __future__ import annotations

import sys

from PySide6.QtCore import QObject, QUrl
from PySide6.QtGui import QCursor, QDesktopServices
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from .compat import IS_MACOS, ui_font
from .config import ConfigError, load_config
from .icons import make_icon
from .history import HistoryStore
from .probe import ProbeResult
from .service import MonitorService
from .status import UNKNOWN, format_latency, overall_color
from .ui import FloatingWindow


class NetMonitorApp(QObject):
    def __init__(self, app: QApplication):
        super().__init__()
        self._app = app
        self._config, self._config_path = load_config()
        self._results: list[ProbeResult] = []
        self._hide_hint_shown = False
        self._history = HistoryStore(self._config_path.with_name("history.db"))
        self._history.prune(self._config.history_hours)

        self.window = FloatingWindow(self._config)
        self.window.close_requested.connect(self._hide_window)
        self.window.refresh_requested.connect(self._refresh_now)
        self.window.open_config_requested.connect(self._open_config)
        self.window.reload_config_requested.connect(self.reload_config)
        self.window.quit_requested.connect(self.quit)

        self._tray: QSystemTrayIcon | None = None
        self._tray_menu: QMenu | None = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self._tray = QSystemTrayIcon(make_icon(UNKNOWN), self)
            self._tray.setToolTip("网络监控")
            self._tray_menu = QMenu()
            self._toggle_action = self._tray_menu.addAction("隐藏悬浮窗", self._toggle_window)
            self._tray_menu.addAction("立即检测", self._refresh_now)
            self._tray_menu.addSeparator()
            self._tray_menu.addAction("重载配置", self.reload_config)
            self._tray_menu.addAction("打开配置文件", self._open_config)
            self._tray_menu.addSeparator()
            self._tray_menu.addAction("退出", self.quit)
            self._tray_menu.aboutToShow.connect(self._update_toggle_action)
            if not IS_MACOS:
                # macOS 菜单栏图标不支持「左键切换 + 右键菜单」，改由 activated 弹出菜单。
                self._tray.setContextMenu(self._tray_menu)
            self._tray.activated.connect(self._on_tray_activated)
            self._tray.show()

        self._service = MonitorService(self._config, self._history)
        self._service.results_ready.connect(self._on_results)
        self._service.start()
        self.window.show()

    def _on_results(self, results: list[ProbeResult]) -> None:
        self._results = results
        self.window.apply_results(results)
        if self._tray is None:
            return
        self._tray.setIcon(make_icon(overall_color(results, self._config)))
        lines = ["网络监控"]
        lines.extend(f"{result.name}  {format_latency(result)}" for result in results)
        self._tray.setToolTip("\n".join(lines))

    def _refresh_now(self) -> None:
        self._service.trigger()

    def _update_toggle_action(self) -> None:
        self._toggle_action.setText("隐藏悬浮窗" if self.window.isVisible() else "显示悬浮窗")

    def _toggle_window(self) -> None:
        if self.window.isVisible():
            self.window.hide()
        else:
            self._show_window()

    def _show_window(self) -> None:
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()
        self._refresh_now()

    def _hide_window(self) -> None:
        if self._tray is None:
            self.quit()
            return
        self.window.hide()
        if not self._hide_hint_shown:
            self._hide_hint_shown = True
            self._tray.showMessage(
                "网络监控",
                "已隐藏到托盘，点击托盘图标可恢复",
                QSystemTrayIcon.MessageIcon.Information,
                3000,
            )

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if IS_MACOS:
            if (
                reason
                in (
                    QSystemTrayIcon.ActivationReason.Trigger,
                    QSystemTrayIcon.ActivationReason.DoubleClick,
                    QSystemTrayIcon.ActivationReason.Context,
                )
                and self._tray_menu is not None
            ):
                self._update_toggle_action()
                self._tray_menu.exec(QCursor.pos())
            return
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._toggle_window()

    def _open_config(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._config_path)))

    def reload_config(self) -> None:
        try:
            config, path = load_config(self._config_path)
        except ConfigError as exc:
            QMessageBox.warning(self.window, "配置错误", str(exc))
            return
        self._config = config
        self._config_path = path
        self._history.prune(config.history_hours)
        self._service.results_ready.disconnect(self._on_results)
        self._service.stop()
        self.window.apply_config(config)
        self._results = []
        self._service = MonitorService(config, self._history)
        self._service.results_ready.connect(self._on_results)
        self._service.start()
        if self._tray is not None:
            self._tray.setIcon(make_icon(UNKNOWN))
            self._tray.setToolTip("网络监控\n检测中…")

    def quit(self) -> None:
        self._service.stop()
        self._history.close()
        if self._tray is not None:
            self._tray.hide()
        self._app.quit()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("网络监控")
    app.setApplicationDisplayName("网络监控")
    app.setQuitOnLastWindowClosed(False)
    app.setFont(ui_font())
    app.setWindowIcon(make_icon(UNKNOWN))
    try:
        _controller = NetMonitorApp(app)
    except ConfigError as exc:
        QMessageBox.critical(None, "配置错误", str(exc))
        return 1
    return app.exec()
