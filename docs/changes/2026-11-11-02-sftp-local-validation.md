# 完整执行本地 SFTP 测试

- 日期：2026-11-11（Asia/Shanghai）
- 执行者：Codex
- 分支：feature/sftp-file-manager；用户要求当前分支；未提交、未推送

## 需求与目的

继续补齐并实际执行全部本地 SFTP 测试，包含真实模拟器 GUI。用户明确排除完整跨机器应用测试脚本；本次不连接外部服务器，不扩展此前的 OpenSSH 探测脚本。

## 具体文件与操作

- tests/ssh-gui/run_sftp.py、sftp_driver.py：文件管理、Picker 双向往返、空/大文件、错误与同名保护、取消、按钮禁用、断线/后台、缓存及远端残留、重试断言。
- tests/ssh-gui/run_local.py、test_runner.py：隔离环境统一入口，逐项结果与清理，以及 HDC 清理失败仍写入汇总的离线回归。
- tests/ssh-gui/ssh_server.py、config.py、ui_driver.py：独立产物路径、固定样本、动态限速/断线/SFTP 禁用夹具、避免控制中心的回顶手势。
- tests/native/sftp_fixture.py、integration.py、ssh_client_test.cpp：复用夹具，目录 5000/5001 项边界、子系统缺失及既有全套回归。
- entry/src/ohosTest/：增加 SFTP 离线契约断言，以及不加载预览 mock 的 Runner 和完整测试模块资源。
- docs/validation/sftp-test-suite.md、docs/README.md：运行说明、覆盖矩阵、限制与索引。保留前一批记录当时的事实。

## 环境与构建证据

- DevEco SDK 26，x86_64 / OpenHarmony-7.0.0.105 模拟器，HDC 目标 127.0.0.1:5555。
- 使用项目原有 Windows DevEco 环境执行 entry@default assembleHap，成功；更新安装当前主 HAP 成功。
- 主 HAP SHA256：4211c191e15ab019ef848d8d5bd6b0341d19a107baf19dcf723c00273c8a9118。包内 libentry.so 的 ARM64 / x86_64 ELF machine 分别为 183 / 62。
- entry@ohosTest assembleHap 最终成功并安装。真实 Native Runner：Tests run: 4, Failure: 0, Error: 0, Pass: 4。
- 初次默认 Runner 加载预览 mock，4 项中 1 项失败；该轮不计为 Native 验证。自定义入口先遇到入口解析和自动模板资源问题，修正后用 SDK 标准 Runner 名称及完整测试资源通过。

## 验证命令与结果

- g++ -std=c++17 -pthread 编译 tests/native/ssh_client_test.cpp、ssh_client.cpp、sftp_transfer.cpp，链接原有主机 libssh2-verified.a 与 libcrypto，成功；保留已有 FILE deleter 模板属性警告。
- `.venv/bin/python tests/native/integration.py /tmp/harmonyscp-native-test`：6 项 SSH、SFTP 传输/管理/目录边界/取消及无子系统共 8 个进程场景通过。
- `.venv/bin/python tests/ssh-gui/test_runner.py`：1 项离线清理失败回归通过。
- 设备 `aa test -b com.example.har_scp -m entry_test -s unittest OpenHarmonyTestRunner -s timeout 15000`：4 项真实设备契约通过。
- 最终统一入口：`.venv/bin/python tests/ssh-gui/run_local.py --native-client /tmp/harmonyscp-native-test`。本轮产物目录 `build/sftp-suite-c1bc8eb543414a23812bb9e549dbe897/`。主轮次退出码为 1，保留原始失败结果；见下方最终汇总。
- 探索阶段已经实际通过 GUI 管理、保存及设备哈希、上传同名哨兵保护、双向取消、后台/断线后下载恢复；最终结论以隔离轮次及补充运行结果为准。

## 操作问题与影响

