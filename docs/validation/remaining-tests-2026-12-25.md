# 补充验收报告（2026-12-25）

- 执行者：Codex；日期：2026-12-25（Asia/Shanghai）。
- 业务候选：feature/desktop-ui@750af325919672a1aec7631f9e99e399a55fb0e6；原工作区 feature/sftp-file-manager 保留原有未提交改动。没有修改生产实现或提交、推送、合并。
- 用户补充 Linux 板端后授权跨机器测试，并随后明确“板端如果无法测试就停止真机测试”。发现环境缺项后已停止板端后续测试，不安装依赖、不修改权限。

## 结论

本轮补测已结束，补充脚本已加入当前工作区；**不是全部通过**。平板 SFTP 为 10/12，通过的 Native 大文件测试不能抵消 GUI 导出失败。手机 GUI 按用户要求搁置，板端后续实测按用户要求停止；其余环境阻塞和未验证子步骤均保留。监控首次刷新仍有既有失败记录，本轮没有修改生产代码或宣称修复。

## 已完成结果

| 层次 | 本轮结果 | 边界 |
| --- | --- | --- |
| Node 控制器 | 6/6 文件组通过 | monitor、transport、assistant、recovery、trusted、external-agent |
| Python Agent | 16/16 通过 | 合成模型、环回 HTTP |
| 实际跨进程 HTTP | 4/4 通过 | 恢复、503、已运行不启动、启动后断线 |
| Native 原始集成 | 17/17 进程场景通过 | 产品原始测试，无放宽等待；夹具线程关闭时有 EOFError 警告，主套件退出 0、全部断言通过 |
| Native 扩展 SFTP | 8/8 进程场景通过 | 最新候选源码；目录 5000/5001 边界、取消/重试、资源生命周期 |
| 真实模拟器 NAPI | 平板 7/7、手机 7/7 通过 | 自定义 Runner；第一项及结束均断言 nativeAvailable=true，mock 为 false，因此不是 mock 通过 |
| 可信列表 GUI | 5/5 通过 | 登记、匹配、指纹变化警告、显式更新、移除；认证前不发送密码 |
| Agent 运行中取消 GUI | 通过 | 本轮任务结束、令牌清空、后续未启动 |
| Agent 实际授权超时 GUI | 通过 | 等待实际 115 秒授权期限，未新增 start；不是调整系统时钟或缩短生产期限 |
| Agent SSH 断线 GUI | 通过 | 任务历史 unverified，重连不重放启动 |
| 板端 OpenSSH 基础应用 | 11 条 PASS | 宿主编译的实际 SshClient/libssh2、现有专用公钥、SFTP 空/1 MiB 双向逐字节、同名保护、目录管理、真实监控/磁盘/进程、PTY、资源释放和独立远端结果检查 |
| 板端 64 MiB 追加 | 未通过 | 在传输预算内未完成；独立目录中观察到约 4 MiB 临时数据；原失败保留，不能据此单独判定产品根因 |
| 板端用户级 systemd | 环境步骤通过 | 独立临时用户服务启动一次；不是产品系统服务恢复通过 |
| 板端 Native health | 环境阻塞 | 首次实际调用未通过，随后只读确认 curl 未安装；未安装依赖 |
| 系统服务正向恢复 | 环境阻塞 | 账号仅有用户级 systemd，无免交互 sudo；产品固定使用系统级 systemctl，不改权限绕过 |
| 新增离线编排回归 | 7/7 通过 | 默认计划不联网、严格信任失败/超时跳过、清理失败保留汇总、不把跳过升级为通过、拒绝正式 bundle、拒绝 HDC 码 0 的安装错误 |

| Native 本机大文件追加 | 9 条 PASS | 实际 Native 空/1 MiB/64 MiB 双向逐字节与同名保护，临时合成公钥，完全本机夹具 |
| HTTP 413 重复回归 | 100/100 PASS | 实际环回 HTTP、完整错误 JSON |

## 原始失败和重跑

- 最初 OpenSSH 驱动在调用异步 Disconnect 后立即断言 idle，驱动失败。改为有界等待 idle 后，基础组完整通过。64 MiB 组的后续传输失败单独保留，不合并成全绿。
- Agent 首轮驱动匹配到旧 unverified 历史，导致错误地提前结束等待；随后场景切换影响了尚在运行的任务。这两条原始驱动失败保留。修正为等待本轮表单重新可用且令牌清空后，完整实际授权超时与断线测试通过。断言以 start 增量为准；夹具累计的一次 start 来自首次驱动异常切换后仍在合法授权内的任务，不称为纠正后异常场景的新增启动。
- 当前平板系统选择器为中文，使用“下载”和文字“保存”按钮；旧驱动使用 Download 和固定三图标选择器。保留原始未通过记录，只修改控件定位，继续核对文件哈希与清理，不放宽业务断言。

## 测试环境和保护

