# HarmonySCP 综合测试报告

- 汇总日期：2026-12-25（Asia/Shanghai）；执行与整理：Codex。
- 统一汇总 12 月 23 日完整报告和 12 月 25 日补充验收，以及其中引用的既有分支/SFTP 历史结果。初次整合只修改文档；同日后续已执行下述断线修复与大文件专项复测。
- 测试候选：`feature/desktop-ui = origin/feature/desktop-ui = 750af325919672a1aec7631f9e99e399a55fb0e6`。
- 主线基线：`origin/main = 2c57bdc5e7284bc7d3258900e99f38d833cc60e3`。整合时本地引用仍为上述值，没有重新 fetch 或查询远端 PR。

## 结论与合并建议

**断线修复及大文件专项已通过；仍有监控首次刷新等未关闭项，不建议据此直接合并。** 最新候选的 GUI 已接入外部 Agent，模拟器上的授权、自动调查、一次启动、服务/健康复查和历史不重放闭环通过。不能继续套用旧版本“Agent 尚未接入页面”的结论。

当前仍需处理或复验：

1. **监控首次刷新失败**：12 月 23 日在最新候选大屏首次进入时，指标卡片停留在 `—`；重开后正常。本轮没有修改生产实现或宣布修复。
2. **强制断线上传残留：修复组合快照复测通过**。此前原始 750af32 复现的事实保留；同日加入当前工作区清理补丁后，断线后残留 1、同身份重连后 0，重试内容正确。原始提交本身不含该补丁。
3. **GUI 大文件专项已通过**。历史完整 SFTP 10/12 保留；本次隔离诊断包 large-only 完成 64 MiB 下载、实际返回文件核验和上传回传。已定位 UITest 输入丢字、预设路径推断及日志覆盖等测试驱动问题，未发现本次样本内容损坏。不将 4 项专项通过改写成完整 12/12 重跑。

手机 GUI 已按用户要求搁置；板端发现环境缺项后已按用户要求停止后续实测。真实模型、系统服务正向恢复及模拟器完整应用直连板端闭环仍未验证。不能把暂停、环境阻塞或脚本已补齐计为通过。

## 同日后续：断线修复与大文件实测

测试范围为当前 `c70fc0e` 工作树清理补丁，以及完整 GUI `750af32` 加同一补丁的隔离快照。GUI 额外加入安全诊断，记录 SDK 实际缓存及选择器返回文件的大小/SHA256，不记录完整 URI；仅隔离副本修改 SftpPanel。准备脚本可复现五个源文件哈希，当前分支七个测试输入哈希与开测时一致。

| 实测组 | 结果与证据 |
| --- | --- |
| 当前分支+修复 Native | 9/9 PASS，包括账号隔离、其他上传临时文件保护、中断重连清理和重试 |
| GUI 基线+修复 Native | 增强专项 9/9 PASS；该基线原有完整回归 17/17 PASS |
| 隔离 HAP 构建/安装 | assembleHap PASS；核对 pack.info 与安装成功标志后运行，构建不等同运行 |
| 1 MiB save-picker | PASS，中文空格名、取消再打开、缓存与实际文件大小/SHA256 一致 |
| upload-interrupted | PASS，未发布最终文件，临时文件断线后 1、重连后 0，同名重试内容正确 |
| upload-background | PASS，后台后及重连后临时文件均为 0，同名重试成功 |
| 64 MiB large-only | PASS，209.6 秒，下载缓存、实际导出均为 67,108,864 字节；回传后服务端内容一致 |
| 离线与脚本检查 | acceptance 17/17、GUI runner 2/2 PASS；Python compileall、相关 diff 空白及文档链接检查通过 |

64 MiB SHA256：`3b6a07d0d404fab4e23b6d34bc6696a6a312dd92821332385e5af7c01c421351`。实际文件名与本轮预期一致，目录为 Download；选择器返回 18,950 ms、打开 18,960 ms、复制结束 19,041 ms、关闭 19,042 ms，阶段均成功，关闭后摘要与源一致。以上均相对本次保存开始，复制耗时 81 ms，关闭 1 ms。

先前失败分别包括私有缓存预设路径不可读、UITest 文件名丢字、长交互覆盖较早摘要、同名重跑等待覆盖确认，不能直接归为产品文件损坏。驱动现对文件名回读后再保存，持续收集本轮序号日志，并仅确认本轮合成文件覆盖；缺失摘要依然失败，不用旧文件或成功提示替代证据。

