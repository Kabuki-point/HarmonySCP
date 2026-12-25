# desktop-ui 未验证事项移交说明

- 日期：2026-12-24，2026-12-25 更新（Asia/Shanghai）
- 交接基线：`feature/desktop-ui`（`9c1bd25` 之后仅文档与测试夹具提交；实际被测 HAP 仍由 `9c1bd25` 构建，为未签名 x86_64 模拟器包）；`main` 仍是 `2c57bdc`，不要拿 `main` 验收
- 已通过项的完整证据：[desktop-ui 模拟器回归与真实 DeepSeek 链路](desktop-ui-regression.md)
- 原验收门槛：[SSH 运维助手分版与验收](ssh-ops-delivery.md)、[外部 Agent 验证](external-agent.md)

## 使用说明

这份文档只列**尚未被实测证据覆盖或仍有残余风险**的事项。标为“待验证”不等于已经失败；但验收时不应把待验证项写成已通过。

当前验证范围是：**x86_64 / API 26 模拟器 + 合成 Paramiko SSH 夹具 + 真实 DeepSeek**。没有真机，也没有在设备 UI 上接入真实 Linux/systemd 主机。历史真实 Linux 验证使用的是 OpenSSH 测试适配，只到业务层，不是设备 UI/NAPI 端到端验收。

## P0：验收前必须补的缺口

### 1. 真实 Linux/systemd 主机上的设备 UI 端到端

**现状**：设备 UI 使用的都是合成 SSH 服务，由固定命令桩返回数据；尚未在设备 UI 上连接真实 Linux 主机执行真实 systemd 命令。

**准备条件（由有主机权限的同学提供）**：

- 可从模拟器/真机访问的 SSH 地址、端口、测试账号和认证方式；
- 已通过可信渠道核对的主机 SHA256 指纹；
- 一个**隔离测试用**的 `.service`（例如随机命名的临时单元），当前为 stopped/inactive，测试账号可 `systemctl start`、`CanStart=yes`，不需要提权；
- 可选：服务器本机回环上的 HTTP 健康地址，如 `http://127.0.0.1:8080/health`，正常返回 2xx；
- 不要修改现有业务服务、SSH 安全配置或账号权限；不要用生产服务做测试。

**待验证步骤**：

- [ ] 在 `9c1bd25` 的 HAP 上连接该主机并核对指纹；
- [ ] 主机监控显示真实 CPU/内存/磁盘/网卡；
- [ ] 在「故障处置」对测试服务预检（inactive）→ 确认一次 → 复查 active + HTTP 200；
- [ ] 从应用独立确认只提交一次 start，服务端/系统记录无重放；
- [ ] 服务已 active 时生成建议应提示“服务已在运行，本次无需启动”；
- [ ] 健康检查 503 时提示“服务已启动，健康检查未通过，业务恢复仍待核实。”；
- [ ] 用「外部 Agent 调查与恢复」时，授权范围、真实模型调查、单次 start、复查结果与任务记录一致。

### 2. ARM64 真机与签名 HAP

**现状**：只构建并安装了未签名 x86_64 模拟器 HAP；项目组没有真机，也没有配置 signingConfigs。

- [ ] 提供签名 HAP（签名材料不要进仓库）；
- [ ] 在 ARM64 真机上安装，至少复测：登录/指纹确认、监控、终端、SFTP、外部 Agent 授权与取消、故障处置；
- [ ] 记录设备型号、系统版本、HAP 版本和实际结果。

## P1：可在现有环境继续补的异常与边界

### 3. V3 故障处置剩余异常

已通过：健康检查 503、已运行无需启动、取消、约 65 秒确认过期、服务不存在、systemd 不支持、`CanStart=no`、日志权限不足、只读重连命中；并在最终 `9c1bd25` HAP 上补验了 start 后断线与重连仅复查以及过期后的重新预检/确认。仍未完成：

