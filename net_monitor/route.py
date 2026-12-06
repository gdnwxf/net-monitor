from __future__ import annotations

import json
import os
import socket
import tempfile
import threading
import urllib.error
import urllib.request

from .compat import IS_WINDOWS
from .config import Config

# Clash Verge Rev 默认生成的 mihomo API 命名管道（external-controller-pipe，Windows）。
MIHOMO_PIPE = r"\\.\pipe\verge-mihomo"
_QUERY_TIMEOUT_SECONDS = 1.5
_QUERY_LOCK = threading.Lock()
_REQUEST_HEAD = "GET {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n"


def _dechunk(body: bytes) -> bytes:
    result = bytearray()
    index = 0
    while index < len(body):
        end = body.find(b"\r\n", index)
        if end < 0:
            break
        try:
            size = int(body[index:end].split(b";")[0], 16)
        except ValueError:
            break
        if size == 0:
            break
        start = end + 2
        result += body[start:start + size]
        index = start + size + 2
    return bytes(result)


def _parse_response(raw: bytes | None) -> bytes | None:
    """从原始 HTTP 响应里取出 200 的响应体，其余一律视为拿不到。"""
    if not raw:
        return None
    head, _, body = raw.partition(b"\r\n\r\n")
    status_line = head.split(b"\r\n", 1)[0].decode("latin1", "replace")
    if " 200 " not in status_line:
        return None
    if b"transfer-encoding: chunked" in head.lower():
        body = _dechunk(body)
    return body


def _pipe_raw(path: str) -> bytes | None:
    """通过 Windows 命名管道请求 mihomo API。"""
    result: dict[str, bytes] = {}

    def run() -> None:
        handle = None
        try:
            handle = open(MIHOMO_PIPE, "r+b", buffering=0)
            handle.write(_REQUEST_HEAD.format(path=path).encode("ascii"))
            chunks = []
            while True:
                chunk = handle.read(65536)
                if not chunk:
                    break
                chunks.append(chunk)
            result["raw"] = b"".join(chunks)
        except OSError:
            return
        finally:
            if handle is not None:
                try:
                    handle.close()
                except OSError:
                    pass

    # 同一时刻只允许一个查询，避免多个探测线程同时打开管道。
    with _QUERY_LOCK:
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        thread.join(_QUERY_TIMEOUT_SECONDS)
    return result.get("raw")


def _unix_raw(path: str, address: str) -> bytes | None:
    """通过 unix socket 请求 mihomo API（Clash Verge Rev 的 external-controller-unix）。"""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(_QUERY_TIMEOUT_SECONDS)
            sock.connect(address)
            sock.sendall(_REQUEST_HEAD.format(path=path).encode("ascii"))
            chunks = []
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                chunks.append(chunk)
    except (OSError, ValueError):
        return None
    return b"".join(chunks)


def _tcp_raw(path: str, config: Config) -> bytes | None:
    """通过 TCP external-controller 请求 mihomo API。"""
    headers = {}
    if config.mihomo_secret:
        headers["Authorization"] = f"Bearer {config.mihomo_secret}"
    request = urllib.request.Request(config.mihomo_api.rstrip("/") + path, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=_QUERY_TIMEOUT_SECONDS) as response:
            if response.status != 200:
                return None
            return response.read()
    except (urllib.error.URLError, OSError, ValueError):
        return None


def _socket_candidates(config: Config) -> list[str]:
    """待尝试的 unix socket：配置优先，否则取 Clash Verge Rev 的常见路径。"""
    if config.mihomo_socket:
        return [config.mihomo_socket]
    return [
        f"/var/run/clash-verge-service/users/{os.getuid()}/verge-mihomo.sock",
        os.path.join(tempfile.gettempdir(), "verge-mihomo.sock"),
    ]


def _http_get(path: str, config: Config) -> bytes | None:
    """按平台选择通道请求 mihomo API，拿不到返回 None。"""
    if IS_WINDOWS:
        return _parse_response(_pipe_raw(path))
    for address in _socket_candidates(config):
        if not os.path.exists(address):
            continue
        body = _parse_response(_unix_raw(path, address))
        if body:
            return body
    if config.mihomo_api:
        return _tcp_raw(path, config)
    return None


def format_route(chains: list[str]) -> str | None:
    """把 mihomo 的 chains（节点 → 分组 → 总分组）转成展示文本。"""
    chains = [str(chain) for chain in chains if chain]
    if not chains:
        return None
    if all(chain.upper() == "DIRECT" for chain in chains):
        return "直连"
    return " → ".join(reversed(chains))


def route_for(host: str, config: Config) -> str | None:
    """返回该主机当前连接实际使用的线路；拿不到时返回 None。"""
    host = host.strip().lower()
    if not host:
        return None
    body = _http_get("/connections", config)
    if not body:
        return None
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    connections = payload.get("connections")
    if not isinstance(connections, list):
        return None
    matched: dict | None = None
    for connection in connections:
        if not isinstance(connection, dict):
            continue
        metadata = connection.get("metadata")
        if not isinstance(metadata, dict):
            continue
        if (metadata.get("host") or "").lower() != host:
            continue
        start = str(connection.get("start") or "")
        if matched is None or start > str(matched.get("start") or ""):
            matched = connection
    if matched is None:
        return None
    return format_route(matched.get("chains") or [])
