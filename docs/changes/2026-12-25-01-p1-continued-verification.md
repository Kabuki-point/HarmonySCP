# 继续补验 P1：异常模式、公钥/带口令、终端功能键与登录失败路径

- 日期：2026-12-25（Asia/Shanghai）
- 执行者：DSH agent（lead）
- 关联：`feature/desktop-ui`（被测 HAP 由 `9c1bd25` 构建，为未签名 x86_64 模拟器包；`9c1bd25` 之后仅文档与测试夹具提交；本记录对应的文档和夹具随 2026-12-25 补验一并提交并推送）

## 需求与目的

继续按 [未验证事项移交说明](../validation/unverified-handover.md) 的 P1 清单，在当前模拟器、合成 SSH 夹具与真实 DeepSeek/外部 Agent 服务上，把可在本机环境覆盖的项目继续补测，并把实际结果、发现的行为差异与仍未验证项写入文档。

## 具体操作

### 环境恢复

- 模拟器已关机；用 `Emulator.exe -hvd "Mate 90 Pro" -path ... -imageRoot ...` 重新启动（`C:\Users\lenovo\AppData\Local\Huawei\Sdk` 为镜像根），等待 `hdc list targets` 返回 `127.0.0.1:5555`，重连后安装的未签名 HAP 仍可用。
- 重新启动合成运维 SSH（23222）、终端/SFTP（23223）、外部 Agent（18768）和 4 条 `hdc rport`（2224→23222、2225→23223、2226→23224、18768→18768）；终端夹具启动前清理过时的 `build/ssh-gui/credentials.json`。一次误将公钥夹具也绑定到默认 23222，已终止并改用 `SSH_GUI_HOST_PORT=23224`。

### 夹具扩展（主要在被忽略的 build/ 目录）

- `build/agent-test/ops_ssh_server.py`：
  - 新增 `ops-denied`（`check_channel_exec_request` 返回 False，但 SFTP 子系统照常可用）、`ops-timeout`（接受 exec 后 12 秒内不返回输出/退出码）、`ops-overflow`（输出超过 64 KiB）模式；
  - 为终端验证增加 `shell-events.log`，记录 pty_request/shell_request/resize、行字节 hex、Ctrl+C interrupt。
- `tests/ssh-gui/key_server.py`（受版本控制的测试夹具，已随本批补验提交并推送）：
  - 允许从 `build/ssh-gui/client_ed25519.pub`、`client_enc.pub` 追加接受 Ed25519 公钥（缺失时保持原行为）；
  - 增加 `SizedHandle` 与 SFTP `rename/mkdir/rmdir/remove`，支持 native 上传与目录操作验证。
- 用 Python `cryptography` 在 `build/ssh-gui/` 生成合成 Ed25519 私钥：`client_ed25519`（无口令）、`client_enc`（带口令，测试用口令不写入文档）、`invalid_key.txt`；通过 `hdc file send` 复制到模拟器 `/storage/media/100/local/files/Docs/`。
- `build/trust-test/sftp_edge.py` 为 UI 自动化辅助脚本（被忽略）：处理系统文件保存/选择器、前景/背景同名节点选择等，仅用于测试。

### 实际补测项目

1. **V1 异常模式**：在已连接的运维 SSH 会话中切模式并执行运维助手「检查服务」：
   - `ops-denied` → `E1 · service_status · 受限`；随后返回文件页，SFTP 仍列出 `sub`、`welcome.txt` 等（仅允许 SFTP 的主机，exec 被拒）。
   - `ops-timeout` → `E1 · service_status · 受限`，展开摘要“检查超时；已停止等待，远端动作结果需重新查询”。
   - `ops-overflow` → `E2 · service_status · 受限`，展开摘要“检查输出超过 64 KiB，结果已丢弃；请缩小检查范围”。
2. **V3 确认过期后再预检/确认**：`demo.service` 生成建议后等待约 65 秒再确认，提示“确认已失效，请重新检查当前连接。”；再次点击「指定该服务并生成恢复建议」并确认后成功启动，显示“服务已启动，配置的 HTTP 健康检查通过，业务已恢复。”，页面显示“执行前：inactive → 复查：active”，记录卡片同页正确。
3. **SFTP 文件边界**：先在 `build/agent-test/sftp-root` 放入 `empty.txt`（0 B）、`中文 文件.txt`（40 B）、`big.bin`（2 MiB），在界面刷新后：
   - 三者均可下载→保存到设备 Download→系统文件选择器选回→上传到 `/sub`；
   - 主机端源文件与上传文件大小/哈希一致：`中文 文件.txt` 40 B SHA-256 `c1a7c377299ccc0da6ca9d5b21f42afc4c046cb578e6ca52ca4aabcd905c896f`；`big.bin` 2,097,152 B SHA-256 `e1ed4122bb2fbb9adde119e334c0d81cced8eedc139a3b218bc63912ba600318`；`empty.txt` 两侧 0 B。
   - 路径输入 `/sub` →「前往」（界面路径显示 `//sub`）、「上一级」回根目录、再前往与「刷新」均成功。
