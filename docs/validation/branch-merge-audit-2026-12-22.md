# 分支测试与合并评估（2026-12-22）

## 结论

**不建议现在无条件批量合并全部分支。** 多数旧功能早已进入 main；新增运维分支的构建、Native 和逻辑测试通过，Git 也可合并，但旧监控页面存在已复现的首次加载刷新问题。新版完整 GUI 的大屏集成检查通过，应将其已验证范围与旧分支代码区分。

本次只抓取远端、测试和评估，没有提交、推送、变基或把功能合入主线。

## 范围和版本

- 起止两次 fetch 后引用一致，主线为 `origin/main=2c57bdc5`；最新外部 Agent 为 `10b2f5f7`。
- 覆盖 25 个本地/远程分支引用、15 个不同提交快照、14 组不同应用源码配置。相同提交/应用配置复用相应结果，映射见忽略目录中的 refs.json 和 summary.json。
- 原始排除本地 `feature/desktop-ui` 的分支合并评估。用户后续明确要求独立 GUI 异常先跳过，或测试本地完整 GUI；因此停止逐分支 GUI 矩阵，额外测试 `/mnt/d/HarmonySCP-desktop` 的当前未提交 GUI，基于 `1a51d965`。
- 指定的 `~/Desktop/harmony_connect/HarmonySCP` 在 WSL 中不存在；已核实当前仓库及远程地址，分支样本用 git archive 输出到隔离目录。未切换当前工作树，既有未提交内容未混入已提交分支样本。
- SHA 源快照与合并树的代码对应：所有尚未进入 main 且可清洁合并的分支，合并后 entry、AppScope、构建配置与所测候选相同；无需假定冲突解决后的代码已通过。

## 逐分支结论

表中“构建”指 HAP 构建成功，不代表设备功能全部通过。

| 分支/代表引用 | 提交 | HAP | Native 集成 | 合并判定 |
| --- | --- | --- | --- | --- |
| `origin/feature/sftp-file-manager` | `c70fc0e2` | PASS | 原套件断线等待失败；适配副本完整通过 | 已在 main，无须再合并 |
| `origin/feature/sftp-single-file` | `12a1e6db` | PASS | 原套件断线等待失败；适配副本完整通过 | 已在 main，无须再合并 |
| `feature/ssh-key-auth` | `bacc3066` | PASS | 通过 | 不重复合并：等价补丁已入主线，直接合并有冲突 |
| `feature/termark-phone` | `46b5ce3b` | PASS | 原套件断线等待失败；适配副本完整通过 | 已在 main，无须再合并 |
| `origin/main` | `2c57bdc5` | PASS | 通过 | 已在 main，无须再合并 |
| `origin/mullen/minest-ssh` | `4b459561` | PASS | 原套件断线等待失败；适配副本完整通过 | 已在 main，无须再合并 |
| `test/main` | `616899e5` | PASS | 原套件断线等待失败；适配副本完整通过 | 已在 main，无须再合并 |
| `origin/feature/external-ops-agent` | `10b2f5f7` | PASS | 通过 | 有条件：旧监控问题；外部 Agent 还未接页面 |
| `origin/feature/readonly-ops-v2` | `fd1035fb` | PASS | 通过 | 有条件：无 Git 冲突，但共享旧监控 UI 阻塞未处理 |
| `origin/feature/service-recovery-v3` | `b4e7b50f` | PASS | 通过 | 暂缓单独合入：旧监控问题，且缺后续恢复按钮修复 |
| `origin/feature/ssh-key-auth` | `221b6d6a` | PASS | 通过 | 已在 main，无须再合并 |
| `origin/feature/ssh-monitor-v1` | `e5a26e5e` | PASS | 通过 | 有条件：无 Git 冲突，但共享旧监控 UI 阻塞未处理 |
| `origin/feature/ssh-ops-verification` | `45b7736d` | PASS | 通过 | 有条件：无 Git 冲突，但共享旧监控 UI 阻塞未处理 |
| `origin/feature/termark-phone` | `83175aee` | PASS | 原套件断线等待失败；适配副本完整通过 | 已在 main，无须再合并 |
| `origin/feature/trusted-server-registry` | `1a51d965` | PASS | 通过 | 有条件：无 Git 冲突，但共享旧监控 UI 阻塞未处理 |

