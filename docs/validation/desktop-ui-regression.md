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

### P1 追加补验（2026-12-24 晚）

- **V3 start 后断线**：夹具 `drop-after-start` 在 start 执行后主动断开传输。应用回到连接页；重连进入故障处置，记录显示“inactive → 未知 / 操作或复查中断，结果待核实。重连后先查询服务，不会自动重放。”；点击「仅复查当前状态」得到“当前服务状态：active；业务健康状况仍待核实。”，未自动重放。
- **SFTP 同名上传保护**：根目录已有 `welcome.txt` 时再次上传同名文件，显示“无法发布远端文件，目标可能已存在，请检查路径或更换文件名，远端可能有临时文件残留”，原文件未覆盖。
- **SFTP 目录操作**：新建 `p1folder`、重命名为 `p1renamed`、删除该空文件夹，界面与主机 `sftp-root` 目录一致。夹具最初缺少 `mkdir/rmdir/remove`，补齐后通过（build 夹具，不入库）。
- **V2 模型不可达**：端点 `https://127.0.0.1:1/v1/chat/completions`，点击「向模型提问」后显示“调查未完成：模型暂不可用或响应无效，请核对模型配置后重试。已取得的检查结果仍可查看。”。此后手动点「检查主机」仍成功，出现 `E2 · current_metrics · 已观测`。注意：`ask()`/`investigate()` 会先清空 `evidence`，所以提问前的手动 E1 不保留——提示文案的“已取得”只适用于本次调查内已取得的证据；该差异已记录，未修改应用代码。
- **后台断线**：模拟器锁屏使应用进入后台（`EntryAbility.onBackground` 调用 `ssh.disconnect()`），解锁后页面显示“连接已断开 / 准备连接”，需要重新输入密码。

### P1 续补验（2026-12-25）

- **V1 异常模式（合成运维 SSH 夹具，同一会话）**：
  - `ops-denied`：助手检查服务得到 `E1 · service_status · 受限`；随后返回文件页，SFTP 仍能列出 `sub` 与 `welcome.txt` 等（该连接账号仅允许 SFTP、不允许 exec）。
  - `ops-timeout`：检查服务约 5 秒后返回 `E1 · service_status · 受限`，展开摘要：“检查超时；已停止等待，远端动作结果需重新查询\n”。
  - `ops-overflow`：恢复 normal 之外另测，返回 `E2 · service_status · 受限`，展开摘要：“检查输出超过 64 KiB，结果已丢弃；请缩小检查范围\n”。
- **V3 确认过期后重新预检/确认**：生成建议后等待约 65 秒点击确认，显示“确认已失效，请重新检查当前连接。”；再次点击「指定该服务并生成恢复建议」并确认，服务启动成功并显示“服务已启动，配置的 HTTP 健康检查通过，业务已恢复。”，执行前 `inactive` → 复查 `active`；记录卡片同页正确。
- **SFTP 边界文件（先建立 fixture 文件并刷新）**：
  - `中文 文件.txt`：下载→保存到设备 Download（“文件已保存到设备”）→系统选择器我的手机/Download 选回→在 `/sub` 上传（“文件已上传”）；两侧 40 字节，SHA-256 均为 `c1a7c377299ccc0da6ca9d5b21f42afc4c046cb578e6ca52ca4aabcd905c896f`。
  - `empty.txt`：下载→保存→上传到 `/sub`，两侧均 0 字节。
  - `big.bin`：2 MiB（2,097,152 字节）下载→保存→上传到 `/sub`，两侧 SHA-256 均为 `e1ed4122bb2fbb9adde119e334c0d81cced8eedc139a3b218bc63912ba600318`，大小一致。
  - 导航：在路径输入框填 `/sub` 后点「前往」可进入（界面路径显示 `//sub`）、「上一级」回根目录、再次前往与「刷新」均成功。
