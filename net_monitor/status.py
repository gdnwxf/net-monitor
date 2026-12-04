from __future__ import annotations

from .config import Config
from .probe import ProbeResult

GOOD = "#3fb950"
WARN = "#d29922"
BAD = "#f85149"
UNKNOWN = "#6e7681"

_SEVERITY = {UNKNOWN: 0, GOOD: 1, WARN: 2, BAD: 3}


def result_color(result: ProbeResult | None, config: Config) -> str:
    if result is None:
        return UNKNOWN
    if not result.ok or result.latency_ms is None:
        return BAD
    if result.latency_ms <= config.good_ms:
        return GOOD
    if result.latency_ms <= config.warn_ms:
        return WARN
    return BAD


def format_latency(result: ProbeResult | None) -> str:
    if result is None:
        return "检测中…"
    if not result.ok or result.latency_ms is None:
        return result.detail or "失败"
    latency = result.latency_ms
    return f"{latency:.1f} ms" if latency < 10 else f"{latency:.0f} ms"


def overall_color(results: list[ProbeResult | None], config: Config) -> str:
    if not results or all(result is None for result in results):
        return UNKNOWN
    colors = [result_color(result, config) for result in results]
    return max(colors, key=lambda color: _SEVERITY[color])