新增脚本、复现方法及限制见 [acceptance 说明](../../tests/acceptance/README.md) 和[本轮记录](../changes/2026-12-25-04-sftp-fix-retest.md)。原始结果在忽略目录 `build/sftp-retest-20261225/results/`，其中 `targeted-gui-results.json` 为四项专项、`export-diagnostics.json` 为最终导出证据，各次失败记录另保留。诊断哈希增加额外读取和时序；未复跑全部 GUI 12 场景，不宣称所有分支或未插桩生产包全部通过。手机、板端保持暂停；监控首次刷新、真实模型及系统服务正向恢复限制继续保留。

## 版本、环境与证据口径

| 范围 | 版本/日期 | 使用方式 |
| --- | --- | --- |
| 最新完整 GUI | `750af32`，12 月 23、25 日 | 当前候选结论，以 25 日补测更新覆盖缺口；此前未关闭的问题继续保留 |
| 全分支审计 | 12 月 22 日，25 个引用/15 个快照/14 组应用配置 | 23 日核对 25 个 SHA 均未变化；明确属于历史轮次，没有冒充 25 日逐分支重跑 |
| 较早完整本地 SFTP | 原工作区历史基线 | 单独保留 11/12 等历史结果，不外推为最新 GUI 通过 |

不同版本、文件组、进程场景、子断言及重复次数不相加为统一通过率。后端业务状态 `health_failed` 或 `unverified` 也不自动等于测试失败：须看该场景预期与实际是否一致。

- 已核实仓库和远程为 HarmonySCP / `Kabuki-point/HarmonySCP`。原工作区保留在旧 SFTP 分支，最新 GUI 为独立 worktree；指定桌面路径在该 WSL 环境不存在，测试使用隔离快照，没有覆盖已有未提交修改。
- 使用现有 DevEco Studio 26.0.0.865、SDK/JBR/Node/OHPM；Stage，目标 API 26、最低 API 24，C++17。模拟器为 x86_64 / API 26，平板分辨率 2880×1920。未修改全局工具设置，未执行 `clean`。
- 原始候选 HAP 单独构建成功；GUI 使用 `git archive` 隔离副本，仅改变 bundleName 为 `com.example.har_scp.test750`，保护正式应用 Preferences 和有限长度处置历史。25 日新增真实 NAPI 测试入口及契约套件，不改变生产业务源码。快照准备检查中，86 个生产文件逐字节一致。此结果不是原 bundle 数据升级验收。
- 本地 GUI 通过真实 ArkUI、NAPI、打包 libssh2 和 SSH 通道操作环回 Paramiko 夹具；Agent 使用实际 HTTP 和合成模型。服务状态、日志、start、健康响应为受控夹具，不等于真实 systemd/模型验收。
- 板端使用已有专用无口令密钥和 known_hosts 严格验证；没有新增信任、修改 authorized_keys、提权或向板端/模拟器复制私钥。板端通过结果来自**宿主编译的产品 Native 客户端**，不是模拟器 HAP 直接连接板端。
- 宿主测试使用官方 libssh2 1.11.1 / OpenSSL 后端；源码包 SHA256：`d9ec76cbe34db98eec3539fe2c899d26b0c837cb3eb466a56b0f109cabf658f7`，与既有 NOTICE 一致。宿主结果不替代打包 ARM64 库或 HarmonyOS 客户端真机验收。

## 自动化、构建与接口测试汇总