同提交的本地 `test/*` 分支只是历史验证别名；已合入主线的早期功能分支和旧测试分支不必再次合并。`feature/termark-phone=46b5ce3b` 与远端 `83175aee` 业务源码配置相同，分别运行各自 Native 套件，复用一份应用构建。

本地 `feature/ssh-key-auth` / `test/ssh-key-auth=bacc3066` 直接合并会冲突：docs/README.md、ssh_client.cpp 和两份 Native 集成测试。`git cherry 221b6d6 bacc3066` 的三个提交全部标为 `-`，属于远端已包含的等价补丁，不建议为重复改动解决这些冲突。

## 实际测试结果

| 项目 | 结果 | 证据边界 |
| --- | --- | --- |
| 分支 HAP | 14/14 构建成功并检查 ELF 架构 | 新版本包含双 ABI，早期历史基线有 ARM64-only 包 |
| Native 编译 | 15/15 成功 | 宿主机 libssh2 1.11.1 / OpenSSL 3，不替代 ARM64 设备 |
| Native 原始完整套件 | 9/15 直接通过 | 另外 6 个旧套件先在 remote-close 的 5 秒等待失败 |
| Native 超时适配副本 | 上述 6/6 完整重跑通过 | 仅生成副本，将 remote-close 等待放宽至 30 秒、进程等待至 60 秒，未修改分支源码或原测试；原失败保留 |
| 运维控制器 | V1 2/2、V2 3/3、V3/delivery 4/4、verification 4/4、trusted 5/5 文件组通过 | DevEco TypeScript 转译的逻辑/桩测试，不覆盖 ArkUI 刷新 |
| 外部 Agent 控制器 | 6 组通过 | 另外 HTTP/Linux driver 需要专用环境，不按独立文件失败认定产品失败 |
| 外部 Agent Python | 16/16 通过 | 本机 HTTP，合成模型，无真实 API 费用 |
| 合成模型跨进程 HTTP | 4/4 通过 | 恢复、503、已运行、启动后断线；启动次数和结果符合预期；SSH 为测试适配 |
| 各分支独立 GUI | 未完成全矩阵，按用户指示跳过其余异常路径 | 不将驱动/视口失败计为产品失败，不宣称各分支 GUI 全通过 |
| 本地新完整 GUI | 7/7 最终检查组通过 | 当前未提交大屏版本，不替代旧分支和窄屏验收 |

Native 测试覆盖各快照实际具备的 SSH 密码/私钥认证、SFTP、PTY 和有界 exec/恢复；各自用例名及数量见 native-results.json。首次 socket 受沙箱限制的任务授权后重跑；未关闭主机身份验证。

### 已确认的旧 GUI 阻塞

在 `10b2f5f7` 原始 HAP 上，经本机 SSH 夹具采样，采样时间、网络和两个挂载点持续更新，但首次打开监控的内存卡片停留在 `— / 总计 —`。退出并重新打开同一会话的监控，立即显示 `700.0 KiB / 总计 1000.0 KiB`。观察值保存在 monitor-reopen.json。未以修改业务代码或放宽数据断言消除失败。

以下六个提交的 MonitorPanel.ets SHA-256 完全相同：e5a26e5e、fd1035fb、b4e7b50f、45b7736d、1a51d965、10b2f5f7，哈希为 `100e9f77ca156520679309a3b928a1033955cbbd264bcd429cd33cbd22aa4d54`。因此其它同实现分支也有该风险；不是声称已逐个在设备上复现。

旧 V3/delivery 还没有 `054e53c` 的恢复按钮修复：b4e7b50f 的 RecoveryPanel 在普通 controller 字段异步初始化后，用它作为按钮 enabled 条件；后续版本新增响应式 ready 状态。本次该项为代码与既有修复记录核对，不冒充新一轮逐分支 UI 复现。