4. **终端功能键**：在 ops PTY 夹具上用底部输入框/「发送」及自定义键盘栏操作；服务端 `shell-events.log` 记录：
   - 打开时 `pty_request xterm-256color 80x24`、`shell_request`，随后 `resize 42x25`；
   - `hello` → `line hex=68656c6c6f`；`Ctrl+C` → `interrupt hex=`，终端保持连接；依次 `Tab`、`Esc` 后发送空草稿（回车）→ `line hex=091b`；
   - 横向滑动键盘栏后按坐标点击四个方向键图标并回车 → 行字节包含 `1b5b41`、`1b5b42`、`1b5b44`、`1b5b43`（该行首另有滑动误触 `~` 产生的 `7e`，不影响四个序列的识别）。
5. **公钥认证（设备 UI + 公钥 SSH 夹具）**：
   - 无口令 Ed25519 → 选择器读入，确认指纹后登录成功；服务端 `key_offered allowed → auth_success`，认证后私钥选择被清空（恢复「选择私钥文件」）；
   - 该公钥会话内用 SFTP 下载 `/sub/nested.txt`→保存→上传到根目录 `/`（界面“文件已上传”），主机两端 7 B，SHA-256 `370a8c04b8a65bb4494275eec227f1b694db04c76da6b0b8ae88ed1ab19790a3` 一致；
   - 带口令私钥：识别为加密（提示“该私钥已加密，请填写口令”）；错误口令 → “连接失败 / 私钥无法解析，请确认文件为未加密的 OpenSSH 或 PEM 私钥，且口令正确”，服务端只有 `accepted 4 → handshake_done 4 → closed 4`，无 `key_offered`；正确口令 → 确认指纹后登录成功，服务端 `accepted 5 → handshake_done 5 → key_offered allowed → auth_success`；
   - 非法格式：`invalid_key.txt` → “无法识别该私钥格式，支持 OpenSSH 与 PEM”；`fake_putty.ppk` → “不支持 PuTTY 格式，请先转换为 OpenSSH 私钥”。
6. **登录失败路径（终端 SSH 夹具 2225；密码取自本地忽略的 credentials，未打印）**：
   - 指纹页点「拒绝并断开」→ 服务端 `accepted 1 → handshake_done 1 → closed 1`，无 `password_attempt`/`auth_success`；应用回连接表单，密码字段清空；
   - `stall` 模式下连接：显示「取消连接」，点击后回连接表单；服务端 `accepted 2 → closed 2`，无认证事件（未出现单独的“取消成功”提示文案）；
   - 端口 2227 未转发：显示“连接失败 / 服务器拒绝连接或网络不可达”；
   - `remote-close`：确认指纹认证后服务端主动断开，应用显示“连接失败 / 服务器连接已关闭”，服务端事件 `accepted 3 → handshake_done 3 → password_attempt 3 → auth_success 3 → server_close 3 → closed 3`。测试后模式恢复 normal。