- 原指定桌面路径在本机不存在；已核实当前 Git 仓库和 GUI worktree。当前原工作区和 GUI worktree 的业务源码未被本轮更改。
- 模拟器原先未运行，通过已有 DevEco Emulator 命令行无窗口启动。MatePad 系统日志明确 Guest OS Boot Completed，HDC shell 可响应；不能把“看不到窗口”称为系统启动失败。第二个 Phone 实例启动日志提示宿主剩余约 2 GB，低于 3 GB 阈值，因此改为串行；没有清空镜像或修改全局内存设置。这是本次资源警告，不足以证明用户此前手动报错的唯一原因。
- 模拟器使用隔离 bundle com.example.har_scp.test750，只改变 bundleName；真实 NAPI 测试新增到隔离测试包，不替换生产接口。不把个人/正式应用历史挤出有限记录列表。
- 板端使用已有 known_hosts 和本地专用无口令密钥，严格校验，不新增信任或修改 authorized_keys，不向板端/模拟器复制私钥。仅创建 ownership marker 标记的本轮临时目录和独立用户级临时单元，记录清理通过后停止实测。
- 官方 libssh2 1.11.1 主机测试源码包 SHA256：d9ec76cbe34db98eec3539fe2c899d26b0c837cb3eb466a56b0f109cabf658f7；主机 OpenSSL 后端，不替代打包 ARM64 二进制。

## 新增可复现脚本

见 [tests/acceptance](../../tests/acceptance/README.md)：真实 Native/OpenSSH 应用客户端、严格连接及安全跳过编排、可选 64 MiB、Linux 临时用户单元/health/范围拒绝、隔离 NAPI 准备、宽/紧凑 GUI、可信列表、取消/真实期限/断线、完整 SFTP 矩阵和状态汇总。跨机器脚本默认仅计划，必须 --execute 才联网。新增脚本使用本机既有工具和依赖，不引入新版本库。

## 最终 SFTP、暂停范围与清理

平板 SFTP 12 场景最终为 10 PASS / 2 FAIL。通过 management、failures、save-picker、upload、cancel-upload、cancel-download、background、interrupted、upload-background、no-sftp。失败如下：

- upload-interrupted：强制断线没有发布最终目标，重连重试成功且内容一致，但仍留下远端临时文件；保留严格清理断言失败。
- empty-large：空文件导出已核对为 0 字节和正确 SHA256，大文件预期导出未在指定位置找到，导出哈希断言失败。独立 large-only 重跑等待实际导出匹配最长 20 秒后仍失败。没有证据证明已保存文件发生内容损坏；该 GUI 流程尚未通过，不能用 Native 大文件通过抵消。该组未完成的大文件 GUI 上传子步骤保留为未验证，脚本已补齐。

平板隔离应用已卸载，三条转发已清理，fport ls 为 Empty；本轮已确认导出样本和诊断截图已从设备删除，平板实例停止。手机 GUI 随后按用户明确要求停止并搁置，保留部分尝试和后续脚本，不给紧凑 GUI 完整验收结论。手机系统初始主包安装报 9568337，稳定后重试成功；第一次在主包未装好时执行的 7 个加载错误属于无效前置条件，保留日志，重新执行真实 NAPI 7/7 通过。手机 GUI 初轮对屏幕外文案的等待误报不作为最终产品缺陷。手机隔离应用已卸载、两条转发移除，fport ls 为 Empty，实例停止。两个本机夹具及临时凭据均已清理，未操作正式应用数据。真实模型没有配置凭据，本轮不调用真实模型；正向系统服务恢复前提不满足，不能把脚本存在说成实测通过。

## 复现、产物及最终检查

- 脚本入口：[补充验收 README](../../tests/acceptance/README.md)。跨机器默认仅生成计划，只有 --execute 才联网；按用户要求，本轮停止后没有再次连接板端。
- 本轮可审阅代码在 tests/acceptance/，包含 Native 客户端、编译入口、严格主机身份编排、Linux 用户单元/健康检查、快照准备、安装成功标志检查、真实 NAPI、可信列表/Agent/紧凑/SFTP GUI、离线回归与汇总。
- 命令：`python tests/acceptance/test_acceptance.py`；`PYTHONPYCACHEPREFIX=/tmp/harmony-acceptance-20261225/pycache python3 -m py_compile tests/acceptance/*.py`；其余完整参数示例见脚本 README，报告不记录真实账号、密钥路径或凭据。
- 结果位于忽略目录 build/acceptance-20261225/results/。sftp-final-results.json 是 12 组最终结果；原始驱动尝试、完整矩阵和 large-only 失败分别存放。agent-gui-initial-results.json 保留误匹配记录，纠正后的到期与断线结果在 agent-gui-results.json。板端基础和大文件结果分别保留，未混为通过。
- Phone GUI 记为 SKIP（用户暂停）；真实模型、板端健康/正向系统恢复和大文件 GUI 上传子步骤分别为 NOT_RUN/BLOCKED。不是因为脚本已写就宣布通过。
- 本轮未执行提交、推送、PR 创建或合并。原分支既有未提交修改和锁文件保留；根 README 保持零字节。

最终检查：本轮文档相对链接、`git diff --check -- docs tests entry/src/ohosTest`、17 个新增验收文件清单和敏感材料检查通过；Python 语法检查及离线回归 7/7 通过。GUI 工作树 Git 状态为空。两个夹具凭据文件不存在，三个本机监听端口已关闭，两个本轮模拟器均停止。最终证据见 `build/acceptance-20261225/results/final-verification.json`；汇总保留失败/暂停，非全绿。

跨机器边界：本轮板端通过来自宿主编译的产品 Native 客户端，不是模拟器 HAP 直接连接板端的完整 GUI 闭环。没有将 agent 专用私钥复制入模拟器；该端到端路径在用户要求停止板端测试后保留未验证，不能用宿主结果替代。

## 后续整合说明（2026-12-25）

本报告保留为当时测试事实的历史记录。统一结论、最新补测状态、模块联测、失败及暂停边界请阅读 [综合测试报告](full-test-report-2026-12-25.md)。
