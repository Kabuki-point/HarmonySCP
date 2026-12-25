# HarmonySCP 完整测试报告（2026-12-23）

- 执行者：Codex；日期：2026-12-23，Asia/Shanghai。
- 本报告汇总本任务已执行的 SFTP 完整本地测试、全部既有分支审计，以及最新完整 GUI 的追加回归。历史测试与本轮追加测试分开列出，不把不同版本和不同测试层的通过数相加为覆盖率。
- 最新候选：`feature/desktop-ui = origin/feature/desktop-ui = 750af325919672a1aec7631f9e99e399a55fb0e6`。
- 合并目标：`origin/main = 2c57bdc5e7284bc7d3258900e99f38d833cc60e3`。

## 结论与合并建议

**测试执行结束不等于全部通过。建议以 Draft PR 提交评审，暂不批准直接合并。** 最新候选已完成外部 Agent 页面接入，实际模拟器上的「核对授权 → 调查 → 一次启动 → 服务/健康复查 → 历史记录」闭环通过。此前“Agent 未接入 GUI”的结论仅适用于旧提交，不能用于否定 `750af32` 的实际功能。

本轮仍复现大屏监控首次进入时指标卡片停留在 `—`，退出再进入后恢复，属于合并前需处理的问题。此前完整 SFTP 测试还发现强制断线上传留下远端临时文件；最新候选的 `sftp_transfer.cpp` 与该基线 Git blob 一致，不能在未修复/复验时宣布该问题消失。完整 OpenSSH 跨机器应用实测按用户要求未执行。

## 环境、隔离与证据边界

- 当前工作区 `/mnt/d/harmonyscp`；最新 GUI 工作树 `/mnt/d/HarmonySCP-desktop`。核实远程为 `Kabuki-point/HarmonySCP`；约定的 `~/Desktop/harmony_connect/HarmonySCP` 在本环境不存在。保留原工作区已有修改，没有切换或覆盖这些修改。
- DevEco Studio 26.0.0.865 现有 SDK/JBR/Node/OHPM；Stage，目标 API 26、最低 API 24，C++17。未修改系统远程访问、账户或全局工具配置，未执行 `clean`。
- 本轮实际 GUI：现有 x86_64 / API 26、2880×1920 平板模拟器；HDC target `127.0.0.1:5555`。使用真实 ArkUI、NAPI、打包的 libssh2 和 SSH 通道。
- 原始 `750af32` HAP 单独构建通过。为保护用户 Preferences 和有限长度处置历史，设备安装测试采用该提交的 `git archive` 隔离副本，**仅将 AppScope/app.json5 的 bundleName 改为 `com.example.har_scp.test750`**；业务代码不变。不能把此隔离包描述为原 bundle 的现场数据升级测试。
- SSH 为 WSL 环回 Paramiko 服务，合成账号、临时主机密钥；认证前核对 SHA256 指纹。Agent 为实际本机 HTTP 服务，模型为合成 TestModel；服务状态、日志、start 和健康响应由受控 SSH exec 夹具提供。没有执行系统真实 systemd start、任意主机 shell 或付费模型调用。
- 宿主 Native 测试使用官方 libssh2 1.11.1 源码及 OpenSSL 主机后端。源码包 SHA256 `d9ec76cbe34db98eec3539fe2c899d26b0c837cb3eb466a56b0f109cabf658f7`，与既有 NOTICE 一致；宿主结果不替代打包 ARM64 库验收。

## 一、最新候选追加自动化验证

| 项目 | 实际结果 | 覆盖及限制 |
| --- | --- | --- |
| 原始候选 assembleHap | PASS | 构建成功；不是设备运行证明 |
| 隔离应用 assembleHap | PASS | 仅 bundleName 不同，供实际 GUI 测试 |
| 隔离 ohosTest assembleHap / 安装 | PASS | SDK 标准测试入口 |
| Node 控制器测试 | 6/6 文件组 PASS | monitor、transport、assistant、recovery、trusted、external-agent；逻辑测试，不覆盖 ArkUI 刷新 |
| Python Agent 服务 | 16/16 PASS | 本机 HTTP、授权边界及服务逻辑，合成模型 |
| 跨进程 HTTP 组合 | 4/4 PASS | normal、health503、already-active、dropped-after-start |
| 超限 HTTP 请求回归 | 100/100 PASS | 33000 字符 padding，每次完整解析 413 JSON / body_too_large |
| 最新候选原始 Native 集成 | 17/17 进程场景 PASS | 未修改原始测试超时 |
| 扩展 SFTP Native 集成 | 8/8 进程场景 PASS | 原工作区扩展测试链接最新候选生产 Native 源码；属于追加测试，非候选已提交测试文件 |
| ohosTest | 9/9 PASS，Failure=0、Error=0 | **加载 mock** 的 Ability/KeyAuth 契约，不声称真实 Native 参数验证 |
| 原工作区离线驱动回归 | 2/2 PASS | 清理异常仍落盘汇总、Picker 图标范围；非候选新增生产代码 |