- [x] start 后断线：确认启动后连接中断 → 记录保持“待核实” → 断开重连后只能点「仅复查当前状态」，不自动重放。实测记录：“操作或复查中断，结果待核实…”；重连后仅复查显示“当前服务状态：active；业务健康状况仍待核实。”；
- [x] 断线重连后的仅复查流程与处置记录显示；
- [x] 确认 60 秒过期后再次预检/重新确认：过期确认提示“确认已失效，请重新检查当前连接。”；再次生成建议并确认后启动成功，显示“服务已启动，配置的 HTTP 健康检查通过，业务已恢复。”，执行前 inactive → 复查 active；
- [x] 仅复查在最终 `9c1bd25` HAP 上的单次确认。

### 4. SFTP 与终端剩余边界

已通过：`welcome.txt` 下载→保存到 Download→再从系统选择器上传到 `/sub`，源文件与上传文件 SHA-256 一致；空文件、2 MiB 文件、中文及空格文件名也完成下载/保存/上传双向校验；终端输入与功能键、服务端字节核对完成。未覆盖：

- [x] 大文件上传/下载、空文件、中文及空格文件名：`中文 文件.txt` 40 B、`empty.txt` 0 B、`big.bin` 2,097,152 B 均下载保存并回传 `/sub`，前后大小及 SHA-256 一致（`中文 文件.txt`=`c1a7c377…5c896f`，`big.bin`=`e1ed4122…00318`）；
- [x] 取消传输：选中 71,303,168 字节的 `huge.bin` 点击「下载文件」，传输中出现「取消传输」并点击→“传输已取消”；随后无保存/丢弃按钮，下载/重命名/删除等按钮恢复 enabled，远端文件仍在；
- [x] 传输中断线、断开重连后重试：`huge.bin` 下载中终止运维 SSH 夹具进程 → 应用回到连接页并显示“传输期间 SSH 连接已断开”；重启夹具、重连（可信匹配 `lab-alpha-new`）、重选 `huge.bin` 重试约 6.2 秒完成并出现保存/丢弃按钮，点「丢弃下载」显示“已丢弃下载文件”且按钮恢复；
- [x] 同名上传保护、重命名、删除、新建文件夹；
- [x] 上一级/刷新/前往：路径输入 `/sub` → 前往；上一级回根目录；刷新列表成功；
- [x] 终端功能键：发送 `hello` 服务端行字节 `68656c6c6f`；Ctrl+C 服务端 `interrupt`；Tab+Esc 行字节 `09 1b`；↑↓←→ 分别 `1b5b41/42/44/43`；
- [ ] 窗口尺寸变化：打开终端时服务端先收到 `pty_request 80x24`，随后收到应用首次 `resize 42x25`；运行中旋转/折叠/软键盘导致的再次 resize 未验证。本机 `aa`/`hidumper` 没有旋转/改尺寸命令；尝试通过 CUA 操作模拟器窗口时授权请求超时（未获准，未重试）。
- [x] 切后台后的断线提示（模拟器锁屏导致后台，解锁后显示“连接已断开”）；资源释放未独立测量。

### 5. V2 模型异常与降级

已通过：四个手动检查（检查主机、高占用进程、近期日志、检查服务）、异常服务/日志权限提示，以及不可达模型端点的错误提示与失败后手动检查仍可用。仍未完成：

- [x] 配置不可达模型端点（`https://127.0.0.1:1/v1/chat/completions`）后提问：显示“调查未完成：模型暂不可用或响应无效，请核对模型配置后重试。已取得的检查结果仍可查看。”；随后手动「检查主机」仍成功。
  - 注意：发起模型调查时会先清空之前的 `evidence`，提问前的手动证据（如 E1）不会保留；本项“已取得”仅指本次调查中已取得的工具结果。该提示与行为差异已记录，未改应用代码。