- **终端功能键（合成 PTY 夹具；服务端记录字节）**：
  - 打开终端：服务端收到 `pty_request xterm-256color 80x24`、`shell_request`，随后收到应用发出的首次 `resize 42x25`。
  - 在底部输入框输入 `hello` 点「发送」：服务端记录 `line hex=68656c6c6f`。
  - 清空后点击 `Ctrl+C`：服务端记录 `interrupt hex=`，终端仍保持连接。
  - 依次点击 `Tab`、`Esc` 后点空草稿「发送」（即回车）：`line hex=091b`（Tab=09、Esc=1b）。
  - 横向滑动自定义键盘栏，依次点击四个方向键图标后回车：行字节包含 `1b5b41`、`1b5b42`、`1b5b44`、`1b5b43`（↑ ↓ ← →）；该行首额外 `7e` 来自滑动时误触 `~` 键。
- **公钥认证（Ed25519 / 带口令 / 非法格式）**：
  - 测试密钥为在 build/ssh-gui 生成的合成 Ed25519 钥（无口令 `client_ed25519`；带口令 `client_enc`）与 `invalid_key.txt`，复制到模拟器 Docs；公钥 SSH 夹具 `tests/ssh-gui/key_server.py` 扩展为可额外接受对应 `.pub`，并补 SFTP `SizedHandle/rename/mkdir/rmdir/remove` 后重启；先用本机 Paramiko 验证夹具接受两把钥、拒绝 `client_denied`。
  - 无口令 Ed25519：选钥后提示“私钥已读入，认证后立即清除”；确认指纹登录成功，服务端 `key_offered allowed → auth_success`；认证后应用清空私钥选择。该会话下 SFTP：进入 `/sub` 下载 `nested.txt`→保存→选择该文件→上传到根目录 `/`（显示“文件已上传”），两侧均 7 字节，SHA-256 均为 `370a8c04b8a65bb4494275eec227f1b694db04c76da6b0b8ae88ed1ab19790a3`。
  - 带口令 Ed25519：选钥后提示“该私钥已加密，请填写口令”。填错误口令并确认指纹后显示“私钥无法解析，请确认文件为未加密的 OpenSSH 或 PEM 私钥，且口令正确”；服务端只看到 `accepted 4 → handshake_done 4 → closed 4`，没有 `key_offered`（本地解密失败，未进行公钥认证）。重新选钥、填正确口令并确认指纹后登录成功，服务端 `accepted 5 → handshake_done 5 → key_offered allowed → auth_success`，认证后选择被清除。
  - 非法格式：`invalid_key.txt` → “无法识别该私钥格式，支持 OpenSSH 与 PEM”；`fake_putty.ppk` → “不支持 PuTTY 格式，请先转换为 OpenSSH 私钥”。
- **登录失败路径（终端 SSH 夹具 2225，随机测试密码从本地忽略文件读取，未写入日志）**：
  - 拒绝指纹：出现指纹确认页后点「拒绝并断开」，服务端仅记录 `accepted → handshake_done → closed`，**没有 `password_attempt` 或 `auth_success`**；应用回到连接表单且密码字段被清空。
  - 取消握手（夹具模式 `stall`，接受 TCP 但不做 SSH 握手）：显示「取消连接」，点击后回到连接表单；服务端 `accepted 2 → closed 2`，无认证事件。（应用未显示单独的“已取消”提示文案。）
  - 端口不可达：连接设备 2227（未转发）显示“连接失败 / 服务器拒绝连接或网络不可达”。
  - 服务端主动关闭（夹具模式 `remote-close`）：连接并确认指纹后服务端先 `password_attempt → auth_success → server_close → closed`；应用显示“连接失败 / 服务器连接已关闭”。随后夹具模式已恢复 `normal`。

### V2 超时/取消与外部 Agent 取消/错误令牌（2026-12-25 续）