7. **V2 模型超时/取消（下午续测）**：启动只接受 TCP、不回应 TLS 的静默测试服务（主机 127.0.0.1:18444，并新增 `hdc rport tcp:2444 tcp:18444`）；在运维助手把模型端点配置为 `https://127.0.0.1:2444/v1/chat/completions`、模型名 `deepseek-flash`、占位密钥。点击「向模型提问」后显示“正在根据只读证据调查…”且按钮变为「取消调查」；点「取消调查」显示“调查已取消，已取得的检查结果保留。”并恢复「向模型提问」。再次提问不取消：约 13.9 秒后自动结束，显示“调查未完成：模型暂不可用或响应无效，请核对模型配置后重试。已取得的检查结果仍可查看。”并恢复按钮。
8. **外部 Agent 授权前取消与错误令牌（下午续测）**：
   - 填写有效本地 Agent 地址 `http://127.0.0.1:18768/v1`、真实令牌（从仓库外文件读取，不输出/不写日志）、`demo.service`、健康 URL、问题；点「核对授权范围」出现「确认并授权一次 / 取消授权」；点「取消授权」显示“已取消，未创建任务。”，令牌字段清空，其余字段保留，未新增任务记录。
   - 重新填写表单并将令牌改为 `invalid-token-for-test-123456`（长度合法但错误），核对后点「确认并授权一次」。约 0.5 秒后回到表单，显示“自动任务已停止，已有证据保留；已开始的操作结果待核实，请仅复查，不会自动重放。”且令牌清空。回传并解析 `ops_agent_records`：共 2 条，新记录 `10-1798179023599-1` 为 `state=failed, outcome=unverified, evidence_len=0`，原有成功记录 `1-1798111496627-1`（`done/recovered`）保留。另用错误令牌直接 `POST http://127.0.0.1:18768/v1/runs` 得到 `401 {"error":"unauthorized"}`。
   - 再次以有效令牌核对并「确认并授权一次」，约 0.3 秒后按钮变为「取消任务」，立即点击；0.4 秒后提示“自动任务已停止，已有证据保留；已开始的操作结果待核实，请仅复查，不会自动重放。”，最终令牌清空、按钮恢复「核对授权范围」。清理后 `ops_agent_records` 共 3 条：新记录 `10-1798179308458-2` 为 `state=cancelled, outcome=unverified`，`evidence` 4 项（current_metrics、service_status、recent_logs、processes），不含 `recover_service`；即取消发生在 start 提交前，未发生启动重放。start 已提交后的取消分支随后由 mock Agent 验证（见第 15 条）。
   - **中断/重启历史**：有效令牌核对后用直接坐标点击「确认并授权一次」，约 120ms 后执行 `aa force-stop com.example.har_scp`。强杀后 `ops_agent_records` 共 4 条，新记录 `10-1798179679874-3` 为 `state=running, outcome=pending, evidence_len=0`。重新 `aa start` 应用（表单为空）、重登运维夹具 2224 并打开外部 Agent 面板：默认提示“填写任务后先核对授权范围。仅在确认后联系 Agent。”，仅有「核对授权范围」而无运行按钮；历史显示 `demo.service · unverified`，文案“上次自动任务未完成，结果待核实；仅复查，不自动继续或重放。”。操作后再次读取 Preferences，记录仍为 `running/pending`：`AgentJournalStore.open()` 只在内存副本把 `running` 标记为 `interrupted`，未立即 `put/flush`；UI 显示 unverified，未自动继续/重放；后续保存新记录时随内存数组落盘。
   - 操作注意：测试中一次在填入令牌后按 Back 使助手视图退回主页面，外部 Agent 面板状态丢失；重新打开后重填。最终采用填完字段后先滚动、不按 Back 的方式完成。