原始 Native 场景：`ok`、`bad`、`reject`、`remote-close`、`stall`、`refused`、`sftp`、`terminal`、`pubkey-ok`、`pubkey-wrong`、`pubkey-encrypted`、`pubkey-password-only`、`pubkey-terminal`、`ops`、`ops-denied`、`ops-timeout`、`ops-overflow`。覆盖密码/私钥认证、指纹确认前不认证、会话资源、SFTP、PTY、只读/恢复 exec、有界输出和超时。

扩展 Native 场景：前六项 SSH 加 `sftp` / `no-sftp`；SFTP 子断言包含中文空格名、空文件、独占同名保护、目录新建/重命名/删除、5000/5001 项边界、权限/不存在路径、符号链接与非空目录限制、双向取消/重试和资源生命周期。不能将“8 个进程”误写为仅 8 个断言。

跨进程结果：normal `recovered/start=1`；health503 `health_failed/start=1`；already-active `already_active/start=0/modelCalls=0`；dropped-after-start `unverified/start=1`。这些结果来自实际 HTTP，但该组合测试的 Native 端是测试适配；真实 Native+GUI 闭环见下一节。

## 二、最新 GUI 实测

| 场景 | 结果 | 证据与说明 |
| --- | --- | --- |
| 实际 SSH 登录及指纹核对 | PASS | 指纹与本轮服务可信值一致；确认前 auth_attempts=0，确认后认证成功 |
| 默认监控首次加载 | **FAIL** | 已有 SSH 采样和采样时间，但 13.5 秒检查期内未出现内存 30.0%，三张卡片初始仍为 — |
| 监控重开、暂停/继续 | PASS | 切离后重开显示内存 30.0%、CPU 50.0%；暂停/继续按钮及显示正常；不抵消首次失败 |
| 真实 PTY 终端 | PASS | 服务端实际 PTY 计数增加，返回文件页成功 |
| 运维助手只读检查 | PASS | 高占用进程通过实际 SSH exec 返回，页面显示检查完成 |
| Agent 核对与取消授权 | PASS | 核对阶段未创建 HTTP 任务；取消后显示未创建任务、令牌输入清空 |
| Agent 授权一次、自动调查/恢复/复查 | PASS | 实际 HTTP 创建 1 次；实际 SSH 夹具 start=1；界面记录 demo.service · recovered，完成后令牌清空 |
| Agent 历史与不重放 | PASS | 离开后重新打开仍有 recovered 记录，start 未增加 |
| Agent 服务不可达 | PASS | 环回未开放端口；记录 unverified；未创建本机服务任务、未新增 start |
| SFTP 新建、重命名、删除空目录 | PASS | 本机服务根目录实际文件系统逐步断言一致 |
| SFTP 下载与丢弃 | PASS | 最终清理本轮缓存后重跑，下载到保存就绪、丢弃后下载按钮重新可用 |
| 主动断开 | PASS | 回到准备连接 |

驱动问题保留原始记录：第一次 SFTP 已触发下载，但等待函数只识别 Text，漏掉“保存下载文件”Button，误报超时；第二次下载缓存尚未丢弃，下载按钮正确禁用。它们不能计为两项已确认产品缺陷，也不能直接改写为通过；最终清理本轮下载缓存后重跑通过。自动化原始尝试列表保留于 gui-results.json。

## 三、全部既有分支审计（独立历史轮次）

本轮重新核对原审计 25 个本地/远程引用：**25 个 SHA 均未改变、无缺失**。因此保留这些精确版本的既有构建/Native 结果，不把它们冒充本轮逐分支重新执行。旧报告包含 15 个不同快照、14 组应用配置。用户曾明确指示异常独立 GUI 可跳过并优先完整 GUI，所以未完成旧分支逐一 GUI 矩阵。

