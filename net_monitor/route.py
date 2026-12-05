from __future__ import annotations

import json
import threading

# Clash Verge Rev 默认生成的 mihomo API 命名管道（external-controller-pipe）。
MIHOMO_PIPE = r"\\.\pipe\verge-mihomo"
_QUERY_TIMEOUT_SECONDS = 1.5
_QUERY_LOCK = threading.Lock()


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


def _http_get(path: str) -> bytes | None:
    """通过命名管道请求 mihomo API；管道不可用或超时返回 None。"""
    result: dict[str, bytes] = {}

    def run() -> None:
        handle = None
        try:
            handle = open(MIHOMO_PIPE, "r+b", buffering=0)
            request = (
                f"GET {path} HTTP/1.1\r\n"
                "Host: localhost\r\n"
                "Connection: close\r\n\r\n"
            ).encode("ascii")
            handle.write(request)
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
    raw = result.get("raw")
    if raw is None:
        return None
    head, _, body = raw.partition(b"\r\n\r\n")
    status_line = head.split(b"\r\n", 1)[0].decode("latin1", "replace")
    if " 200 " not in status_line:
        return None
    if b"transfer-encoding: chunked" in head.lower():
        body = _dechunk(body)
    return body


def format_route(chains: list[str]) -> str | None:
    """把 mihomo 的 chains（节点 → 分组 → 总分组）转成展示文本。"""
    chains = [str(chain) for chain in chains if chain]
    if not chains:
        return None
    if all(chain.upper() == "DIRECT" for chain in chains):
        return "直连"
    return " → ".join(reversed(chains))


def route_for(host: str) -> str | None:
    """返回该主机当前连接实际使用的线路；拿不到时返回 None。"""
    host = host.strip().lower()
    if not host:
        return None
    body = _http_get("/connections")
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
