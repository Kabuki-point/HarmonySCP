# HarmonySCP 综合测试报告

- 整理日期：2026-12-25（Asia/Shanghai）；整理与本轮实测：Codex。
- 本报告汇总分支审计、模块联测、补充验收和断线/大文件专项。**本次整理未重新执行应用测试**；下列结果保留各自实际版本、执行者和范围。
- 整理前本地测试分支：`feature/sftp-file-manager @ 092a902`，其中 `cf7f293` 包含断线清理修复、测试脚本和报告；尚未推送。
- 本次 GitHub API 只读核对：`main @ 2c57bdc5e7284bc7d3258900e99f38d833cc60e3`，`feature/desktop-ui @ ac91a7fb76acf27989cd5fc9f7993ace0bf381e8`；开放 PR 列表为空。远端分支列表未列出 `feature/sftp-file-manager`，本地旧 origin 引用不能作为当前远端存在的证据。

## 当前结论与合并条件

**断线上传清理与 64 MiB 本地 GUI 闭环已通过专项复测；完整 GUI 合并申请应保持 Draft，尚无证据支持直接合并当前远端版本。**

| 事项 | 当前状态 | 版本与合并含义 |
| --- | --- | --- |
| 上传强制断线后临时文件残留 | 修复组合快照专项 PASS | 修复在本地 `cf7f293`；原始 `750af32` 及当前远端 `ac91a7f` 均未包含该 Native 修复，须纳入实际合并代码后复验 |
| GUI 64 MiB 下载、保存、上传回传 | 诊断组合快照专项 PASS | `750af32` 加清理补丁及测试诊断；内容一致，不代表未插桩包或完整 12 场景已重跑 |
| 首次进入监控卡片不刷新 | 既有 FAIL，未关闭 | 本轮实测基线 `750af32` 失败、重开后正常；新远端提交修改 RecoveryPanel，并未修改 MonitorPanel，不能据此宣布该问题修复 |
| 处置记录终态不立即刷新 | 远端已提交修复，有其他执行者复验记录 | `9c1bd25` 改 ForEach 键，已包含于 `ac91a7f`；本轮 Codex 未在该版本重跑 |
| 真实 Linux/systemd 的完整设备 UI 闭环 | 未完成 | 宿主 Native 基础通过不替代设备闭环；板端后续按用户要求停止 |
| 手机 GUI、ARM64 客户端真机与签名发布 | 暂停或未验证 | 手机 GUI 暂停；Linux 板端不是 ARM64 HarmonyOS 客户端验收 |

合并前应把本地修复纳入实际候选，确认首次监控刷新问题，并针对最终 SHA 验证完整 SFTP 矩阵及受影响的恢复记录页面；真实主机/设备缺口须保持可见。Git 可合并、构建成功和产品验收通过分别判断，不把暂停或环境阻塞计为 PASS。

## 版本及证据来源

| 版本/轮次 | 实际内容 | 证据使用方式 |
| --- | --- | --- |
| 12 月 22 日分支审计 | 25 个引用、15 个快照、14 组应用配置 | 历史精确版本；23 日核对引用未变化，不是 25 日逐分支重跑 |
| `750af32`，12 月 23、25 日 | 完整 GUI、运维/Agent 联测、真实 NAPI、SFTP 完整矩阵 | 本轮 Codex 的业务基线；按下述专项更新缺口 |
| `750af32` + 本地清理补丁 + 导出诊断 | 平板断线/后台/Picker/64 MiB 专项 | 对应本地 `cf7f293` 修复及准备脚本；不是未经修改的 GUI 提交 |
| `9c1bd25` → `6e6fd6f` → `ac91a7f` | 处置记录刷新修复、补验文档、密钥/SFTP 夹具扩展 | 本次只读核对 GitHub 差异；生产代码差异仅 RecoveryPanel，另有测试/文档；不标为 Codex 新实测 |