- [x] 模型超时/取消（静默 TCP 端点经 2444→18444 转发）：调查中「取消调查」→“调查已取消，已取得的检查结果保留。”并恢复按钮；不取消时约 13.9 秒显示“调查未完成：模型暂不可用或响应无效，请核对模型配置后重试。已取得的检查结果仍可查看。”；
- [ ] 当前调查内已取得工具证据后模型失败，这些证据在 UI 上是否保留（现有单测覆盖，新 UI 未复测）；
- [ ] 真实 DeepSeek 对任意复杂问题的回答质量（当前只验证了一个受控恢复闭环，不代表全面质量）。

### 6. 公钥认证剩余边界

已通过：允许的 RSA 私钥；未授权私钥被拒（`key_offered denied → auth_failed`）；错误密码提示；以及以下 2026-12-25 补验：

- [x] Ed25519 私钥设备端登录：无口令合成 Ed25519 钥经系统文件选择器读入，确认指纹后登录成功，服务端 `key_offered allowed → auth_success`；
- [x] 带口令的加密私钥：错误口令在本地解密失败（提示“私钥无法解析，请确认文件为未加密的 OpenSSH 或 PEM 私钥，且口令正确”，服务端无 `key_offered`）；正确口令登录成功（`key_offered allowed → auth_success`），认证后清除选择；
- [x] 普通文本、PuTTY `.ppk` 等无效格式：`invalid_key.txt` → “无法识别该私钥格式，支持 OpenSSH 与 PEM”；`fake_putty.ppk` → “不支持 PuTTY 格式，请先转换为 OpenSSH 私钥”；
- [x] 公钥会话下 SFTP 上传下载：Ed25519 会话中 `/sub/nested.txt` 下载保存后回传根目录 `/nested.txt`，7 B、SHA-256 `370a8c04…790a3` 一致，界面显示“文件已上传”。

### 7. 外部 Agent 与登录边界

- [x] 外部 Agent 授权前取消：核对授权范围后点「取消授权」→“已取消，未创建任务。”，令牌清空，未新增任务记录；
- [x] 外部 Agent 令牌错误：错误令牌确认授权后显示“自动任务已停止，已有证据保留；已开始的操作结果待核实，请仅复查，不会自动重放。”；`ops_agent_records` 新增 `state=failed, outcome=unverified, evidence_len=0`，旧 `done/recovered` 记录保留；本地错误令牌请求 `POST /v1/runs` 返回 `401 unauthorized`；
- [x] 外部 Agent 运行中取消（早期，start 提交前）：「取消任务」后显示“自动任务已停止…不会自动重放。”，令牌清空，记录 `10-1798179308458-2` 为 `cancelled+unverified`；4 条证据为 current_metrics/service_status/recent_logs/processes，无 `recover_service`；
- [x] 外部 Agent start 已提交后再取消（本地 mock 经 18770 驱动 `A1 service_status → A2 recover_service` 后暂停 advance）：界面出现“已完成 recover_service；任务尚未结束”后点「取消任务」→“自动任务已停止…不会自动重放。”；记录 `7-1798181389190-1` 为 `cancelled+unverified`、2 条证据 `service_status`+`recover_service`；`ops_recovery_records` 11→12 条，新增 `before=inactive, after=active, outcome=服务已启动，配置的 HTTP 健康检查通过，业务已恢复。`，无重放；
- [x] 外部 Agent 故障（本地 mock/占位令牌）：地址不可达（端点 18769，约 5 秒失败）、超时（mock `/v1/runs` 睡 25 秒，客户端约 22.3 秒失败）、异常响应（200 非 JSON 约 3.6 秒、HTTP 500 约 2 秒失败）均回到表单并显示停止提示；对应新增记录 `7-1798181571323-5`、`7-1798181449710-2`、`7-1798181500124-3`、`7-1798181531577-4` 均为 `failed+unverified+evidence 0`；
- [x] 任务中断/重启后的历史：强杀应用时持久记录为 `running/pending/evidence 0`；重启重连并打开面板后显示 `demo.service · unverified` 与“上次自动任务未完成，结果待核实；仅复查，不自动继续或重放。”，无自动运行按钮。`AgentJournalStore.open()` 只改内存副本（未立即 `put/flush`），打开后 Preferences 原记录仍为 `running/pending`，UI 显示 unverified；后续保存新记录后已落盘为 `interrupted+unverified`；
- [x] 登录失败路径：拒绝指纹后服务端仅 `accepted→handshake_done→closed`（无密码尝试/认证）；`stall` 模式点「取消连接」回连接页且无认证事件；2227 未转发提示“服务器拒绝连接或网络不可达”；`remote-close` 提示“服务器连接已关闭”（服务端 auth_success→server_close）；
- [x] 切后台后回前台的断线提示：模拟器锁屏后解锁显示“连接已断开”；资源释放未独立测量。

