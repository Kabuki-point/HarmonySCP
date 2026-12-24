# desktop-ui 模拟器回归与真实 DeepSeek 链路（2026-12-24）

2026-12-24（Asia/Shanghai）。被测基线为 `feature/desktop-ui` 的 `750af32`（基于外部 Agent `10b2f5f` 和可信列表 `1a51d96`）。随后在本轮补验中发现并修复了处置记录列表刷新问题（局部源码修复，见 [2026-12-24 / 02](../changes/2026-12-24-02-recovery-record-refresh.md)），并在修复后的未签名 HAP 上复测。测试夹具和脚本都放在被忽略的 `build/` 目录。

## 环境与构建

- Windows 11、DevEco Studio 26.0.0.865；`hvigorw --mode module -p module=entry@default -p product=default assembleHap --no-daemon`：BUILD SUCCESSFUL，58 s 465 ms。
- 产物 `entry/build/default/outputs/default/entry-default-unsigned.hap`，13,655,375 字节；修复处置记录刷新后重新构建为 13,655,523 字节（`assembleHap` 11 s 461 ms）。`hdc install` 成功，`aa start` 后在 `Mate 90 Pro`（x86_64 / API 26，`127.0.0.1:5555`）上启动到连接页。保留既有 `READ_PASTEBOARD` 和未配置签名的告警；不是签名包。
- `hdc rport`：设备 `2224` → 主机 `23222`（合成运维 SSH）、`2225` → 主机 `23223`（终端/SFTP 夹具）、`2226` → 主机 `23224`（公钥夹具）、`18768` → 主机 `18768`（外部 Agent 服务）。

## 自动化检查

| 检查 | 实际结果 |
| --- | --- |
| `tests/ops/{assistant,external-agent,monitor,recovery,transport,trusted}.test.cjs` | 全部 PASS |
| `external-agent-http.test.cjs` | 需要外部环境变量；由 `run_cross_process.py` 带环境执行 |
| `run_cross_process.py` 四场景 | 全部 PASS：normal `recovered` / starts=1；health503 `health_failed` / starts=1；already-active 不调用模型、starts=0；dropped-after-start `unverified`、不重放 |
| `tests/agent` Python 单测 | 16 项 PASS |
| `external-agent-linux.test.cjs` | 需要真实 Linux/SSH/命令生成器环境变量，本轮未重跑 |

## 真实 DeepSeek + 模拟器 UI（合成 SSH 主机）

- 本机 `ops_agent.server --host 127.0.0.1 --port 18768`，只从仓库外读取模型 key 文件和本次生成的 Agent 访问令牌；未将 key/令牌写入日志、文档或仓库。
- 合成 SSH 服务 `build/agent-test/ops_ssh_server.py` 只回答产品 `ops_exec.cpp` 的固定命令：监控指标、服务状态、日志、进程、健康检查和一次 start；它不是真实 systemd 主机。
- 应用流程：核对指纹登录合成主机 → 运维助手 →「外部 Agent 调查与恢复」→ 填写 Agent 地址、服务 `demo.service`、健康 URL 和故障描述 → 核对授权范围 →「确认并授权一次」。
- 页面最终显示“本机核验：服务为 active，配置的 HTTP 健康检查通过。本次最多提交一次启动。”以及 Agent 摘要。
- 应用持久化的 Agent 记录：`state=done`、`outcome=recovered`；工具证据链全部 `ok=true`：

  `current_metrics → service_status → recent_logs → recover_service → service_status → health_check`

  初始服务状态 `inactive`，恢复后 `active`，健康检查返回 `200`；`recover_service` 证据只有一条。应用恢复记录为该次 `inactive → active`。
- 真实模型有非确定性：宿主机 `run_cross_process.py --live-key-file ...` 前两次运行未在 6 次工具预算内选择 `recover_service`，第三次通过（3 次模型调用，选 `recent_logs → processes → recover_service`）。验收演示应预留重试。
- 本轮合成 SSH 服务的 `status.json` 只在启动时写过初值，未在命令后刷新，因此没有独立的服务端 starts 计数文件；恢复结果以应用保存的证据和记录为准。

## desktop-ui 界面回归