9. **SFTP 取消传输（下午续测）**：在 `build/agent-test/sftp-root` 生成 `huge.bin`（71,303,168 字节），刷新列表后选中并点「下载文件」；立即轮询按钮，第一次轮询已看到「取消传输」，点击后界面显示“传输已取消”。随后「下载文件 / 重命名 / 删除 / 刷新 / 新建文件夹」等按钮恢复 enabled，没有「保存下载文件 / 丢弃下载」按钮，远端 `huge.bin` 仍在。
10. **SFTP 传输中断线与重连重试（下午续测）**：再次开始 `huge.bin` 下载并确认出现「取消传输」后，强制终止运维 SSH 夹具的两个 Python 进程。应用回到连接页并显示“传输期间 SSH 连接已断开”，同时可见“可信服务器（2）”。重启夹具、填入密码并确认指纹（`已匹配可信服务器：lab-alpha-new`）；登录后刷新 SFTP，重新选中 `huge.bin` 下载，约 6.2 秒完成并出现保存/丢弃按钮；点击「丢弃下载」显示“已丢弃下载文件”，按钮恢复 enabled。
11. **V1 监控离开停止采样与缺口量化（下午续测）**：给运维夹具增加 `monitor-events.log`（`__OS__` 监控 exec 记录 epoch 时间戳）。进入主机监控 12 秒内记录 3 次调用（t≈0、+5、+10 秒）；离开监控前累计 8 次；在文件页停留 16 秒新增调用 0（Δ=0）；重进监控后首个采样距离开前最后采样 44.38 秒（>10 秒阈值，按 `MonitorStore` 逻辑插入 gap 样本而不补零），之后恢复约 5 秒一次（4.89/5.11/5.10 秒）；界面覆盖从“不足 1 分钟”更新为“1 分钟”，采样时间到 2:34:12 PM。
12. **V1 切换主机隔离（下午续测）**：主机 A（2224，指纹 `kUPveo…`）监控曾覆盖 1 分钟；切到主机 B（终端夹具 2225，指纹 `tMGM…`，仅 SFTP、不支持 exec；可信匹配 `term-beta`）后打开监控：显示“采样时间：尚未采样”“本次会话覆盖 不足 1 分钟”、CPU `—`、提示“服务器拒绝 SSH 命令执行；仅允许 SFTP 的账号无法使用主机检查”，期间运维夹具 monitor 日志新增 0。主机 B 的故障处置页只有“本机最近处置记录（最多 30 条）”标题、无 A 的记录条目；外部 Agent 面板“当前主机的任务记录”无 A 的 `demo.service · unverified` 条目。再次切回 A 并登录后，打开监控从新采样开始：采样时间 2:41:54 PM→2:41:59 PM、覆盖“不足 1 分钟”，未复用 A 的旧 1 分钟趋势。
13. **可信服务器别名更新、多条目、IPv6/上限（下午续测）**：
   - 设备 UI：连接 2224 的指纹确认页填 `lab-alpha` 点「加入可信服务器列表」→“已匹配可信服务器：lab-alpha”；再填 `lab-alpha-new` 点「更新可信别名」→“已匹配可信服务器：lab-alpha-new”。连接 2225 的指纹页填 `term-beta` 加入并登录。回传 `trusted_servers` 共 2 条：`term-beta@127.0.0.1:2225`（`SHA256:tMGM…`）与 `lab-alpha-new@127.0.0.1:2224`（`SHA256:kUPveo…`）；连接页显示“可信服务器（2）”；后续重连两个主机指纹页分别显示匹配别名。
   - 本机 Node 注册表补充断言（使用 `tests/ops/loader.cjs` 加载 `TrustedRegistry.ets`）：`::1`、`2001:DB8::ABCD` 可接受并规范化为小写，端口组成键，序列化往返保留 IPv6；循环插入 55 次后长度为 50，再插入仍为 50。另尝试设备端连接 `::1:2224`（现有 rport）：显示“连接失败 / 服务器拒绝连接或网络不可达”，未到达指纹页（转发/模拟器 IPv6 不可用）。设备 UI 仅实测 2 条，未做 UI 50 条批量。
14. **Windows 自动化复跑（下午续测）**：`tests/ops/{assistant,external-agent,monitor,recovery,transport,trusted}.test.cjs` 全部 PASS；`python -m unittest discover -s tests/agent -p 'test_*.py'` 16 项 OK（0.735s）；`run_cross_process.py --node ...` 四场景 PASS（normal `recovered`/starts=1、health503 `health_failed`/starts=1、already-active `already_active`/starts=0、dropped-after-start `failed`+`unverified`/starts=1）。`external-agent-linux.test.cjs` 仍需真实 Linux，未运行。
15. **外部 Agent 本地 mock 故障与 start 后取消（下午续测）**：新增被忽略目录的 `build/agent-test/mock_agent.py`（HTTP 18770，`hdc rport tcp:18770 tcp:18770`），支持 normal/timeout/invalid-json/http500 模式，记录 `mock-agent-events.log`。设备端填写 `http://127.0.0.1:18770/v1` 与 26 字符占位令牌（非真实凭据）：
   - **start 提交后取消**：normal 模式按协议 `A1 service_status` → `A2 recover_service`，A2 后暂停 advance。界面显示“本机核验：已消费一次启动授权，服务恢复仍待复查。已完成 recover_service；任务尚未结束。”后点击「取消任务」→“自动任务已停止，已有证据保留；已开始的操作结果待核实，请仅复查，不会自动重放。”；mock 日志记录创建/A1/A2（14:49:52）/cancel（14:49:56，两次 cancel 请求，唤醒暂停的 advance）。回传 `ops_agent_records` 新记录 `7-1798181389190-1` 为 `cancelled+unverified`，2 条证据 `service_status`、`recover_service`；`ops_recovery_records` 11→12 条，新增 `7-1798181389800`：`before=inactive, after=active, outcome=服务已启动，配置的 HTTP 健康检查通过，业务已恢复。`。取消后未重放。
   - **地址不可达**：端点改未监听的 `http://127.0.0.1:18769/v1`（mock 日志无对应请求），约 5 秒失败，界面回到表单并显示同一停止提示；新增记录 `7-1798181571323-5` 为 `failed+unverified+evidence 0`。
   - **超时**：mock `timeout` 模式睡 25 秒，授权后约 22.3 秒失败；mock 日志见 `POST /v1/runs mode=timeout`；新增记录 `7-1798181449710-2` 为 `failed+unverified+evidence 0`。
   - **异常响应**：`invalid-json`（200 非 JSON）约 3.6 秒失败、`http500`（HTTP 500）约 2 秒内失败，mock 日志均有请求记录，界面同一停止提示；新增 `7-1798181500124-3`、`7-1798181531577-4` 为 `failed+unverified+evidence 0`。测试后回传 `ops_agent_records` 9 条；此前因强杀停在 `running/pending` 的 `10-1798179679874-3` 已随后续保存落盘为 `interrupted+unverified`。