- **V2 模型取消**：启动只接受 TCP、不返回 TLS 响应的静默测试服务（主机 `127.0.0.1:18444`，经 `hdc rport` 将设备 `2444` 转发到主机 `18444`），把模型端点配置为 `https://127.0.0.1:2444/v1/chat/completions`（模型名 `deepseek-flash`，占位密钥）。点「向模型提问」后界面显示“正在根据只读证据调查…”且按钮变为「取消调查」；点击「取消调查」显示“调查已取消，已取得的检查结果保留。”，按钮恢复「向模型提问」。
- **V2 模型超时**：同一静默端点再次提问且不取消，约 13.9 秒后请求自动结束，显示“调查未完成：模型暂不可用或响应无效，请核对模型配置后重试。已取得的检查结果仍可查看。”，按钮恢复「向模型提问」。
- **外部 Agent 授权前取消**：在外部 Agent 面板填写有效本地 Agent 地址 `http://127.0.0.1:18768/v1`、真实访问令牌（从仓库外令牌文件读取，未写入日志）、服务 `demo.service`、健康 URL 与问题。点「核对授权范围」后显示确认页及「确认并授权一次 / 取消授权」；点「取消授权」显示“已取消，未创建任务。”，令牌字段清空，其余表单保留；该次未新增任务记录。
- **外部 Agent 令牌错误**：保持有效地址、服务、健康 URL 与问题，将令牌改为长度合法的错误令牌并核对授权范围，再点「确认并授权一次」。约 0.5 秒后界面回到表单并显示“自动任务已停止，已有证据保留；已开始的操作结果待核实，请仅复查，不会自动重放。”，令牌字段清空。读取应用 Preferences `ops_agent_records` 共 2 条，其中新记录 `id=10-1798179023599-1` 为 `state=failed, outcome=unverified, evidence_len=0`，旧的成功记录 `id=1-1798111496627-1`（`done/recovered`）仍在。另用错误令牌直接请求本地 Agent 服务 `POST /v1/runs` 得到 `401 {"error":"unauthorized"}`。
- **外部 Agent 运行中取消（早期取消）**：填入有效令牌核对并「确认并授权一次」后约 0.3 秒，按钮为「取消任务」；点击后 0.4 秒显示“自动任务已停止，已有证据保留；已开始的操作结果待核实，请仅复查，不会自动重放。”，最终按钮恢复「核对授权范围」、令牌字段为空。等待清理后回传 `ops_agent_records` 共 3 条：本次记录 `id=10-1798179308458-2` 为 `state=cancelled, outcome=unverified`，`evidence` 有 4 项：`current_metrics`、`service_status`、`recent_logs`、`processes`，**不含 `recover_service`**（`service_status` 为 inactive，因为运维夹具在终端测试时重启过），故没有启动重放。取消发生在 start 提交之前，未覆盖“先提交 start 再取消”的分支。
- **外部 Agent 中断/重启历史**：填写有效令牌并核对后，用直接点击「确认并授权一次」再约 120ms 执行 `aa force-stop com.example.har_scp` 强杀应用。强杀后读取 `ops_agent_records` 共 4 条，新记录 `id=10-1798179679874-3` 为 `state=running, outcome=pending, evidence_len=0`。重新拉起应用（表单回到空白默认值）、重新登录运维夹具 2224 并打开助手→外部 Agent 面板：页面默认提示“填写任务后先核对授权范围。仅在确认后联系 Agent。”，没有「取消任务」运行按钮，只有「核对授权范围」；任务历史显示 `demo.service · unverified`，展开/提示文字为“上次自动任务未完成，结果待核实；仅复查，不自动继续或重放。”。重新打开面板后 Preferences 中的记录仍为 `running/pending`：`AgentJournalStore.open()` 只在内存副本把 `running` 标为 `interrupted`，未立即 `put/flush`（后续保存新记录时会随内存数组一起落盘）；UI 显示为 `unverified`，且未自动继续调查或重放启动。
- **SFTP 取消传输**：在夹具根目录放置 `huge.bin`（71,303,168 字节），选中并点「下载文件」后传输进行中界面出现「取消传输」按钮；立即点击后显示“传输已取消”。随后按钮「下载文件 / 重命名 / 删除 / 刷新」等恢复 enabled，界面无「保存下载文件 / 丢弃下载」按钮，远端 `huge.bin` 仍在列表中。