| 范围 | 观察 |
| --- | --- |
| 密码登录与指纹确认 | 通过；显示主机指纹后才确认登录，连接后出现监控/助手入口 |
| 主机监控 | 显示 CPU 50.0%、可用内存 585.9 MiB / 总量 976.6 MiB、`eth0` 收发 69 B/s、采样时间和趋势图 |
| 运维助手手动检查 | 点击「检查主机」后显示“检查完成…”和 `E1 · current_metrics · 已观测` |
| 故障处置 | 合成服务当时为 active，生成建议后提示“服务已在运行，本次无需启动。业务健康状况仍需单独核实。” |
| 终端 | 打开终端，服务端记录 `pty_request`、`shell_request`、`input`；截图可见 `term-test$ hello`、`ran: hello` 和新的提示符；返回文件页后 SFTP 仍可用 |
| SFTP | 根目录显示 `sub`、`welcome.txt`；进入 `sub` 后通过「上一级」返回根目录成功 |
| 可信服务器列表 | 空状态显示“可信服务器（0）”并可展开；在指纹确认页填写别名 `term-lab`、点击「加入可信服务器列表」后显示“已匹配可信服务器：term-lab”；Preferences 中写入 `127.0.0.1:2225` 的条目，拒绝后重连同指纹仍命中 |

## 公钥登录

- 启动 `tests/ssh-gui/key_server.py`（宿主机 `23224`，主机指纹 `SHA256:TyhbgSoOqdWOeItoILYs8QdzlWrCM2b/dNlCpJ+nXrA`），并将服务生成的允许私钥通过 `hdc file send` 放到模拟器用户目录 `Docs/client_allowed.pem`。
- 应用切换到「私钥」认证，端口 `2226`，通过系统文件选择器（浏览 → 我的手机）选择 `client_allowed.pem`；界面显示 `client_allowed.pem`、`PEM RSA`、“私钥已读入，认证后立即清除”。
- 点击「连接服务器」→ 显示主机指纹并确认 → 进入已连接状态。服务端事件为 `accepted → handshake_done → key_offered allowed → auth_success`。
- 认证后应用自动清空私钥选择（恢复为「选择私钥文件」）；公钥会话下 SFTP 面板可见 `welcome.txt`。

## 补充回归（修复后的 HAP）

### 可信服务器不一致、显式更新与移除

- 重启终端/SFTP 夹具后新主机指纹为 `SHA256:V6YL1MSW0DTzP50ReOJL3HL80cBJ83D1VKXKq1h1QC0`，已保存的 `term-lab` 记录仍为旧指纹。
- 重连后显示“警告：当前指纹与可信记录不一致。可信记录不会被自动更新…”，此时读取 Preferences 确认旧指纹仍在，未自动覆盖。
- 点击「指纹已核对，更新可信记录」后显示“已匹配可信服务器：term-lab”，Preferences 中指纹变为新值、`confirmedAt` 更新。
- 拒绝并断开后展开列表、点击「移除」：显示“可信服务器（0）”“暂无可信服务器…”，Preferences 条目变为 `[]`。

### V2 / V3 异常分支

| 场景 | 实际观察 |
| --- | --- |
| `missing.service` | assistant `service_status · 受限`：`服务不存在` |
| `unsupported.service` | assistant `service_status · 受限`：“主机不支持 systemd 或未提供相应工具” |
| `nostart.service` | 服务状态证据 `CanStart=no`，故障处置页提示“该服务不允许启动，请检查服务定义和账号权限” |
| `logs-denied` | assistant `recent_logs · 受限`：“当前账号权限不足，日志可能不完整”（退出码 1） |
| `healthfail`（HTTP 503） | 预检 `inactive` → 确认启动 → 复查 `active`；最终“服务已启动，健康检查未通过，业务恢复仍待核实。” |

### V1 连续监控、终端与 SFTP

- 监控从 `8:07:06` 连续推进到 `8:10:16`（每分钟读取到 `8:08:16`、`8:09:16`、`8:10:16` 的采样时间），CPU 为 50%。
- 离开监控打开终端，发送 `v1test` 后截图可见 `term-test$ v1test`、`ran: v1test` 和新提示符；说明合成夹具的 PTY/shell 在该会话下可用。
- 返回文件页后 SFTP 根目录显示 `welcome.txt`；再回到监控后采样时间继续更新到 `8:11:43`，随后读到 `8:11:53`、`8:11:57`，页面显示“本次会话覆盖 5 分钟”。
- 未做大文件传输；未直接量化曲线缺口点数，只确认了离开/返回后的采样恢复。

### 修复：处置记录列表刷新

- 在 `healthfail` 结束后的同一页面，主提示和持久化的记录已为正确结果（`after=active`、健康检查未通过），但记录卡片仍显示 `inactive → 未知 / 待核实`；切到「运维助手」再回「故障处置」后才显示正确。
- 修复 `entry/src/main/ets/components/RecoveryPanel.ets` 的 `ForEach` 键：由 `record.id` 改为 `record.id + '|' + record.after + '|' + record.outcome`，使同一条记录从“待核实”更新为终态时重新渲染。
- 重新构建并安装后，再次在 `healthfail` 场景确认启动：页面最终结果出来后，列表立刻显示“inactive → active / 服务已启动，健康检查未通过，业务恢复仍待核实。”，无需切页。

