from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_CONFIG_NAME = "config.json"


class ConfigError(Exception):
    """配置文件缺失或内容不合法。"""


@dataclass(frozen=True)
class Target:
    name: str
    url: str


@dataclass(frozen=True)
class Config:
    interval_seconds: float
    timeout_seconds: float
    cycle_seconds: float
    history_hours: float
    good_ms: int
    warn_ms: int
    verify_tls: bool
    trust_env: bool
    always_on_top: bool
    opacity: float
    mihomo_socket: str
    mihomo_api: str
    mihomo_secret: str
    targets: tuple[Target, ...]


DEFAULT_TARGETS: list[dict[str, str]] = [
    {"name": "内网", "url": "https://xxx.com"},
    {"name": "外网", "url": "https://www.xxx.com/"},
    {"name": "跳板机", "url": "https://xxx.com/login"},
]

DEFAULT_CONFIG: dict[str, Any] = {
    "interval_seconds": 3,
    "timeout_seconds": 5,
    "cycle_seconds": 2,
    "history_hours": 2,
    "good_ms": 150,
    "warn_ms": 400,
    "verify_tls": True,
    "trust_env": True,
    "always_on_top": True,
    "opacity": 0.94,
    # mihomo API 通道，仅 Windows 之外生效（Windows 使用 Verge 默认命名管道）。
    # 留空则自动探测 Clash Verge Rev 的 external-controller-unix，TCP 通道不启用。
    "mihomo_socket": "",
    "mihomo_api": "",
    "mihomo_secret": "",
    "targets": DEFAULT_TARGETS,
}


def default_config_dir() -> Path:
    """默认配置目录：macOS 应用包内运行写用户目录，源码方式运行写仓库根目录。"""
    if getattr(sys, "frozen", False) and sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "net-monitor"
    return Path(__file__).resolve().parent.parent


def default_config_path() -> Path:
    override = os.environ.get("NET_MONITOR_CONFIG")
    if override:
        return Path(override).expanduser().resolve()
    return default_config_dir() / DEFAULT_CONFIG_NAME


def _parse_number(data: dict[str, Any], key: str, minimum: float) -> float:
    value = data[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"`{key}` 必须是数字")
    number = float(value)
    if number < minimum:
        raise ConfigError(f"`{key}` 不能小于 {minimum:g}")
    return number


def _parse_bool(data: dict[str, Any], key: str) -> bool:
    value = data[key]
    if not isinstance(value, bool):
        raise ConfigError(f"`{key}` 必须是 true 或 false")
    return value


def _parse_text(data: dict[str, Any], key: str) -> str:
    value = data[key]
    if not isinstance(value, str):
        raise ConfigError(f"`{key}` 必须是字符串")
    return value.strip()


def _parse_optional_url(data: dict[str, Any], key: str) -> str:
    url = _parse_text(data, key)
    if url and not url.startswith(("http://", "https://")):
        raise ConfigError(f"`{key}` 留空或以 http:// 、https:// 开头")
    return url


def _parse_targets(raw: Any) -> tuple[Target, ...]:
    if not isinstance(raw, list) or not raw:
        raise ConfigError("`targets` 必须是非空数组")
    targets: list[Target] = []
    for index, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            raise ConfigError(f"`targets[{index}]` 必须是对象")
        name = item.get("name")
        url = item.get("url")
        if not isinstance(name, str) or not name.strip():
            raise ConfigError(f"`targets[{index}].name` 必须是非空字符串")
        if not isinstance(url, str) or not url.strip().startswith(("http://", "https://")):
            raise ConfigError(f"`targets[{index}].url` 必须以 http:// 或 https:// 开头")
        targets.append(Target(name=name.strip(), url=url.strip()))
    names = [target.name for target in targets]
    if len(set(names)) != len(names):
        raise ConfigError("`targets` 中的 name 不能重复")
    return tuple(targets)


def _build_config(data: dict[str, Any]) -> Config:
    good_ms = int(_parse_number(data, "good_ms", 0))
    warn_ms = int(_parse_number(data, "warn_ms", 0))
    if warn_ms < good_ms:
        raise ConfigError("`warn_ms` 不能小于 `good_ms`")
    opacity = _parse_number(data, "opacity", 0.2)
    if opacity > 1.0:
        raise ConfigError("`opacity` 不能大于 1")
    return Config(
        interval_seconds=_parse_number(data, "interval_seconds", 0.2),
        timeout_seconds=_parse_number(data, "timeout_seconds", 0.5),
        cycle_seconds=_parse_number(data, "cycle_seconds", 0.5),
        history_hours=_parse_number(data, "history_hours", 0.1),
        good_ms=good_ms,
        warn_ms=warn_ms,
        verify_tls=_parse_bool(data, "verify_tls"),
        trust_env=_parse_bool(data, "trust_env"),
        always_on_top=_parse_bool(data, "always_on_top"),
        opacity=opacity,
        mihomo_socket=_parse_text(data, "mihomo_socket"),
        mihomo_api=_parse_optional_url(data, "mihomo_api"),
        mihomo_secret=_parse_text(data, "mihomo_secret"),
        targets=_parse_targets(data["targets"]),
    )


def load_config(path: Path | None = None) -> tuple[Config, Path]:
    config_path = path or default_config_path()
    if not config_path.exists():
        config_path.parent.mkdir(parents=True, exist_ok=True)
        config_path.write_text(
            json.dumps(DEFAULT_CONFIG, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{config_path} 不是合法 JSON：{exc}") from exc
    except OSError as exc:
        raise ConfigError(f"无法读取 {config_path}：{exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"{config_path} 顶层必须是 JSON 对象")
    unknown = sorted(set(raw) - set(DEFAULT_CONFIG))
    if unknown:
        raise ConfigError(f"未知配置项：{', '.join(unknown)}")
    merged = {**DEFAULT_CONFIG, **raw}
    return _build_config(merged), config_path