### P1 续补验（2026-12-25 下午）

- **SFTP 传输中断线与重连重试**：开始 `huge.bin` 下载并确认出现「取消传输」后，终止运维 SSH 夹具的两个 Python 进程（连接被强制断开）。应用回到连接页并显示“传输期间 SSH 连接已断开”；连接页同时显示“可信服务器（2）”。重启运维 SSH 夹具、填入密码并确认指纹（指纹页显示“已匹配可信服务器：lab-alpha-new”）；登录后刷新 SFTP 列表，重新选中 `huge.bin` 下载，约 6.2 秒完成并出现保存/丢弃按钮；点击「丢弃下载」显示“已丢弃下载文件”，随后下载/重命名/删除等按钮恢复 enabled。
- **V1 监控离开后停止采样与缺口量化**：运维夹具新增 `monitor-events.log`（每次 `__OS__` 监控 exec 记录时间戳）。进入「主机监控」12 秒内记录 3 次采样（t≈0、+5、+10 秒）；离开监控前累计 8 次调用；在文件页停留 16 秒期间新增调用 **0**（Δ=0），确认离开后采样停止。重进监控后首个采样距离开前最后采样 **44.38 秒**（超过 10 秒连续阈值，`MonitorStore` 会插入 gap 样本而不补零），随后采样间隔恢复约 5 秒（4.89/5.11/5.10 秒）；重进后界面从“本次会话覆盖 不足 1 分钟”更新为“本次会话覆盖 1 分钟”，采样时间更新到 2:34:12 PM。
- **V1 切换主机后样本/趋势/记录隔离**：主机 A（运维夹具 2224，指纹 `kUPveo…`）监控曾显示“本次会话覆盖 1 分钟”；断开后连接主机 B（终端夹具 2225，指纹 `tMGM…`，仅 SFTP 不允许 exec），打开监控显示“采样时间：尚未采样”“本次会话覆盖 不足 1 分钟”、CPU `—`，提示“服务器拒绝 SSH 命令执行；仅允许 SFTP 的账号无法使用主机检查”；在 B 期间运维夹具 monitor 日志新增 **0**。B 的故障处置页仅有“本机最近处置记录（最多 30 条）”标题，无主机 A 的处置记录条目；B 的外部 Agent 面板“当前主机的任务记录”下无主机 A 的 `demo.service · unverified` 条目。再次切回 A 并确认可信匹配 `lab-alpha-new` 后，打开监控显示新的“采样时间：2:41:54 PM”“本次会话覆盖 不足 1 分钟”，3 秒后采样时间推进到 2:41:59 PM，旧 1 分钟趋势未复用。源码对照：`MonitorStore.setContext` 按 connectionId/host/fingerprint 清空；`RecoveryPanel` 记录列表与 `ExternalAgentPanel.history()` 均按 host+fingerprint 过滤。
- **可信服务器：更新别名、多条目、IPv6 字面量与上限**：
  - 设备 UI：连接主机 A 2224 的指纹确认卡片填入别名 `lab-alpha` 点「加入可信服务器列表」→ 提示“已加入可信服务器列表，下次连接且指纹一致时会标注可信来源”，卡片变为“已匹配可信服务器：lab-alpha”；再填新别名 `lab-alpha-new`，出现并点击「更新可信别名」→ 卡片显示“已匹配可信服务器：lab-alpha-new”。连接主机 B 2225 的指纹页填入 `term-beta` 并加入可信列表后成功登录。回传 `trusted_servers` Preferences 共 2 条：`term-beta@127.0.0.1:2225`（`SHA256:tMGM…`）与 `lab-alpha-new@127.0.0.1:2224`（`SHA256:kUPveo…`）；断开连接页可见“可信服务器（2）”；之后重连 A/B 的指纹页分别显示匹配别名。
  - 注册表规则（本机 Node 补充断言，不改应用源码）：`::1`、`2001:DB8::ABCD` 可被接受并被规范化为小写 `2001:db8::abcd`；端口是键的一部分；`serialize/parse` 往返保留 IPv6；连续插入 55 条后长度为 50，再插入仍为 50。另尝试在设备连接页把主机设为 `::1`、端口 2224（对应运维夹具的 HDC rport），点「连接服务器」后显示“连接失败 / 服务器拒绝连接或网络不可达”，未到达指纹页（该转发/模拟器 IPv6 不可用）。设备 UI 仅实测 2 条可信条目，未逐一填充 50 条。