### 新完整 GUI 的额外验证

源码基于 `feature/desktop-ui@1a51d965` 加当前未提交修改，构建成功并安装。测试前后跟踪/新增源码文件哈希全部一致，没有改动用户 GUI 代码。

1. 指纹与夹具可信值一致后才认证，登录成功。
2. SFTP 表格选择 audit.bin，真实下载到可保存状态并丢弃。
3. SSH 终端创建真实 PTY 并返回文件页。
4. 大屏监控首次读取内存为 30.0%，暂停、继续及切回后仍为 30.0%。
5. 助手页实际提示“本地终端 Agent 尚未接入，可使用上方只读检查。”；高占用进程按钮通过真实 SSH exec 返回结果。首轮用不完整文案匹配失败，按页面实际完整文案补测后通过，不计为业务缺陷。
6. 服务恢复按钮可用，生成建议、显示显式启动确认并取消；未确认启动。
7. 主动断开后回到准备连接。

这证明大屏已有 GUI 的集成路径可用，不证明外部 Agent 已接入该页面；该 UI 工作树尚不含外部 Agent 的 10b2f5f7 提交。没有测试真实 Linux/systemd、真实模型、ARM64 真机和新 GUI 窄屏路径。

## 建议的合并顺序与门槛

1. 已在主线的旧分支不重复合并；本地等价补丁私钥分支不再合并。
2. 先处理已提交旧 GUI 的监控卡片刷新，或明确把经过审核/提交的新 GUI 一同纳入集成；当前大屏通过不能自动扩展为 Phone/窄屏通过。
3. Git 实际祖先链为 `main → ssh-ops-verification → trusted-server-registry → external-ops-agent`。修复与验收后，从一个整合点合入即可，不必逐个合 V1/V2/V3。较小稳定整合点为 trusted；external 额外包含后端 Agent 能力。
4. 外部 Agent 如只按后端/接口能力交付，其本地测试已通过；若按完整用户功能交付，需补页面或本地终端接入及相应设备闭环验收。
5. 本报告不授权或执行实际合并。没有“所有新增分支现在都可无条件合并”的结论。

## 复现和产物

原始脚本与日志在 `build/branch-audit-20261222/results/`，隔离快照及驱动在 `/tmp/harmony-branch-audit-20261222/`。results/summary.json 汇总版本、构建、Native、合并树和新 GUI 结果；不含凭据或私钥。

- Native：g++ C++17 编译该快照的 ssh_client_test.cpp 和实际存在的 ssh_client/sftp_transfer/terminal_session/ops_exec，链接主机 libssh2 静态库、libcrypto、zlib，再用项目 .venv 执行 integration.py。
- libssh2 官方源码包 SHA-256 为 `d9ec76cbe34db98eec3539fe2c899d26b0c837cb3eb466a56b0f109cabf658f7`，与既有第三方记录一致，只用于隔离测试工具链。
- HAP：项目现有 DevEco SDK/JBR/Node，`ohpm install` 后 `hvigorw --mode module -p module=entry@default -p product=default assembleHap --no-daemon`。没有使用 clean。
- Node：`HARMONYSCP_TYPESCRIPT` 指向现有 DevEco TypeScript，执行各快照的 tests/ops/*.test.cjs；需要夹具的两个 driver 由跨进程组合测试或专用环境驱动。
- 外部 Agent：运行 tests/agent/test_agent.py 和 run_cross_process.py 默认合成模式；没有读取真实模型密钥、执行真实 Linux 适配或启动用户服务。
- 合并可行性：只在 /tmp 共享对象的隔离仓库运行 merge-tree --write-tree，没有更新源码仓库分支、索引或提交。

测试结束后已停止本机 SSH 夹具、删除凭据和本轮设备转发，移除本轮设备截图，并重启已测试的新 GUI 清空合成表单。没有清空用户 Preferences。系统包目录权限不允许读取原安装 HAP；测试前保存了本地 UI 构建包，最终保留的是重新构建并已验证的新 GUI。
