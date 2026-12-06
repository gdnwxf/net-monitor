from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from urllib.parse import urlsplit

import requests
import urllib3
from urllib3.exceptions import InsecureRequestWarning

from .config import Config, Target
from .route import route_for


@dataclass(frozen=True)
class ProbeResult:
    name: str
    url: str
    ok: bool
    latency_ms: float | None
    detail: str
    route: str | None = None


def _describe_error(exc: requests.RequestException) -> str:
    if isinstance(exc, requests.exceptions.SSLError):
        return "TLS 握手/证书失败"
    if isinstance(exc, requests.exceptions.Timeout):
        return "超时"
    if isinstance(exc, requests.exceptions.ProxyError):
        return "代理连接失败"
    if isinstance(exc, requests.exceptions.ConnectionError):
        return "连接失败"
    if isinstance(exc, requests.exceptions.InvalidURL):
        return "URL 无效"
    text = str(exc).strip()
    return text[:80] if text else exc.__class__.__name__


def probe_target(target: Target, config: Config) -> ProbeResult:
    """请求目标地址，返回首个响应到达前的耗时（毫秒）。"""
    started = time.perf_counter()
    host = urlsplit(target.url).hostname or ""
    try:
        with requests.Session() as session:
            session.trust_env = config.trust_env
            session.verify = config.verify_tls
            response = session.get(
                target.url,
                timeout=(config.timeout_seconds, config.timeout_seconds),
                allow_redirects=False,
                stream=True,
                headers={"User-Agent": "net-monitor/0.1"},
            )
            latency_ms = (time.perf_counter() - started) * 1000
            detail = f"HTTP {response.status_code}"
            # 连接仍在该目标上保持打开，此时查询才能命中本轮的真实线路。
            route = route_for(host, config)
            response.close()
    except requests.RequestException as exc:
        return ProbeResult(
            name=target.name,
            url=target.url,
            ok=False,
            latency_ms=None,
            detail=_describe_error(exc),
        )
    return ProbeResult(
        name=target.name,
        url=target.url,
        ok=True,
        latency_ms=latency_ms,
        detail=detail,
        route=route,
    )


def probe_all(config: Config) -> list[ProbeResult]:
    if not config.verify_tls:
        urllib3.disable_warnings(InsecureRequestWarning)
    workers = min(8, len(config.targets))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda target: probe_target(target, config), config.targets))
