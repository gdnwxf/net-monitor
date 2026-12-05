# Clash Verge TUN 模式下内网域名访问配置

> 更新：2026-12-05  
> 环境：Windows 10 21H2、Clash Verge Rev 2.4.7（mihomo v1.19.21）

## 1. 背景

开启 Clash Verge 的 **TUN 模式**后，以下类型的内网域名在浏览器、Python 工具、net-monitor 中解析失败：

```
getaddrinfo failed  ([Errno 11001])
```

不开启 TUN 时正常。

## 2. 根因

- TUN 开启后，Windows 的 53 端口同时被 **ICS（SharedAccess）** 和 mihomo 监听。
- ICS 对部分内网域名的 UDP DNS 查询直接返回 **REFUSED**（`rcode=5`），系统解析器拿到失败结果，因此 `getaddrinfo` 报错。
- 同一域名通过 **TCP 53** 查询 mihomo 正常（`rcode=0`），mihomo 的 DoH nameserver-policy 能解析出真实 A 记录。
- ICS 服务由系统按需触发，`taskkill` 后会被 SCM 立即重启；不重启系统无法将其禁用，因此不适合从系统 DNS 层面解决。

## 3. 解决思路

让这些域名**不再走系统代理的「绕过列表」**，而是交给 mihomo 解析，并用 `DIRECT` 规则保持原来的直连出口：

1. 应用请求通过系统代理（`127.0.0.1:7897`）发给 mihomo，请求里带的是域名，不经过 Windows DNS。
2. mihomo 用 `nameserver-policy` 里的 DoH 解析域名。
3. 命中 `DOMAIN-SUFFIX,...,DIRECT` 规则后由 mihomo 直连，出口与原来一致（只是解析路径变了）。

> 说明：Clash Verge Rev 2.4.7 的全局扩展 `Merge.yaml` **不支持**顶层 `prepend-rules`（该键会原样写入生成配置，mihomo 忽略），因此规则写入当前订阅的「规则增强」文件。

## 4. 修改内容

配置文件目录：

```
%APPDATA%\io.github.clash-verge-rev.clash-verge-rev
```

### 4.1 规则增强文件 `profiles/r5L8rds3kPRl.yaml`

`profiles.yaml` 中当前订阅 `R5v7vmZNGAJ9` 的 `option.rules` 指向该文件。在 `prepend` 中增加以下规则：

```yaml
prepend:
  # TUN 下 ICS 会抢答这些域名的 UDP DNS(REFUSED)，交给 mihomo 解析并直连
  # 以下 17 个公司内网域名以 xxxx.com 占位，实际配置时按域名逐条添加
  - 'DOMAIN-SUFFIX,xxxx.com,DIRECT'
  - 'DOMAIN,linuxdo.org,DIRECT'
  - 'DOMAIN,invite.linuxdo.org,DIRECT'
  - 'DOMAIN-SUFFIX,adjust.com,DIRECT'
  - 'DOMAIN,xxxx.com,DIRECT'
  - 'DOMAIN-SUFFIX,larksuite.com,DIRECT'
append: []
delete: []
```

（前 17 个内网域名为本次新增，以 `xxxx.com` 占位；最后 5 条为原有规则。）

### 4.2 `verge.yaml`

```yaml
enable_tun_mode: true
```

`system_proxy_bypass` 中删除 17 个公司内网域名（含此前 2 个；以下以 `xxxx.com` 占位，实际按原条目逐条删除）：

```
xxxx.com（共 17 项，按实际内网域名逐条填写）
```

同时修正原来的拼接错误：`api.commandcode.ai*.xxxx.com` → `api.commandcode.ai`（两段之间缺分号）。

## 5. 生效方式

修改文件后需要让 Clash Verge 重新生成并加载配置：

- 退出 Clash Verge（托盘 → 退出），再启动；或
- 在 Verge 界面切换/重新应用一次当前订阅。

重启后确认：

```powershell
# TUN 适配器
Get-NetAdapter Mihomo | Select-Object Name, Status

# 生成配置里包含 DIRECT 规则
Select-String -Path "$env:APPDATA\io.github.clash-verge-rev.clash-verge-rev\clash-verge.yaml" `
  -Pattern 'DOMAIN-SUFFIX,xxxx.com,DIRECT'

# 系统代理绕过列表不再包含这些域名
(Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings').ProxyOverride
```

## 6. 验证结果（2026-12-05）

| 项目 | 结果 |
| --- | --- |
| TUN 适配器 | `Mihomo` Up |
| 生成配置规则 | `rules:` 顶部包含 17 条 DIRECT |
| mihomo 运行时 | `/rules` 共 88 条，含上述规则 |
| ProxyOverride | 已不含上述 17 个域名 |
| net-monitor 探测 | 内网 302 888ms、外网 200 295ms、跳板机 301 1245ms，全部可达 |
| 跟随后重定向 | 内网域名 → 200（`/users/sign_in`）；跳板机域名 → 200（`/user/login/`） |

## 7. 回滚

恢复 `verge.yaml` 和 `profiles/r5L8rds3kPRl.yaml` 到修改前的备份即可，例如本次备份：

```
C:\Users\C018\AppData\Local\Temp\nm-verify\backup-20261205-233236\
```

重启 Clash Verge 后生效。

## 8. 已知限制

1. **不走系统代理的程序仍会失败。** 这类程序直接调用 `getaddrinfo`，系统 DNS 仍被 ICS 以 REFUSED 抢答。要让这类程序可用，需要让它走代理（`HTTP_PROXY`/`HTTPS_PROXY=http://127.0.0.1:7897`），或在公司网络/VPN 内运行。
2. **站点自身的访问策略不在本配置范围内。** 2026-12-05 实测某内网生产环境域名（`https://xxxx.com`）：
   - DNS 已修复：可解析到 Cloudflare 地址 `104.21.60.168` / `172.67.198.108`；
   - 但直连和经代理访问均被 Cloudflare WAF 拦截（`403 Sorry, you have been blocked`，Edge 无头浏览器结果相同）；
   - 这属于站点侧 IP/地区/白名单策略，需要公司网络、VPN 或跳板机环境，或由站点管理员放行。
3. **DNS 记录变化。** 这些域名由公共 DoH 解析，若记录变更，mihomo 会按 TTL 自动更新，无需改配置。

## 9. 域名清单与原因

| 域名 | 处理 | 原因 |
| --- | --- | --- |
| 跳板机域名（以 `xxxx.com` 占位） | DIRECT + 移出绕过 | TUN 下系统 DNS REFUSED |
| 内网域名（以 `xxxx.com` 占位） | DIRECT + 移出绕过 | TUN 下系统 DNS REFUSED |
| 其余 15 个内网域名（以 `xxxx.com` 占位） | DIRECT + 移出绕过 | `getaddrinfo` 逐个实测失败（REFUSED） |

判定依据：对 `Merge.yaml` 中 `fake-ip-filter` / `nameserver-policy` 的域名逐个执行 `socket.gethostbyname`，失败的 15 个域名全部纳入；公共可正常解析的域名（如 `cn.bing.com`、`larksuite.com`、`api.commandcode.ai`）未改动。
