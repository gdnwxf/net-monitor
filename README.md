# Net Monitor

可配置的桌面网络时延监控悬浮窗：按固定间隔探测多个地址，实时显示最新时延，支持折叠轮播、展开列表、托盘常驻。

默认监控三个目标（占位地址，首次启动生成的 `config.json` 需按实际环境改成本地内网、外网与跳板机地址）：

| 分类 | 地址 |
|------|------|
| 内网 | `https://xxx.com` |
| 外网 | `https://www.xxx.com/` |
| 跳板机 | `https://xxx.com/login` |

## 环境与安装

需要 [uv](https://docs.astral.sh/uv/) 与 Python 3.10+（uv 会自动准备解释器）。

```bash
cd net-monitor
uv sync
uv run python -m net_monitor
```

Windows 可直接双击 `run.bat`，或在项目目录执行同样的命令。仓库不跟踪个人配置 `config.json`，首次启动若文件不存在，会按默认值自动生成；也可以先复制模板：`cp config.json.example config.json`（Windows：`copy config.json.example config.json`）。

> 在 WSL 与 Windows 之间不要共用 `.venv`：`uv sync` 会按当前平台重建虚拟环境，建议在准备运行程序的那一侧执行安装。

### macOS

macOS 使用同一份代码，无需额外依赖。当前解析的 PySide6 6.12.1 只提供 `macosx_14_0_universal2` wheel（同时包含 arm64 与 x86_64，但需要 macOS 14 及以上）：

```bash
cd net-monitor
uv sync
./run.sh
```

也可以在 Finder 中双击 `run.command`（首次复制到其他位置后若丢失执行权限，执行一次 `chmod +x run.sh run.command`）。macOS 上窗口为无边框普通窗口（非 NSPanel），因此应用失焦后仍保持显示；托盘对应菜单栏图标。

### macOS 应用包

需要不装 Python 也能双击运行的分发包时：

```bash
./packaging/build_macos.sh
```

脚本依次执行 `uv sync --group dev`（安装 PyInstaller）、生成 `build/net-monitor.icns`、编译 `dist/Net Monitor.app`，并输出 `dist/net-monitor-mac-<版本>-macos-<架构>.zip`。`<架构>` 取打包机架构（Apple Silicon 为 `arm64`），交叉架构需在对应机器上打包。

应用包内运行时 `sys.frozen` 为真，配置与历史改写到 `~/Library/Application Support/net-monitor/`（`config.json`、`history.db`），不再写入应用包，否则每次重装/覆盖都会丢失配置；源码方式运行仍使用仓库根目录。

生成的是未签名应用包，首次从网络下载启动时可能需在「系统设置 → 隐私与安全性」放行。

## 配置

配置文件默认位于项目根目录的 `config.json`（已被 `.gitignore` 忽略），仓库中的 `config.json.example` 是可提交的配置模板；也可通过环境变量 `NET_MONITOR_CONFIG` 指定其他路径。修改后从托盘菜单或悬浮窗右键菜单选择「重载配置」即可生效，无需重启。

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `interval_seconds` | `3` | 探测间隔（秒），上一轮结束后再等待该时长 |
| `timeout_seconds` | `5` | 单次请求的连接/读取超时（秒） |
| `cycle_seconds` | `2` | 折叠后循环切换分类的间隔（秒） |
| `history_hours` | `2` | 探测历史保留时长（小时），超期记录自动删除 |
| `good_ms` | `150` | 时延 ≤ 该值为绿色 |
| `warn_ms` | `400` | 时延 ≤ 该值为黄色，超过为红色 |
| `verify_tls` | `true` | 是否校验 HTTPS 证书；内网自签证书可设为 `false` |
| `trust_env` | `true` | 是否读取系统代理环境变量 |
| `always_on_top` | `true` | 悬浮窗是否置顶 |
| `opacity` | `0.94` | 窗口不透明度，范围 0.2–1 |
| `mihomo_socket` | `""` | mihomo API 的 unix socket 路径（macOS/Linux）；留空自动探测 Clash Verge Rev 的 `external-controller-unix` |
| `mihomo_api` | `""` | mihomo API 的 TCP 地址（如 `http://127.0.0.1:9097`）；留空不启用 TCP 通道 |
| `mihomo_secret` | `""` | TCP 通道的 API secret，无密钥留空 |
| `targets` | 见上表 | 目标数组，每项含 `name`（唯一）与 `url`（http/https） |

`targets` 示例：

```json
{
  "targets": [
    {"name": "内网", "url": "https://xxx.com"},
    {"name": "公司 VPN", "url": "https://vpn.example.com/"}
  ]
}
```

配置校验失败（未知配置项、URL 非 http/https、名称为空或重复、阈值倒置等）会弹出错误提示并保留当前配置。

## 历史记录

每次探测结果都会写入 `history.db`（SQLite，与 `config.json` 同目录，已加入 `.gitignore`），包含记录时间、分类、URL、是否成功、时延与结果详情。启动、重载配置及每轮写入时，会删除早于 `history_hours`（默认 2 小时）的记录，因此文件只保留最近 2 小时的数据。当前版本仅记录，不在界面展示历史。

## 界面与交互

- **展开列表**：显示所有分类的最新时延、状态色、实际线路（直连或代理链，过长省略，悬停查看完整线路）与失败原因（悬停查看完整地址与结果）。
- **折叠为单行**：按 `cycle_seconds` 循环显示每个分类的时延，双击窗口或点 `▼` 展开。
- **拖动**：按住窗口任意空白处移动，位置会被记住。
- **关闭到托盘**：点 `×` 隐藏到托盘；托盘图标颜色反映整体最差状态。Windows / Linux 左键单击切换显示/隐藏、右键弹出菜单；macOS 菜单栏图标点击直接弹出菜单，首项为「显示/隐藏悬浮窗」（菜单栏图标不支持左键切换 + 右键菜单的组合）。菜单支持立即检测、重载配置、打开配置文件、退出。
- 显示/隐藏时保留最近一次结果，恢复显示会立即触发一次探测。

时延为发出请求到收到响应头的耗时（毫秒），包含 DNS、TCP 与 TLS 握手时间，不读取响应体；任意 HTTP 状态码均视为「可达」，非 2xx 的具体状态码在悬停提示中展示。

线路一栏在探测请求仍保持连接时查询 mihomo 的 `/connections`，按主机匹配该连接实际使用的链路。Windows 走 Clash Verge 默认命名管道 `\\.\pipe\verge-mihomo`；macOS / Linux 走 `external-controller-unix`（留空 `mihomo_socket` 时自动探测 `/var/run/clash-verge-service/users/<uid>/verge-mihomo.sock` 与系统临时目录下的 `verge-mihomo.sock`），并可在配置 `mihomo_api` 后改用 TCP external-controller。未运行 Clash Verge 或拿不到连接时显示「—」，不影响时延探测。

## 验证

```bash
uv run python -m compileall net_monitor
```

## 常见问题

1. **外网时延持续失败**：确认当前网络可以访问目标域名；若网络经代理，保持 `trust_env: true`，或检查系统代理设置。
2. **HTTPS 报证书错误**：内网自签证书可临时设置 `verify_tls: false`。
3. **托盘图标不可见**：部分 Linux 桌面需要状态栏扩展；无托盘时关闭窗口将直接退出。
4. **配置改了不生效**：确认修改的是「打开配置文件」指向的文件，然后执行「重载配置」。
5. **macOS 下代理不生效**：`trust_env: true` 只读取 `HTTP_PROXY`、`HTTPS_PROXY`、`ALL_PROXY` 等环境变量，不读取「系统设置 → 网络 → 代理」；需要在启动前导出环境变量（例如写进 `~/.zshrc`，或临时 `HTTPS_PROXY=http://127.0.0.1:7890 ./run.sh`）。
6. **macOS 全屏应用下看不到悬浮窗**：macOS 会把全屏应用放在独立 Space，普通浮动窗口不会跨 Space 显示；需要常驻时避免使用全屏，改用非全屏窗口。