| 项目 | 12 月 23 日 | 12 月 25 日 | 证据边界 |
| --- | --- | --- | --- |
| 原候选/隔离应用 HAP | 构建 PASS | 复用相同候选生产 HAP | 构建不是设备运行证明 |
| 隔离 ohosTest | 构建、安装 PASS | 新契约包构建、安装及执行 PASS | SDK 自定义 Runner，安装与测试结论分开记录 |
| Node 控制器 | 6/6 文件组 PASS | 6/6 文件组 PASS | monitor、transport、assistant、recovery、trusted、external-agent；不覆盖 ArkUI 刷新 |
| Python Agent | 16/16 PASS | 16/16 PASS | 合成模型、环回 HTTP |
| 跨进程实际 HTTP | 4/4 PASS | 4/4 PASS | Native 端为测试适配；实际 NAPI/GUI 链路另列 |
| HTTP 413 完整响应 | 100/100 PASS | 100/100 PASS | 33000 字符 padding，完整解析 413 JSON / body_too_large |
| 候选原始 Native 集成 | 17/17 进程场景 PASS | 17/17 进程场景 PASS | 没有放宽候选原始超时 |
| 扩展 SFTP Native | 8/8 进程场景 PASS | 8/8 进程场景 PASS | 原工作区扩展测试链接最新候选生产源码，场景内有多项子断言 |
| 本机 Native 大文件追加 | — | 9 条 PASS | 临时合成公钥；空/1 MiB/64 MiB 双向逐字节、同名保护及独立文件系统检查 |
| 设备 mock 契约 | 9/9 PASS | 不作为真实 Native 证据 | 23 日加载 preview mock 的历史结果保留，不冒充 NAPI 实测 |
| 真实设备 NAPI 契约 | 未完成 | 平板 7/7、手机 7/7 PASS | `nativeAvailable=true`；同一套契约在两镜像执行，不称为 14 个不同用例 |
| 原离线驱动回归 | 2/2 PASS | 历史保留 | 清理失败仍落盘、Picker 图标范围 |
| 新增验收编排回归 | — | 7/7 PASS | 计划不联网、严格信任失败/超时安全跳过、保留清理错误、不提升 SKIP、拒绝正式 bundle、识别 HDC 码 0 的安装错误 |

Native 原始 17 场景：`ok`、`bad`、`reject`、`remote-close`、`stall`、`refused`、`sftp`、`terminal`、`pubkey-ok`、`pubkey-wrong`、`pubkey-encrypted`、`pubkey-password-only`、`pubkey-terminal`、`ops`、`ops-denied`、`ops-timeout`、`ops-overflow`。覆盖密码/私钥、指纹确认前不认证、SFTP、PTY、只读/恢复 exec、超时及有界输出。

扩展 Native 场景为前六项 SSH 加 `sftp` / `no-sftp`；SFTP 子断言包含中文空格名、空文件、独占同名保护、新建/重命名/删除、5000/5001 项边界、权限/不存在路径、符号链接及非空目录限制、双向取消/重试、旧连接/并发拒绝和资源生命周期。

真实 NAPI 七项覆盖实际库加载、非法端点、未认证/非法密钥参数、断开状态 SFTP/终端/exec、无范围恢复请求与幂等取消。25 日原始 Native 夹具关闭线程出现 EOFError 警告，主套件退出 0 且 17 场景断言通过；该警告仍保留。SDK 的 READ_PASTEBOARD、未签名包、资源及既有 C++ FILE deleter 告警不代表完成签名发布验收。

## 各模块联测

| 链路 | 结果 | 限制 |
| --- | --- | --- |
| GUI → NAPI → SSH → SFTP/PTY/只读 exec | 模拟器实际链路已执行；SFTP 最终 10/12 | 不是所有异常路径都通过 |
| GUI → 指纹/可信列表 → 显式确认 → 认证 | 登录指纹核对通过；25 日可信列表 5/5 | 登记、匹配、变化警告、显式更新、移除；确认前不发送密码 |
| 监控 → 页面切换/暂停/继续 | 重开后内存 30.0%、CPU 50.0% 和暂停/继续通过 | 首次进入卡片刷新仍失败 |
| 运维助手 → Native 只读检查 | 高占用进程实际 SSH exec，通过 | 不等于真实模型问答验收 |
| GUI → Agent HTTP → 调查 → Native 恢复 → 状态/健康复查 → 历史 | 23 日完整闭环 PASS | 实际 HTTP create=1、advance=6、夹具 start=1，记录 recovered；模型和服务均为合成夹具 |
| Agent 核对/取消授权、不可达、历史重开 | PASS | 核对阶段不创建任务、取消清令牌；不可达为 unverified；历史重开不重复启动 |
| Agent 运行中取消、真实 115 秒到期、SSH 断线 | 25 日纠正驱动后 PASS | 以本轮任务结束及 start 增量为准；到期未缩短生产期限，断线历史不重放 |
| Agent HTTP → 控制器 → 工具/恢复逻辑 | 四场景跨进程联测 PASS | Native 为适配，不代替设备 NAPI |
| 产品 Native → 真实板端 OpenSSH | 基础组 11 条 PASS | 宿主客户端；大文件另有失败，不能称完整 GUI 闭环 |
| 模拟器 HAP → 真实板端 → 真实系统服务/模型 | 未完成 | 板端后续停止、手机 GUI 搁置；其余前提不满足 |