远端的[模拟器与真实 DeepSeek 回归记录](https://github.com/Kabuki-point/HarmonySCP/blob/ac91a7fb76acf27989cd5fc9f7993ace0bf381e8/docs/validation/desktop-ui-regression.md)及[未验证事项移交](https://github.com/Kabuki-point/HarmonySCP/blob/ac91a7fb76acf27989cd5fc9f7993ace0bf381e8/docs/validation/unverified-handover.md)由 DSH agent 等执行者记录：包括真实 DeepSeek + 合成 SSH 的受控闭环、处置记录刷新、私钥异常、SFTP 小文件往返和其他异常路径。这些是已提交的外部验证记录，不能写成 Codex 调用了真实模型或已完成真实 systemd 设备验收；其中实际 HAP 基于 `9c1bd25`，后两次提交为文档/夹具。

各层结果、同一套用例在不同镜像的重复次数以及子断言不相加为总覆盖率。`health_failed`、`unverified` 等业务状态应按场景预期判定，不能仅凭名称视为测试失败。

## 最新专项实测：断线修复与大文件

| 实测组 | 结果 | 核验内容 |
| --- | --- | --- |
| 当前 SFTP 分支 + 修复 Native | 9/9 PASS | 真实环回中断、账号隔离、其他上传临时文件保护、正确身份重连清理、重试 |
| GUI 基线 + 同一修复 Native | 增强专项 9/9 PASS；原始回归 17/17 PASS | SSH、密码/公钥、SFTP、PTY、受限 exec、拒绝/超时/溢出 |
| 隔离诊断 HAP | 构建、安装 PASS | assembleHap；核对 pack.info 与安装成功标志后运行，构建与运行分别记录 |
| save-picker | PASS，59.9 秒 | 1 MiB 中文空格名，取消再打开，缓存/实际导出大小和 SHA256 一致 |
| upload-interrupted | PASS，78.3 秒 | 未发布最终目标；断线后临时文件 1、同身份重连后 0；同名重试内容正确 |
| upload-background | PASS，77.4 秒 | 即时及重连后临时文件均为 0；同名重试成功 |
| large-only | PASS，209.6 秒 | 64 MiB 下载、系统选择器保存、实际文件读回，再上传到服务端比较内容 |
| 离线回归 | acceptance 17/17、GUI runner 2/2 PASS | 编排/信任/清理边界、导出分类、日志覆盖、文件名丢字重试 |
| 复现与静态检查 | PASS | 5 个准备源文件逐字节复现；7 个开测输入哈希不变；Python compileall、暂存空白/敏感材料/文档链接检查 |

64 MiB 源、缓存和实际导出均为 **67,108,864 字节**；SHA256 为 `3b6a07d0d404fab4e23b6d34bc6696a6a312dd92821332385e5af7c01c421351`，回传内容同样匹配。实际文件名与本轮预期一致，目录为 Download。相对本次保存开始：选择器返回 18,950 ms，打开 18,960 ms，复制结束 19,041 ms，关闭 19,042 ms；即打开 10 ms、复制 81 ms、关闭 1 ms，均成功。

早期导出失败的诊断发现：HDC 预设私有缓存路径不可读、UITest 输入丢字、长交互覆盖缓存摘要，以及同名重跑的覆盖确认。它们不能直接归为内容损坏。最终驱动回读文件名、持续采集本进程/最新序号日志，并仅对本轮合成文件确认覆盖；缺少摘要仍判失败，不用旧文件或保存提示替代证据。初轮及文件名失败的原始记录保留，后续驱动失败原因见[专项记录](../changes/2026-12-25-04-sftp-fix-retest.md)。

**本次是 4 项专项通过，不是完整 SFTP 12/12 重跑。** 诊断只注入隔离 SftpPanel，异步摘要增加读取和时序；生产 GUI 工作树未修改。清理补丁只在进程内记住最多 64 条已确认创建的路径，权限、超时、进程退出、发布状态不明与同路径替换竞态仍有限制。

## 既有构建、接口及模块联测

下表为 12 月 23、25 日对 `750af32` 的实际记录；没有在本次文档整理中重新执行，亦不自动外推到 `ac91a7f`。

| 项目 | 实际结果 | 证据边界 |
| --- | --- | --- |
| 原候选/隔离应用及 ohosTest HAP | 构建、安装 PASS | 构建不是设备运行证明；隔离包不验证正式包数据升级 |
| Node 控制器 | 6/6 文件组 PASS | monitor、transport、assistant、recovery、trusted、external-agent；不覆盖 ArkUI 首次刷新 |
| Python Agent | 16/16 PASS | 环回 HTTP，合成模型 |
| 实际跨进程 HTTP | 4/4 PASS | 恢复、503、已运行不启动、启动后断线；Native 为测试适配 |
| HTTP 413 回归 | 100/100 PASS | 33000 字符 padding，完整解析错误 JSON |
| 原始 Native | 17/17 进程场景 PASS | 候选原始超时未放宽；夹具关闭时 EOFError 警告保留 |
| 扩展 SFTP Native | 8/8 进程场景 PASS | 5000/5001 项边界、权限/不存在、符号链接/非空目录、取消重试、生命周期 |
| 本机 Native 大文件 | 9 条 PASS | 空/1 MiB/64 MiB 双向逐字节、同名保护与独立文件系统检查 |
| 真实 NAPI 契约 | 平板 7/7、手机 7/7 PASS | `nativeAvailable=true`；两镜像同套契约，不称为 14 个不同用例 |
| 历史 mock 契约 | 9/9 PASS | 仅 mock，不作为真实 Native 证据 |
| 可信列表 GUI | 5/5 PASS | 登记、匹配、变化警告、显式更新、移除；确认前不发送密码 |
| GUI → NAPI → SSH → SFTP/PTY/只读 exec | 实际链路执行 | SFTP 完整历史矩阵 10/12；专项修复结果另列，不合成新总数 |
| GUI → Agent HTTP → Native 恢复 → 复查 → 历史 | 受控闭环 PASS | create=1、advance=6、夹具 start=1，记录 recovered；不是实际 systemd |
| Agent 取消/真实 115 秒到期/SSH 断线 | 修正驱动后 PASS | 以本轮任务结束、令牌清空和 start 增量核验；历史不重放 |
| 监控重开、暂停/继续 | PASS | 内存 30.0%、CPU 50.0%；不抵消首次卡片刷新 FAIL |

Agent 异常首轮曾误匹配旧 unverified 历史而提前切换任务；修正后以当前表单解锁、令牌清空和 start 增量验证。历史累计的一次 start 不视为纠正后异常组新增启动。SDK 的 READ_PASTEBOARD、未签名包、资源及 C++ FILE deleter 告警保留，未声明签名发布验收完成。

## 完整 SFTP 历史矩阵及后续状态

`750af32` 在 12 月 25 日完整矩阵为 **10 PASS / 2 FAIL**，是修复前的历史事实。

| 场景 | 修复前完整矩阵 | 后续专项及当前含义 |
| --- | --- | --- |
| management | PASS | 导航、刷新、新建/重命名/删除、取消确认；本次专项未重跑 |
| failures | PASS | 同名哨兵、权限/不存在、非空目录等；本次专项未重跑 |
| save-picker | PASS | 后续诊断组合快照再次 PASS |
| upload | PASS | 选择器上传内容与同名保护；本次未单独重跑 |
| cancel-upload | PASS | 进度后取消、临时文件清理及重试；本次未重跑 |
| cancel-download | PASS | 进度后取消、缓存清理及重试；本次未重跑 |
| background | PASS | 下载切后台、重连重试；本次未重跑 |
| interrupted | PASS | 下载断线、清缓存、重连重试；本次未重跑 |
| empty-large | FAIL | 空文件已通过；当时大文件预期导出未匹配，回传被阻塞。后续 large-only 的 64 MiB 完整闭环 PASS，整组未重跑 |
| upload-interrupted | FAIL | 残留 1 个临时文件；加入清理补丁后专项 PASS，重连后为 0 |
| upload-background | PASS | 后续组合快照再次 PASS |
| no-sftp | PASS | 子系统不可用、断开及恢复重连；本次未重跑 |

较早 SFTP 基线为 Native 8/8、NAPI 4/4、SSH GUI 7/7、SFTP GUI 11/12；其空/64 MiB 往返已通过，唯一失败为上传断线残留。不同版本的 11/12、10/12、后续 4/4 专项不能相加或改写成最终候选全绿。详细历史见[本地 SFTP 执行记录](../changes/2026-11-11-02-sftp-local-validation.md)。

## 跨机器及仍未验证项

用户补充板端后做过宿主编译的产品 SshClient/OpenSSH 基础组，随后发现环境缺项并按用户要求停止。没有在本次整理中连接板端，也没有重启手机测试。

| 项目 | 实际状态 | 边界 |
| --- | --- | --- |
| 真实板端 OpenSSH 基础应用 | 11 条 PASS | 宿主 Native；空/1 MiB 往返、同名保护、目录、真实监控/磁盘/进程、PTY、清理 |
| 板端 64 MiB | FAIL，未复验 | 预算内未完成、约 4 MiB 临时数据；本地 64 MiB PASS 不抵消板端失败，根因未确定 |
| 板端独立用户级 systemd | 环境步骤 PASS | 不是产品系统服务正向恢复 |
| 产品 Native health | BLOCKED | 只读确认 curl 缺失，未安装依赖 |
| 系统服务正向恢复 | BLOCKED | 无免交互系统级权限；未改权限或提权绕过 |
| 模拟器 HAP → 真实板端完整闭环 | NOT_RUN | 没有复制专用私钥入模拟器，板端后续暂停 |
| 手机/紧凑 GUI 完整验收 | SKIP | 用户暂停；手机 NAPI PASS 不等于手机 GUI 验收 |
| ARM64 HarmonyOS 客户端、签名包、正式应用升级 | NOT_RUN | 未由本轮实测覆盖 |
| 真实模型 | 本轮 Codex NOT_RUN；其他执行者有受控通过记录 | 远端 DeepSeek 记录单独归属；不等于真实 Linux/systemd 验收 |
| 最终远端 `ac91a7f` 的完整矩阵与修复后候选 | 未由本轮 Codex 重跑 | 不能用旧 SHA 或临时组合快照替代最终合并 SHA |
| 各旧分支逐一 GUI 全矩阵 | 未完成 | 此前按用户指示优先完整 GUI，跳过异常独立 GUI |

跨机器脚本 `tests/acceptance/openssh_application.cpp` 使用实际产品 Native；`tests/native/openssh_probe.py` 仅是连接/文件探针，两者不混用。编排默认只生成计划，显式 `--execute` 才联网；停止后未再次执行。最初异步 Disconnect 立即断言 idle 的驱动错误已通过有界等待修正，板端大文件失败独立保留。

## 历史分支合并关系

[12 月 22 日分支审计](branch-merge-audit-2026-12-22.md)保留逐分支结果：15/15 Native 编译，9/15 原套件直接通过，另外六个仅在隔离副本将旧 remote-close 等待放宽后通过；14/14 应用配置构建并检查架构。不能写成全部原套件直接通过，早期包也非全部双 ABI。

已进入 `main` 的旧 SFTP、终端等历史提交不必重复合并；本地旧 ssh-key-auth 与远端存在等价补丁及直接合并冲突。运维 V1/V2/V3、恢复按钮修复、可信列表与外部 Agent 已包含于完整 GUI 历史，适合整体评审，不必逐个合旧 UI。**本地新增的 `cf7f293` 修复不属于“旧 SFTP 已在 main”的结论**，仍须进入最终候选。旧审计没有覆盖当前远端新提交的完整运行验收。

## 复现、证据和清理

复现入口见 [acceptance 脚本说明](../../tests/acceptance/README.md)、[专项记录](../changes/2026-12-25-04-sftp-fix-retest.md)和[大文件测试意见](sftp-large-export-advice.md)。运行前核对源码 SHA、隔离 bundle、现有 SDK 和空闲端口；不要并发操作同一设备 UITest。

| 本机忽略产物 | 内容 |
| --- | --- |
| `build/branch-audit-20261222/results/` | 历史引用、构建、Native 原始/适配结果 |
| `build/pr-20261223/results/` | 构建、Native、mock 契约、GUI 原始尝试 |
| `build/acceptance-20261225/results/` | NAPI、完整 SFTP 10/12、Agent、板端基础及大文件失败 |
| `build/sftp-retest-20261225/results/targeted-gui-results.json` | 后续 4 项专项 PASS |
| 同目录 `export-diagnostics.json` | 最终实际缓存/导出大小、SHA256、文件名、目录和阶段 |
| 同目录 Native 日志及 `final-verification.json` | 两套专项/完整回归、输入一致及清理核验 |

运行日志、构建产物、凭据和签名材料不提交；GUI 布局仅在内存读取。所有本轮隔离应用、精确转发及已确认属于本轮的导出文件已清理，夹具退出后凭据删除，监听端口关闭；本轮启动的模拟器停止，正式应用数据保留。根 README 为零字节，已有锁文件、设备测试及转储未纳入 `cf7f293`。未推送或合并。

本报告作为当前结论入口；[12 月 23 日完整报告](full-test-report-2026-12-23.md)及[12 月 25 日补充报告](remaining-tests-2026-12-25.md)保留原始事实，不覆盖历史失败。