| 分支/代表引用 | 提交 | 原审计 HAP / Native | 当前合并建议 |
| --- | --- | --- | --- |
| origin/feature/sftp-file-manager | c70fc0e2 | PASS / 原测试超时，适配副本 PASS | 已在 main，无须重复合并 |
| origin/feature/sftp-single-file | 12a1e6db | PASS / 原测试超时，适配副本 PASS | 已在 main |
| 本地 feature/ssh-key-auth | bacc3066 | PASS / PASS | 等价补丁已入主线，直接合并有冲突，不建议重复合并 |
| 本地 feature/termark-phone | 46b5ce3b | PASS / 原测试超时，适配副本 PASS | 已在 main |
| origin/main | 2c57bdc5 | PASS / PASS | 合并基线 |
| origin/mullen/minest-ssh | 4b459561 | PASS / 原测试超时，适配副本 PASS | 已在 main |
| test/main | 616899e5 | PASS / 原测试超时，适配副本 PASS | 已在 main |
| origin/feature/external-ops-agent | 10b2f5f7 | PASS / PASS | 已包含于最新 GUI 候选；本版本尚无 Agent 页面 |
| origin/feature/readonly-ops-v2 | fd1035fb | PASS / PASS | 已包含于候选；不单独合旧 UI |
| origin/feature/service-recovery-v3、ssh-ops-delivery | b4e7b50f | PASS / PASS | 已包含于候选；单独版本还缺恢复按钮后续修复 |
| origin/feature/ssh-key-auth | 221b6d6a | PASS / PASS | 已在 main |
| origin/feature/ssh-monitor-v1 | e5a26e5e | PASS / PASS | 已包含于候选；旧监控刷新问题 |
| origin/feature/ssh-ops-verification | 45b7736d | PASS / PASS | 已包含于候选 |
| origin/feature/termark-phone | 83175aee | PASS / 原测试超时，适配副本 PASS | 已在 main |
| origin/feature/trusted-server-registry | 1a51d965 | PASS / PASS | 已包含于候选 |
| origin/feature/desktop-ui | 750af32 | 本轮 PASS / 17 项原始套件 PASS | 建议 Draft PR；首次监控刷新需处理 |

旧 Native：15/15 编译成功，9/15 原始套件直接通过；其余六个 remote-close 的 5 秒等待失败，仅在隔离副本放宽至 30 秒/进程 60 秒后全部通过。原始失败保留，不写成原套件全部通过。14/14 应用配置构建通过并检查 ELF 架构。较早版本部分仅含 ARM64，不能统一宣称双 ABI。

合并关系：main 是 `750af32` 的祖先，候选含 11 个 main 之后的提交，Git 可快进；V1/V2/V3、恢复按钮修复、可信列表和外部 Agent 均已包含其中，不需要再逐个合分支。Git 无冲突与产品验收通过是不同结论。

完整历史证据：[分支审计](branch-merge-audit-2026-12-22.md)。其关于“未提交新 GUI / 未接入 Agent”的描述仅代表当时版本，本报告给出最新候选的追加事实。

## 四、此前完整本地 SFTP 执行结果

原工作区历史测试批次并非 `750af32` 的新一轮完整 GUI 结果：Native 8/8、实际 NAPI 离线契约 4/4、SSH GUI 7/7、SFTP GUI 11/12 场景组、驱动回归 2/2。完整执行了已纳入的场景，没有用跳过失败项制造全绿。

通过：management、failures、save-picker、upload、cancel-upload、cancel-download、background、interrupted、empty-large、upload-background、no-sftp。覆盖系统 Picker 保存/上传、同名哨兵、取消/后台/断线后恢复、空文件和 64 MiB 双向哈希。具体版本边界、命令和产物见 [完整 SFTP 本地执行记录](../changes/2026-11-11-02-sftp-local-validation.md)。

**失败 upload-interrupted**：实际上传有进度后强制关闭连接，没有发布最终目标；重连同名上传成功且内容一致，但远端仍残留 1 个 `.harmonyscp-*.part`。夹具随后删除是测试清理，不算应用通过。当前候选与该基线 sftp_transfer.cpp 的 Git blob 同为 `e2d522a67b249a0928b74cbbe9b0da9442f3297a`；这是仍需评审的同实现风险，不是本轮已在最新 GUI 重做该异常用例。

## 五、未执行项与风险

