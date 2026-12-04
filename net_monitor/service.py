from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal

from .config import Config
from .history import HistoryStore
from .probe import probe_all


class MonitorService(QObject):
    """后台线程按配置周期探测目标，结果写入历史并通过信号回到主线程。"""

    results_ready = Signal(list)

    def __init__(self, config: Config, history: HistoryStore):
        super().__init__()
        self._config = config
        self._history = history
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._stop_event.clear()
        self._wake_event.clear()
        self._thread = threading.Thread(target=self._run, name="net-monitor-probe", daemon=True)
        self._thread.start()

    def trigger(self) -> None:
        self._wake_event.set()

    def stop(self) -> None:
        self._stop_event.set()
        self._wake_event.set()

    def _run(self) -> None:
        while not self._stop_event.is_set():
            results = probe_all(self._config)
            if self._stop_event.is_set():
                break
            self._history.append(results, self._config)
            self.results_ready.emit(results)
            self._wake_event.wait(self._config.interval_seconds)
            self._wake_event.clear()