### 8. V1 与可信服务器剩余边界

- [x] V1：`ops-denied`、`ops-timeout`、`ops-overflow` 异常模式；仅允许 SFTP 的主机（exec 被拒证据 `service_status · 受限`，SFTP 仍可列 `sub`/`welcome.txt`）；超时摘要“检查超时；已停止等待，远端动作结果需重新查询”，溢出摘要“检查输出超过 64 KiB，结果已丢弃；请缩小检查范围”；
- [x] 切换主机后旧样本/趋势/记录隔离：主机 A（2224）监控曾覆盖 1 分钟；切到主机 B（2225 仅 SFTP，可信 `term-beta`）监控显示“采样时间：尚未采样”、CPU `—`、“本次会话覆盖 不足 1 分钟”、提示“服务器拒绝 SSH 命令执行；仅允许 SFTP 的账号无法使用主机检查”，B 期间运维监控日志新增 0；B 的故障处置无 A 的处置记录、外部 Agent 面板无 A 的 `demo.service · unverified`；切回 A 后监控从“不足 1 分钟”重新采样（2:41:54→2:41:59），旧 1 分钟趋势未复用；
- [x] V1：面板离开后停止采样、重进后的缺口量化：12 秒内 3 次采样，离开前累计 8 次；离开 16 秒期间新增 0；重进后首个采样距离开前最后采样 **44.38 秒**（>10 秒，`MonitorStore` 插入 gap 样本不补零），随后恢复约 5 秒一次（4.89/5.11/5.10 秒）；界面覆盖“不足 1 分钟”→“1 分钟”；
- [x] 可信服务器 `更新可信别名` 与多条目：指纹页加入 `lab-alpha`→已匹配；改名 `lab-alpha-new` 点「更新可信别名」→已匹配新别名；主机 B 加入 `term-beta` 后两主页均匹配；`trusted_servers` 2 条记录（2224 `kUPveo…`/2225 `tMGM…`），连接页显示“可信服务器（2）”；
- [x] 自动化脚本 Windows 复跑：6 组 ops Node 测试 PASS、Python agent 16 项 OK、跨进程 4 场景 PASS（normal recovered/1、health503 health_failed/1、already-active already_active/0、dropped-after-start failed+unverified/1）；`tests/ops/external-agent-linux.test.cjs` 仍需真实 Linux，未运行；
- [ ] 可信服务器 IPv6 地址与条目上限：本机注册表补充断言通过（`::1`、`2001:DB8::ABCD` 小写归一化、端口键、55 次插入截断为 50、序列化往返）；设备端尝试连接 `::1:2224`（现有 rport）显示“连接失败 / 服务器拒绝连接或网络不可达”，未到达指纹页；UI 仅实测 2 条，未在设备 UI 填充 50 条。

## 未实现功能（不是“验证待补”）

- **安全软件告警联动 / AI 自动处理低风险告警**：`demand.md` 中的可选功能，尚未实现，也没有验证记录。
- 需求中的“外部 Agent”在本分支已有实现（HTTP 服务 + UI + 真实 DeepSeek 闭环）；不要把它列回未实现项，但真实 Linux/systemd 设备端验证仍未完成（见 P0）。

## 已做过、无需重复的核心范围

若代码未改，可直接引用 [desktop-ui-regression.md](desktop-ui-regression.md) 的证据：