- OpenSSH 跨机器完整应用实测：按用户要求不执行。本地 `tests/native/openssh_probe.py` 是连接/文件夹具探针，**不是完整应用验收脚本**；不能把它或本机 Paramiko 测试说成跨机器应用测试完成。
- 最新 `750af32` 的紧凑/Phone GUI、ARM64 真机、系统 Picker 完整异常矩阵、可信列表完整设备矩阵未在本轮重新执行。旧版结果仅保留为历史，不自动外推新版。
- Agent 真实模型、真实 Linux/systemd、设备→真实远程主机的端到端闭环未在本轮执行。分支作者的既有真实模型/主机记录不计入本轮 agent 实测通过数。
- Agent 运行中取消、授权过期、断线等控制器/后端测试通过，不代表每一种异常都在新版 GUI 上逐项重做。
- SDK 保留已有 READ_PASTEBOARD、未签名包和测试资源告警；构建通过不代表签名发布验收。主机 C++ 有既有 FILE deleter 属性告警。
- 根工作区原有锁文件 CRLF/尾随空白保持原样；检查结果应区分本次报告改动和全工作区既有差异。

## 六、复现命令与产物

```sh
# 在最新 GUI 工作树，使用现有 DevEco 工具链
hvigorw --mode module -p module=entry@default -p product=default assembleHap --no-daemon
HARMONYSCP_TYPESCRIPT=/path/to/deveco/typescript/lib/typescript.js node --test \
  tests/ops/monitor.test.cjs tests/ops/transport.test.cjs \
  tests/ops/assistant.test.cjs tests/ops/recovery.test.cjs \
  tests/ops/trusted.test.cjs tests/ops/external-agent.test.cjs
/path/to/.venv/bin/python -m unittest discover -s tests/agent -p 'test_*.py'
/path/to/.venv/bin/python tests/agent/run_cross_process.py --node /usr/bin/node \
  --output build/agent-validation/pr-750af32.json
/path/to/.venv/bin/python tests/native/integration.py /path/to/ssh-client-test
hdc -t 127.0.0.1:5555 shell aa test -b com.example.har_scp.test750 \
  -m entry_test -s unittest OpenHarmonyTestRunner -s timeout 15000
# 原工作区的追加扩展测试
.venv/bin/python tests/native/integration.py /path/to/sftp-expanded-test
.venv/bin/python tests/ssh-gui/test_runner.py
```

HTTP 413 重复测试使用 `tests/agent/test_agent.py` 的 HttpTests.post，每次向 `/v1/runs` 发送 `{padding: 'x' * 33000}`，检查 HTTP 413 和 JSON error=body_too_large，共 100 次。需要夹具的 HTTP/Linux `.test.cjs` driver 由组合测试驱动，不当作无参数独立测试运行。

本轮构建、Native、Hypium、GUI 原始结果及驱动归档于忽略目录 `build/pr-20261223/results/`；GUI 过程中只在内存读取布局，不保留包含表单值的 dump，不输出合成密码或令牌。先前分支证据在 `build/branch-audit-20261222/results/`，SFTP 结果在 `build/sftp-final-summary.json` 及其引用的两轮目录。

## 七、清理、报告与 PR 状态

已停止并卸载本轮隔离测试应用，移除本轮 SSH/Agent 两个端口转发，最终 fport ls 为 Empty；原应用及其 Preferences 保留。已归档不含凭据的日志与最终服务计数。GUI 原始尝试 15 条，其中 12 PASS、3 FAIL；三条失败分别为首次监控卡片刷新和两次 SFTP 驱动/前置状态问题，SFTP 最终补测 PASS。最终闭环计数为 HTTP create=1、advance=6、SSH start=1，实际登录 2 次，PTY=1。本报告是用户要求的本地交付文件；未把已有测试改动混入 GUI 源分支，未执行实际合并。GitHub PR 创建仍需可用的写入认证；本机 SSH Git 同步能力不等于 REST/插件 PR 写权限。

最终文档检查：新增报告及改动记录的相对链接均存在，`git diff --check -- docs` 通过，根 README 保持零字节；合成凭据已删除，本轮服务两个监听端口已关闭。最新 GUI 工作树保持干净。GitHub 连接入口已提供，尚未确认连接，Draft PR 尚未创建。

## 后续整合说明（2026-12-25）

本报告保留为当时测试事实的历史记录。统一结论、最新补测状态、模块联测、失败及暂停边界请阅读 [综合测试报告](full-test-report-2026-12-25.md)。