- **Windows 自动化复跑**：使用 DevEco 自带 Node/TypeScript 与项目 venv 复跑：`tests/ops/{assistant,external-agent,monitor,recovery,transport,trusted}.test.cjs` 全部 PASS；`python -m unittest discover -s tests/agent -p 'test_*.py'` 16 项 OK；`tests/agent/run_cross_process.py --node ...` 四场景 PASS（normal `recovered`/starts=1、health503 `health_failed`/starts=1、already-active `already_active`/starts=0、dropped-after-start `state=failed/outcome=unverified`/starts=1）。`tests/ops/external-agent-linux.test.cjs` 需要真实 Linux 环境，本轮未运行。
- **外部 Agent mock 故障分支与 start 提交后取消**：在 `build/agent-test/mock_agent.py`（忽略目录）搭建 HTTP/1.1 mock，按 `ExternalAgentHttp` 协议响应 `/v1/runs`、`/v1/runs/{id}/advance`、`/v1/runs/{id}/cancel`；经 `hdc rport tcp:18770 tcp:18770` 供设备访问 `http://127.0.0.1:18770/v1`，占位令牌 26 字符（非真实凭据）。
  - **start 提交后取消**：normal 模式驱动 `A1 service_status → A2 recover_service`，A2 advance 暂停等待取消。界面出现“本机核验：已消费一次启动授权，服务恢复仍待复查。已完成 recover_service；任务尚未结束。”且按钮为「取消任务」；点击后界面显示“自动任务已停止，已有证据保留；已开始的操作结果待核实；请仅复查，不会自动重放。”。mock 日志：创建 → A1 advance → A2 advance（14:49:52）→ cancel（14:49:56，收到两次 cancel 请求，唤醒等待中的 advance）。回传 `ops_agent_records`：新记录 `7-1798181389190-1` 为 `state=cancelled, outcome=unverified`，2 条证据为 `service_status`、`recover_service`。回传 `ops_recovery_records`：基线 11 条 → 12 条，新增 `7-1798181389800`，`before=inactive, after=active, outcome=服务已启动，配置的 HTTP 健康检查通过，业务已恢复。`，说明 start 已在本机提交并成功，但外部 Agent 任务被取消后标为待核实，界面提示仅复查不重放。
  - **地址不可达**：端点改为未监听的 `http://127.0.0.1:18769/v1`（mock 日志无该请求）→ 重新核对并授权，约 5 秒内失败，界面回到表单显示“自动任务已停止，已有证据保留；…不会自动重放。”；新增记录 `7-1798181571323-5` 为 `failed/unverified/evidence 0`。
  - **超时**：mock `timeout` 模式对 `/v1/runs` 睡 25 秒；授权后约 **22.3 秒**失败（HTTP client readTimeout 20 秒加上轮询开销），界面同一停止提示；mock 日志记录收到 `POST /v1/runs mode=timeout`；新增记录 `7-1798181449710-2` 为 `failed/unverified/evidence 0`。
  - **异常响应**：`invalid-json` 模式对 `/v1/runs` 返回 HTTP 200 非 JSON 内容，约 3.6 秒失败；`http500` 模式返回 HTTP 500，约 2 秒内失败；两次 mock 日志均有对应请求记录，界面同一停止提示；新增记录 `7-1798181500124-3`、`7-1798181531577-4` 均为 `failed/unverified/evidence 0`。
  - 上述异常后回传 `ops_agent_records` 共 9 条，原本因强杀停在 `running/pending` 的 `10-1798179679874-3` 此时已随后续保存落盘为 `interrupted/unverified`，与 UI 显示一致。