跨进程四场景的预期与实际一致：normal 为 `recovered/start=1`；health503 为 `health_failed/start=1`；already-active 为 `already_active/start=0/modelCalls=0`；dropped-after-start 为 `unverified/start=1`。

Agent 首轮异常驱动错误匹配旧 unverified 历史，提前结束等待并切换了仍在合法授权内的任务，夹具曾累计一次 start。修正后等待本轮表单解锁和令牌清空，取消/到期/断线按 start **增量**验证；不能把累计值说成纠正后异常场景新增启动，也不能用旧历史提前宣告通过。

## 最新平板 SFTP 完整矩阵

12 月 25 日最终结果：**10 PASS / 2 FAIL**。原始驱动尝试与修正后的结果分开保留。

| 场景 | 结果 | 验证内容 |
| --- | --- | --- |
| management | PASS | 导航、刷新、新建、进入、重命名、取消编辑/删除、删除空目录 |
| failures | PASS | 同名哨兵、取消/确认文件操作、非空目录、不存在和无权限路径 |
| save-picker | PASS | 下载、取消保存、重新保存及设备 SHA256 |
| upload | PASS | 系统选择文件、上传内容一致、再次上传不覆盖同名哨兵 |
| cancel-upload | PASS | 有实际上传进度后取消、临时文件清理、同会话重试 |
| cancel-download | PASS | 有实际进度后取消、导航/操作禁用、缓存清理、重试 |
| background | PASS | 下载切后台、返回后重连及再次下载 |
| interrupted | PASS | 下载强制断线、缓存清理、重连及再次下载 |
| empty-large | **FAIL** | 空文件导出为 0 字节且 SHA256 正确；预期大文件导出未找到，哈希断言失败 |
| upload-interrupted | **FAIL** | 未发布最终目标、重连重试及内容一致通过，但远端仍有临时文件 |
| upload-background | PASS | 上传切后台不发布目标，重连回传和内容检查通过 |
| no-sftp | PASS | 子系统不可用提示、断开、恢复正常服务后重连 |

`large-only` 独立复核增加等待本轮实际导出匹配最长 20 秒后仍未通过。没有证据证明已有导出文件发生内容损坏；根因尚未确认。受此失败影响的大文件 GUI 上传子步骤仍未验证，不能写成整组完成全部子断言。

此前历史 SFTP 基线为 Native 8/8、真实 NAPI 离线契约 4/4、SSH GUI 7/7、SFTP GUI 11/12、旧驱动回归 2/2；当时空/64 MiB 双向导出与回传通过，唯一失败为断线上传临时文件残留。该历史版本结果不能覆盖最新候选的 10/12。23 日仅验证下载/丢弃及文件管理，也不能替代 25 日完整矩阵。

历史与候选 `sftp_transfer.cpp` 的 Git blob 同为 `e2d522a67b249a0928b74cbbe9b0da9442f3297a`。23 日尚属同实现风险的断线残留，25 日已在最新 GUI 实测复现。夹具删除本轮临时文件是测试清理，不算应用通过。历史细节见 [本地 SFTP 执行记录](../changes/2026-11-11-02-sftp-local-validation.md)。

## 跨机器 OpenSSH 与板端边界

23 日按当时要求未做跨机器实测；25 日用户补充板端后执行了以下测试。原 `openssh_probe.py` 只是文件/连接夹具探针，后续新增 `tests/acceptance/openssh_application.cpp` 才调用产品实际 SshClient/SFTP/PTY/exec，不能混为同一验证层。

| 项目 | 结果 | 说明 |
| --- | --- | --- |
| OpenSSH 基础应用 | 11 条 PASS | 现有公钥认证、可信摘要/拒绝、目录管理、空/1 MiB 双向内容、同名保护、真实 Linux 监控/磁盘/进程、PTY、断开和独立结果/清理检查 |
| 板端 64 MiB | 未通过 | 预算内未完成，观察到约 4 MiB 临时数据；保留失败，尚未确定产品根因 |
| 独立用户级 systemd 单元 | 环境步骤 PASS | 启动一次；不是产品系统服务正向恢复 |
| 产品 Native health | BLOCKED | 首次调用未通过，随后只读确认 curl 未安装；没有安装依赖 |
| 系统服务正向恢复 | BLOCKED | 账号仅有用户级 systemd，无免交互 sudo；产品固定使用系统级 systemctl，没有改权限绕过 |
| 模拟器完整应用直连板端 | 未验证 | 未复制 agent 专用私钥入模拟器，用户随后要求停止板端实测 |