- 调整设备测试时误用了 SDK `clean`。其实际清理范围包括根 build/ 下的忽略产物，在遇到历史 WSL 虚拟环境符号链接时失败；已确认 build/native-deps/ 及探索阶段产物目录被清理。未改动或回滚用户的两份依赖锁文件，也未删除跟踪源码。
- 此清理超出预期缓存范围，已向用户说明；后续只使用不含 clean 的构建命令。最终轮次重新生成独立证据目录。此前编译的 /tmp Native 程序和已安装 HAP 均保留并继续使用。

## 未验证项与风险

- 不含 ARM64 真机与跨机器 OpenSSH 验收。
- 四项设备契约针对离线接口，不扩展解释为已连接状态下全部 NAPI 参数校验。
- 断线后可能存在远端临时文件；测试将保留实际结果，夹具自行删除不算作应用通过。
- 设备 Download 中本轮导出文件带唯一标识；不删除其他文件。此前强停留下的缓存按基线区分。

## 后续事项

如需提高断线后远端清理保证，另行设计残留识别与恢复机制。本次任务是执行测试，未修改业务网络逻辑。


## 最终结果与清理

补充隔离轮次：`build/sftp-suite-3fff986bcc604812b8aecbd28cb3645e/`，命令为统一入口加 `--gui-cases empty-large no-sftp --skip-ssh-regression`，退出码 0。此前七项 SSH 回归已通过，本轮不重复。

| 类别 | 最终实际结果 |
| --- | --- |
| Native 集成进程场景 | 8/8 通过；SFTP 场景内含多项传输、管理、目录边界、取消及资源生命周期断言 |
| 真实设备 Native/NAPI 离线契约 | 4/4 通过，明确不加载预览 mock |
| SSH GUI | 7/7 通过 |
| SFTP GUI 场景组 | 11/12 通过；强制断线上传的临时文件清理断言失败 |
| 离线驱动回归 | 2/2 通过：清理异常仍保留汇总、Picker 忽略底层可点击列 |

SFTP 已通过：management、failures、save-picker、upload、cancel-upload、cancel-download、background、interrupted、empty-large、upload-background、no-sftp。未跳过已纳入本地范围的场景。

主轮次 empty-large 首次失败来自测试驱动把底层可点击列计入 Picker 图标。限定为 SheetPage 子节点后，补充轮次空文件及 64 MiB 文件的下载、系统保存、系统选择上传、设备及服务端哈希全部通过。历史失败记录保留，没有覆盖为通过。

### 唯一实际失败：强制断线上传残留

- `upload-interrupted`：在服务端已有上传字节后强制关闭该测试连接。
- 应用没有发布最终目标；重新连接后，同名目标重试上传成功且内容一致。
- 服务端仍保留 1 个 `.harmonyscp-*.part`；清理断言失败。该场景的 `interrupted-upload.bin.json` 记录 `partial_files_after_disconnect=1`、`retry=PASS`。
- 夹具仅在记录证据并完成重试后删除本轮临时文件。这是测试清理，不代表应用完成清理；未修改断线业务行为或弱化断言。

### 数据完整性及最终环境检查

实际复核设备导出 SHA-256：

- 1 MiB 中文空格二进制：`fbbab289f7f94b25736c58be46a994c441fd02552cc6022352e3d86d2fab7c83`。
- 空文件：`e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`。
- 64 MiB 样本：`3b6a07d0d404fab4e23b6d34bc6696a6a312dd92821332385e5af7c01c421351`。

上述设备值与源文件一致，上传后在服务器端也逐字节或以 SHA-256 断言一致。带本轮唯一前缀的设备导出文件及探索截图已清理，没有删除其他文件。

最终 `fport ls` 为 Empty，两个最终轮次凭据文件均不存在，夹具内临时文件为 0（包含测试自身清理）；汇总保存在忽略的 `build/sftp-final-summary.json`，按最新复跑聚合为 13 个通过组件、1 个失败组件。原始两轮结果分别保留。

Python/JSON 语法、文档链接、`git diff --check -- tests docs entry/src/ohosTest` 和 README 零字节检查通过。全仓 `git diff --check` 的原有两份锁文件 CRLF 尾随空白仍保留，未为通过检查修改用户内容。独立只读代码审查完成，相关重要问题已处理并回归。