- 构建 HAP、安装、启动到连接页；自动化（6 组 ops、16 项 Python、跨进程 4 场景）通过；
- 密码登录/指纹、监控、助手手动检查；
- 真实 DeepSeek + 合成 SSH 的模拟器 UI 自动调查/恢复闭环（`done/recovered`，`recover_service` 一条、`inactive → active`、健康检查 200）；
- V2/V3 异常分支：`missing.service`、`unsupported.service`、`nostart.service`、`logs-denied`、`healthfail`；
- 可信列表不一致警告、显式更新、移除；
- 终端 `v1test` 回显、SFTP 下载/保存/上传小文件；
- 未授权公钥被拒、错误密码提示；
- `RecoveryPanel` 处置记录列表刷新修复已提交到 `9c1bd25`，并在 `healthfail` 终态复测；
- P1 追加：V3 start 后断线/仅复查、SFTP 同名上传保护/新建文件夹/重命名/删除、V2 不可达端点提示与手动检查、锁屏后台断线提示（详见 [2026-12-24 / 05](../changes/2026-12-24-05-p1-additional-verification.md)）。
- P1 续补（2026-12-25）：V1 ops 异常模式与仅 SFTP 主机、V3 过期后再预检/确认、空/大/中文空格文件名 SFTP 双向校验、取消传输与传输中连接断开/重连重试、终端功能键字节核对、Ed25519 无口令/带口令登录与非法格式拒绝、公钥会话 SFTP 双向、登录失败四条路径、V2 模型超时/取消、外部 Agent 授权前取消、错误令牌、运行中早期取消、start 提交后取消、地址不可达/超时/异常响应与强杀重启中断历史、V1 采样停止/缺口量化与切换主机隔离、可信别名更新与多条目、Windows 自动化复跑（详见 [2026-12-25 / 01](../changes/2026-12-25-01-p1-continued-verification.md)）。

## 验证时的记录要求

- 记录实际提交号/分支（`feature/desktop-ui`，当前 `6e6fd6f`，实际被测 HAP 由 `9c1bd25` 构建）、设备或模拟器型号、系统版本、HAP 是否签名；
- 逐项写明是通过、失败还是未执行，不能把构建成功或模拟器夹具跑通写成真实主机通过；
- 不要把密钥、令牌、私钥内容、账号密码、真实主机地址或个人配置写入仓库或文档。

## 临时夹具和复现位置

- 模拟器验证用的合成夹具、SSH 主机密钥、系统用户目录中的测试私钥都在被忽略的 `build/` 下，未提交；`build/agent-test/ops_ssh_server.py` 是本次补测过程中扩展的本地夹具（含异常模式、SFTP rename/mkdir/rmdir/remove、终端事件日志与 monitor-events.log），`build/agent-test/mock_agent.py` 是外部 Agent 本地 mock（端口 18770，协议 /v1/runs 等，支持 normal/timeout/invalid-json/http500），如需复跑模拟器场景可另行索取或重建。
- `tests/ssh-gui/key_server.py`（受版本控制）为 2026-12-25 公钥补验增加了额外 Ed25519 公钥接受与 SFTP `SizedHandle/rename/mkdir/rmdir/remove` 支持；该夹具扩展已随 2026-12-25 的补验提交并推送，详见 [2026-12-25 / 01](../changes/2026-12-25-01-p1-continued-verification.md)。
- 2026-12-24 收工时曾停止所有后台测试服务并移除 HDC 反向转发；2026-12-25 继续测试时重新启动了运维 SSH（23222）、终端夹具（23223）、外部 Agent 服务（18768）、本地 mock Agent（18770）及对应 HDC 转发（公钥夹具 23224 与临时静默 TCP/2444 测试后已停/移除）。复跑前请检查端口和转发是否仍在运行。
- 仓库内已有 `tests/ssh-gui/`、`tests/agent/` 等测试脚本；完整复现步骤见 [desktop-ui-regression.md](desktop-ui-regression.md) 的“复现要点”。