## 未验证 / 限制

- 不是真实 Linux systemd 主机：本轮 SSH 为合成 Paramiko 夹具。队友此前用 OpenSSH 适配做过真实 Linux/systemd/HTTP/真实 DeepSeek 的业务层验证（见 [外部 Agent 验证](external-agent.md)），但那不是设备 UI/NAPI 端到端验收。
- 未验证 ARM64 真机和签名 HAP；Ed25519、带口令私钥、非法格式拒绝与公钥会话下 SFTP 上传下载已在本轮模拟器 + 合成 SSH 夹具通过（见上）。
- SFTP 已通过空文件/2 MiB 文件/中文空格文件名、同名上传保护、新建/重命名/删除、上一级/刷新/前往、下载中「取消传输」及传输中连接断开→重连重试→丢弃下载（`huge.bin` 71,303,168 字节）；未做大文件完整保存后的字节级校验（仅取消/丢弃路径）。
- 终端已通过 Ctrl+C、Tab、Esc、方向键与服务端字节核对；窗口尺寸只验证了打开时首次 `pty 80x24 → resize 42x25`，未验证运行中旋转/折叠/软键盘导致的再次 resize；本机 `aa/hidumper` 无旋转/改尺寸命令，尝试用 CUA 操作模拟器窗口时授权请求超时（未获准，未重试）。
- V2 不可达端点、静默端点超时约 13.9 秒、调查中「取消调查」已通过；当前调查内已取得工具证据后模型失败时的 UI 保留、真实模型回答质量仍未验证。“提问时会清空之前手动证据”的差异仍只记录。
- 外部 Agent 已通过授权前取消、错误令牌（`401` / `failed+unverified`）、运行中早期取消、start 提交后取消（`cancelled+unverified`，证据含 `recover_service`，处置记录 `inactive→active` 且无重放）、强杀重启后的中断历史、地址不可达、超时、invalid-json/http500 异常响应。上述均为本地 mock/夹具验证；真实外部 Agent 服务下仅做过此前 2026-12-24 的受控闭环。
- V1 主机切换后样本/趋势/处置记录/外部 Agent 历史隔离与离开后停止采样/缺口量化已通过（量化值见上）；可信服务器别名更新与两条目已通过，IPv6 地址字面量/50 条上限仅通过本机注册表断言，未做设备 IPv6 实连与 UI 50 条批量验证；Windows 上自动化复跑通过，但 `tests/ops/external-agent-linux.test.cjs` 未重跑。登录失败四条路径已通过。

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

2026-12-24 收工时曾终止所有后台测试服务并移除 HDC 反向端口转发；2026-12-25 续测时重新启动了模拟器、运维 SSH 夹具（23222）、终端夹具（23223）、外部 Agent 服务（18768）、本地 mock Agent（18770）及对应 HDC 转发（公钥夹具 23224 测试后已停；临时静默 TCP 与 2444 转发测试后已停/移除）。测试夹具、生成的 SSH 主机密钥、模拟器用户目录中的测试私钥和 `summary_check.txt` 均不是版本控制交付物。相关改动记录见 [2026-12-24 / 01](../changes/2026-12-24-01-desktop-ui-regression.md)、[02](../changes/2026-12-24-02-recovery-record-refresh.md)、[03](../changes/2026-12-24-03-desktop-ui-more-regression.md)、[04](../changes/2026-12-24-04-unverified-handover.md)、[05](../changes/2026-12-24-05-p1-additional-verification.md) 与 [2026-12-25 / 01](../changes/2026-12-25-01-p1-continued-verification.md)。