## 验证结果

- 以上项目均在模拟器 UI 实测（无真机），`hdc` 目标 `127.0.0.1:5555`；服务端事件/日志与 UI 提示相互印证。
- 本轮**无应用源码改动**，未重新构建 HAP；新增修改的受版本控制文件只有 `tests/ssh-gui/key_server.py`（测试夹具扩展）。
- `git diff --check` 与文档相对链接检查通过（见收尾命令结果）。
- 2026-12-25 下午复跑了 6 组 ops Node 测试、Python agent 16 项单元测试与 4 个跨进程场景，全部通过；Linux 专用测试未运行。

## 未验证项与风险

- 仍未验证 ARM64/真机、签名 HAP；真实 Linux/systemd 设备 UI 端到端仍未完成（P0）。
- SFTP：下载中取消传输与传输中断线→重连重试均已测（`huge.bin` 71,303,168 字节，“传输已取消”“传输期间 SSH 连接已断开”→重试 6.2 秒完成→“已丢弃下载文件”）；大文件未做完整保存后的字节级校验（仅 2 MiB 文件完成完整下载/上传哈希闭环）。
- 终端：窗口尺寸仅验证打开时首次 `pty 80x24 → resize 42x25`；运行中旋转/折叠/软键盘导致 resize 未验证（本机 `aa`/`hidumper` 无旋转/改尺寸命令；尝试 CUA 操作模拟器窗口时授权请求超时，未获准且未重试）。
- V2：不可达端点、静默超时约 13.9 秒、调查中取消已补齐；当前调查内取得工具证据后模型失败时 UI 是否保留证据、真实模型回答质量未验证。
- 外部 Agent：授权前取消、错误令牌、运行中早期取消、强杀重启后的中断历史、start 已提交后取消（记录 cancelled/unverified、证据含 recover_service、处置记录 inactive→active 且未重放）、地址不可达、超时、invalid-json/http500 异常响应均在本地 mock/夹具验证通过；真实外部 Agent 服务只覆盖此前 2026-12-24 的受控闭环。
- V1：切换主机后旧样本/趋势/处置记录/外部 Agent 历史隔离，以及面板离开后停止采样与缺口量化均已通过（数据见上）。
- 可信服务器：别名更新路径与多条目（2 条）已实测；IPv6 字面量与 50 条上限仅本机注册表断言通过，未做设备 IPv6 SSH 实连/UI 50 条批量。Windows 上 6 组 ops、16 项 Python、4 跨进程场景复跑通过；`external-agent-linux.test.cjs` 需要真实 Linux，未运行。
- 行为观察（未修改代码）：`AssistantPanel.ask()`/`AssistantEngine.investigate()` 会清空提问前的 `evidence`，与不可达提示“已取得的检查结果仍可查看”存在措辞差异（已在 2026-12-24 记录）。
- 错误口令提示文案为“请确认文件为未加密的 OpenSSH 或 PEM 私钥，且口令正确”，对已经支持加密私钥的场景措辞可能令人困惑；仅记录，未改代码。
- 执行过程中曾因按 Back/焦点留在输入框导致主机字段被 `%` 字符追加；已恢复主机字段，不是产品缺陷记录，属自动化操作注意点。

## 后续事项

- 本批 `tests/ssh-gui/key_server.py` 夹具扩展与验证文档已提交并推送；后续按 [未验证事项移交说明](../validation/unverified-handover.md) 剩余 `[ ]` 项处理（其中 10 项为需真实主机/真机的 P0）。