独立板端目录和临时用户单元清理返回成功后，已停止后续板端实测；没有为文档整合再次连接板端。现有脚本仍支持明确授权后重跑，默认只生成计划，须添加 `--execute` 才联网。脚本存在不等于环境阻塞项已通过。

## 未验证、暂停与驱动修正

| 项目 | 最终状态 |
| --- | --- |
| 手机/紧凑 GUI 完整验收 | SKIP：用户明确要求先搁置；部分尝试保留，不给最终产品缺陷结论 |
| ARM64 HarmonyOS 客户端真机 | 未验证；Linux 板端不是该客户端真机验收 |
| 真实模型 | NOT_RUN：本轮没有可用模型凭据配置，不读取或调用付费模型 |
| 真实系统服务正向恢复 | BLOCKED：板端前提不满足，后续按要求停止 |
| 模拟器到真实板端的完整用户闭环 | 未验证；不以宿主 Native 结果替代 |
| 64 MiB GUI 上传后续步骤 | BLOCKED：导出前提未通过，脚本保留 |
| 旧分支逐一 GUI 全矩阵 | 未完成；此前按用户指示跳过异常独立 GUI，优先完整 GUI |
| 原正式应用的数据升级、签名发布验收 | 未完成；隔离包及无签名构建不提供该结论 |

23 日 GUI 原始尝试共 15 条，12 PASS、3 FAIL；三条失败为首次监控刷新及两次 SFTP 驱动/前置状态问题，后两项补测通过。这是尝试记录数，不是 15 个不同功能的最终通过率。

以下驱动/环境问题保留原记录，不能计为已确认产品缺陷：

- 23 日 SFTP 等待只识别 Text，漏掉 Button；随后重跑又遇到已有下载缓存导致按钮正确禁用。清理本轮缓存后最终下载/丢弃通过。
- 平板系统使用“下载”、文字“保存”，目录需先选中再点“打开”；旧手机脚本的 Download、固定三图标和单击进入假设不适用。修正定位后保存和上传内容检查通过，业务哈希及清理断言未放宽。
- OpenSSH 初始驱动在异步 Disconnect 后立即断言 idle；改成有界等待后基础组通过，大文件失败另行保留。
- 手机初始主包安装报 `9568337 / install parse unexpected`，系统稳定后同包重试成功。第一次缺主包时的七个 Native 加载错误为无效前置条件；重跑实际 NAPI 7/7 通过。HDC 安装失败可能仍返回进程码 0，新增安装器同时核对成功标志和隔离包元数据。
- 手机 GUI 初轮对屏幕外状态文案/滚动的等待不能直接证明登录失败；服务端认证已成功，后续 GUI 按用户要求搁置。
- 两实例并发时日志提示宿主剩余约 2 GB，低于 3 GB 阈值，随后改为串行。这不足以证明用户此前手动启动失败的唯一原因；无窗口启动的平板曾有 Guest OS Boot Completed 和有效 HDC 响应。

## 既有分支审计与合并关系

以下 HAP/Native 为历史精确快照结论；23 日核对引用未变，不是 25 日逐分支重跑。合并建议以本报告开头的最新失败与暂停范围为约束。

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

## 复现入口与结果产物

在指定版本的 GUI 源码目录使用现有工具链；跨机器参数使用测试主机和既有专用身份，报告不保存真实账号或私钥路径。

```sh
hvigorw --mode module -p module=entry@default -p product=default assembleHap --no-daemon
HARMONYSCP_TYPESCRIPT=/path/to/deveco/typescript/lib/typescript.js node --test \
  tests/ops/monitor.test.cjs tests/ops/transport.test.cjs \
  tests/ops/assistant.test.cjs tests/ops/recovery.test.cjs \
  tests/ops/trusted.test.cjs tests/ops/external-agent.test.cjs
/path/to/.venv/bin/python -m unittest discover -s tests/agent -p 'test_*.py'
/path/to/.venv/bin/python tests/agent/run_cross_process.py --node /usr/bin/node \
  --output build/agent-validation/http-composition.json
/path/to/.venv/bin/python tests/native/integration.py /path/to/ssh-client-test
# 在包含补充脚本的工作区
python tests/acceptance/test_acceptance.py
python tests/acceptance/summarize.py RESULT_FILES --output build/acceptance/summary.json
```

