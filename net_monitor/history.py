from __future__ import annotations

import sqlite3
import sys
import threading
import time
from pathlib import Path

from .config import Config
from .probe import ProbeResult

_SCHEMA = """
CREATE TABLE IF NOT EXISTS probe_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recorded_at REAL NOT NULL,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    ok INTEGER NOT NULL,
    latency_ms REAL,
    detail TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_probe_history_recorded_at ON probe_history(recorded_at);
"""

_INSERT = """
INSERT INTO probe_history (recorded_at, name, url, ok, latency_ms, detail)
VALUES (?, ?, ?, ?, ?, ?)
"""

_DELETE_BEFORE = "DELETE FROM probe_history WHERE recorded_at < ?"


class HistoryStore:
    """SQLite 探测历史，每次写入后按保留窗口清理旧数据。"""

    def __init__(self, path: Path):
        self._connection: sqlite3.Connection | None = None
        self._lock = threading.Lock()
        self._closed = False
        try:
            self._connection = sqlite3.connect(str(path), check_same_thread=False)
            self._connection.execute("PRAGMA journal_mode=WAL")
            self._connection.executescript(_SCHEMA)
            self._connection.commit()
        except sqlite3.Error as exc:
            print(f"[history] 无法打开 {path}: {exc}", file=sys.stderr)
            self._connection = None

    def prune(self, retention_hours: float) -> None:
        cutoff = time.time() - retention_hours * 3600
        with self._lock:
            if self._connection is None or self._closed:
                return
            try:
                with self._connection:
                    self._connection.execute(_DELETE_BEFORE, (cutoff,))
            except sqlite3.Error as exc:
                print(f"[history] 清理失败: {exc}", file=sys.stderr)

    def append(self, results: list[ProbeResult], config: Config) -> None:
        now = time.time()
        cutoff = now - config.history_hours * 3600
        rows = [
            (
                now,
                result.name,
                result.url,
                1 if result.ok else 0,
                result.latency_ms,
                result.detail,
            )
            for result in results
        ]
        with self._lock:
            if self._connection is None or self._closed:
                return
            try:
                with self._connection:
                    self._connection.executemany(_INSERT, rows)
                    self._connection.execute(_DELETE_BEFORE, (cutoff,))
            except sqlite3.Error as exc:
                print(f"[history] 写入失败: {exc}", file=sys.stderr)

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            if self._connection is not None:
                self._connection.close()
                self._connection = None