## 继续补验（2026-12-24 晚）

- **V2 手动检查（同一连接）**：在运维助手对 `demo.service` 依次执行「高占用进程」「近期日志」「检查服务」，得到 `E1 · processes · 已观测`、`E2 · recent_logs · 已观测`、`E3 · service_status · 已观测`。
- **V3 取消**：在 `demo.service` 预检为 inactive、进入确认状态后点「取消」，显示“已取消处置，没有提交启动操作。”，未产生启动。
- **V3 确认过期**：重新生成恢复建议并等待约 65 秒，再点击确认，显示“确认已失效，请重新检查当前连接。”，未提交启动。
- **SFTP 下载 -> 保存 -> 上传闭环**：
  - 选中 `welcome.txt` →「下载文件」→ 等待“下载完成，可保存到设备” →「保存下载文件」；
  - 在系统保存选择器选“我的手机” → `Download` → 文件名 `welcome.txt` → 点击右上角勾选；
  - 应用提示“文件已保存到设备”；随后重新打开文件选择器，在 `Download` 中看到 `welcome.txt`（26 B）；
  - 在 SFTP 根目录点「选择上传文件」，从 `Download` 选择刚才的文件，进入 `sub` 目录后点「上传到当前目录」；
  - 远端 `sub` 列表出现 `welcome.txt`（26 字节）；本机夹具中的源文件与上传文件 SHA-256 均为 `9f816e8abf81b66043d58af5fbedeed3de528e49fa3a0ce6c16206e473b3d3d4`，大小 26 字节一致。
  - 测试夹具最初缺少 SFTP `rename`，上传提示“无法发布远端文件…”并留下 `.harmonyscp-*.part`；在 `build/agent-test/ops_ssh_server.py` 补齐 `rename` 后上传成功（夹具源码，不在版本控制内）。
- **公钥被拒**：将 `client_denied.pem` 放入模拟器 Docs，选私钥后连接公钥夹具并确认指纹；服务端记录 `key_offered → denied → auth_failed`；应用顶部显示“连接失败”以及“服务器拒绝该私钥：请确认公钥已加入服务器 authorized_keys，且用户名正确”。
- **密码错误**：以错误密码连接并确认指纹后，顶部显示“密码认证失败（错误码 -18）：请检查凭据及服务器是否启用密码登录”。

## 未验证 / 限制

- 不是真实 Linux systemd 主机：本轮 SSH 为合成 Paramiko 夹具。队友此前用 OpenSSH 适配做过真实 Linux/systemd/HTTP/真实 DeepSeek 的业务层验证（见 [外部 Agent 验证](external-agent.md)），但那不是设备 UI/NAPI 端到端验收。
- 未验证 Ed25519、带口令私钥、ARM64 真机和签名 HAP；V3 的 start 后断线未在本轮新 UI 上重跑（此前跨进程外部 Agent 测试覆盖 dropped-after-start）。
- SFTP 本轮通过了 `welcome.txt` 下载保存与上传闭环，但未测大文件、取消传输、断线中断、同名冲突、重命名/删除等；V2 模型不可用/超时仍未在新 UI 上复测。
- 真实模型只验证了一个受控闭环，不代表回答质量、注入评估或生产可用性。

## 复现要点

```powershell
# 自动化（DevEco 自带 Node/TypeScript；python 使用项目虚拟环境）
$env:HARMONYSCP_TYPESCRIPT='D:/DevEco Studio/tools/ohpm/node_modules/typescript/lib/typescript.js'
& "D:/DevEco Studio/tools/node/node.exe" tests/ops/monitor.test.cjs
& build/venv/Scripts/python.exe -m unittest discover -s tests/agent -p 'test_*.py' -v
& "D:/DevEco Studio/tools/node/node.exe" tests/ops/assistant.test.cjs
# external-agent-http.test.cjs 必须由 run_cross_process.py 提供 HARMONY_AGENT_TEST_URL/TOKEN
& build/venv/Scripts/python.exe tests/agent/run_cross_process.py --node "D:/DevEco Studio/tools/node/node.exe"

# 模拟器构建/安装
hvigorw.bat --mode module -p module=entry@default -p product=default assembleHap --no-daemon
hdc -t 127.0.0.1:5555 install entry/build/default/outputs/default/entry-default-unsigned.hap
```

模拟器和本机测试服务仍在本轮会话中运行；测试夹具、生成的 SSH 主机密钥、模拟器用户目录中的测试私钥和 `summary_check.txt` 均不是版本控制交付物。相关改动记录见 [2026-12-24 / 01](../changes/2026-12-24-01-desktop-ui-regression.md)、[02](../changes/2026-12-24-02-recovery-record-refresh.md)、[03](../changes/2026-12-24-03-desktop-ui-more-regression.md)。