HTTP 413 回归使用 `HttpTests.post` 向 `/v1/runs` 发 `{padding: 'x' * 33000}`，连续 100 次检查 HTTP 413 和完整 JSON `error=body_too_large`。需要夹具的 HTTP/Linux `.test.cjs` driver 由组合测试或专用环境驱动，不当作无参数独立测试运行。

完整参数、宿主 Native 编译、严格 SSH 及安全跳过、可选 64 MiB、Linux 用户单元/健康检查、隔离快照、实际 NAPI、安装器和各 GUI 矩阵见 [验收脚本说明](../../tests/acceptance/README.md)。实际 NAPI 执行示例：

```sh
hdc -t DEVICE shell aa test -b com.example.har_scp.test750 \
  -m entry_test -s unittest OpenHarmonyTestRunner -s timeout 15000
```

| 产物目录/文件 | 内容 |
| --- | --- |
| `build/branch-audit-20261222/results/` | 分支引用、构建、Native 原始/适配结果及合并树 |
| `build/sftp-final-summary.json` | 早期完整本地 SFTP 两轮汇总和对应目录 |
| `build/pr-20261223/results/` | 23 日构建、Native、mock 契约、GUI 原始尝试与夹具最终计数 |
| `build/acceptance-20261225/results/` | 25 日补充验收原始与最终结果，包含两种模拟器 NAPI |
| 上述 25 日目录的 `sftp-final-results.json` | 12 组最终矩阵：10 PASS、2 FAIL |
| `sftp-large-final-results.json` | 独立大文件 GUI 复核失败 |
| `agent-gui-initial-results.json` / `agent-gui-results.json` | 原误匹配与纠正后的实际超时/断线结果 |
| `openssh-small-results.json` / `openssh-large-initial-results.json` | 板端基础通过和大文件失败，分别保留 |
| `explicit-limitations.json` / `suite-summary.json` | 暂停、阻塞及失败汇总；非全绿时非零退出 |
| `final-verification.json` | 凭据删除、端口关闭、README 零字节、NAPI 与 SFTP 计数核验 |

产物均位于忽略目录，不提交构建、设备日志、凭据或私钥。GUI 布局只在内存读取，临时诊断截图已删除。用户或分支作者在其他环境的真实模型/主机反馈不计入以上 agent 实测通过数。

## 初次整合时的清理、仓库与报告状态（历史）

- 板端独立目录和临时用户服务已清理；随后没有再做板端实测。未改系统安全、账户、远程访问或已有服务配置。
- 平板/手机隔离应用已卸载，各自本轮精确端口转发移除，清理时 fport ls 为 Empty。本轮已确认导出样本和诊断截图已清理；原正式应用数据保留。
- 本机夹具停止、两个凭据文件删除、三个监听端口关闭；两个由 agent 启动的测试模拟器均停止，未重置镜像或改全局内存设置。
- 测试任务没有修改生产功能、提交、推送或合并；GUI worktree 在测试结束时为干净状态。原工作区已有未提交测试改动及锁文件保留，根 README 为零字节。
- 测试收尾已检查文档相对链接、相关 `git diff --check`、Python 语法、七项离线编排、文件清单及敏感材料。原工作区锁文件既有 CRLF/尾随空白没有为使全局检查通过而修改。
- 本任务未创建 PR；此前 Draft PR 申请内容已准备，但当时缺少 GitHub 写入认证。本次仅整合报告，没有查询他人是否新建了远端 PR。

本报告统一采用截至 12 月 25 日的最新验证口径。两份来源保留为历史记录：[12 月 23 日完整报告](full-test-report-2026-12-23.md)、[12 月 25 日补充报告](remaining-tests-2026-12-25.md)。历史分支和更早 SFTP 的详细证据由相应章节链接追溯，不用旧版通过替代当前失败。

后续专项的清理和本地提交范围以[本轮改动记录](../changes/2026-12-25-04-sftp-fix-retest.md)为准；本地提交获用户授权，未推送或创建 PR。
