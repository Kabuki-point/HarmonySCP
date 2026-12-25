# 本地 SFTP 自动化测试

## 范围与前提

本套件验证 Native SSH/SFTP 核心、真实模拟器 GUI、系统文件选择器及异常恢复。使用本机隔离 Paramiko 服务和合成账号，不修改系统 sshd、账户或防火墙。跨机器 OpenSSH 应用测试不在本次范围。

先按 [环境说明](ssh-gui-testing.md) 准备 uv / Python 依赖与 HDC。必须在测试设备安装当前源码构建的 HAP；套件会重启应用，测试期间不要手工操作模拟器。多设备指定 `HDC_TARGET`。

## 运行

Native 测试程序使用 C++17 编译，链接本机 libssh2 与 libcrypto；参考 [编译示例](mvp-validation.md)。不要把鸿蒙静态库当作 Linux 主机库使用。

```sh
export HDC=/path/to/hdc
export HDC_TARGET=127.0.0.1:5555
.venv/bin/python tests/ssh-gui/run_local.py --native-client /absolute/path/to/ssh_client_test
```

统一入口检查设备转发端口是否已占用，为本轮创建 `build/sftp-suite-<随机标识>/`，启动环回服务，运行所有用例并停止服务、删除本轮映射、重启应用清空表单。默认端口沿用 `SSH_GUI_HOST_PORT=23222`、`SSH_GUI_DEVICE_PORT=2222`；冲突时指定空闲端口，不覆盖已有映射。

本轮 `summary.json` 汇总 `PASS / FAIL / BLOCKED`，`sftp-results.json` 保留各场景耗时；任一失败或阻塞返回非零。即使 HDC 清理失败，也写入汇总并标为失败。服务日志、合成凭据及产物均在忽略目录；停止服务时删除凭据。不要打印凭据文件。失败后保留样本以便检查，不递归删除设备或服务器上的未知内容。

系统 Picker 导出的本轮文件名包含随机标识。这些文件位于测试设备 Download，需测试结束后仅清理本轮文件；不触碰其他文件。系统选择器的图标操作按 SheetPage 相对控件定位，其他系统版本的布局仍需重新验证。

单独诊断时，在独立 `SSH_GUI_DATA` 目录启动 `tests/ssh-gui/ssh_server.py` 并配置转发，再运行：

```sh
.venv/bin/python tests/ssh-gui/run_sftp.py --case management
.venv/bin/python tests/ssh-gui/run_sftp.py --case cancel-upload
.venv/bin/python tests/ssh-gui/run_scenarios.py
```

`--continue-session` 仅供诊断中保留当前已认证页面；默认每个场景重新启动应用并登录。不要复用历史结果作为当前轮次通过证据。

## 覆盖矩阵

| 测试层 | 场景与文件证据 |
| --- | --- |
| Native | 登录/拒绝指纹/错误密码/服务关闭/握手取消/端口拒绝；认证前无密码发送 |
| Native SFTP | 普通、空文件、中文空格文件名、同名保护、权限和不存在错误、双向取消与重试、fd 生命周期、旧连接和并发请求拒绝 |
| Native 文件管理 | 元数据、导航、新建/重命名/删除、非空目录和符号链接拒绝、5000 项边界与 5001 项拒绝、无 SFTP 子系统 |
| GUI management/failures | 初始目录、刷新、路径/根目录/上级、进入空目录、取消编辑、新建、目录和文件重命名、同名冲突、取消删除、文件/空目录删除、拒绝非空目录、错误和无权限路径 |
| GUI save-picker/upload | 真实下载、取消保存、重新保存及设备 SHA-256；取消选择、重新选择和上传，服务端内容比较，内容不同的同名哨兵保护 |
| GUI empty-large | 空文件和 64 MiB 文件双向传输、Picker 导出及 SHA-256 |
| GUI cancel-upload/cancel-download | 有实际字节进度后取消，最终目标/临时文件/设备缓存检查，同会话重试，传输中导航/新建按钮禁用 |
| GUI background/interrupted | 下载中切后台、服务断线，缓存清理，重新连接及再次下载 |
| GUI upload-background/upload-interrupted | 上传中切后台、服务断线，不发布最终目标，记录断线及重连后的临时文件残留，重连回传并核对内容；夹具清理不算作应用清理 |
| GUI no-sftp | 子系统不可用错误提示，断开后恢复正常服务并重新登录 |
| SSH GUI 回归 | 既有七个实际模拟器场景 |

## 设备 Native 契约测试

构建并安装 `entry@ohosTest` 测试包，然后执行：

```sh
"$HDC" -t "$HDC_TARGET" shell aa test -b com.example.har_scp -m entry_test -s unittest OpenHarmonyTestRunner -s timeout 15000
```

专用 Runner 直接执行 Hypium，不注册预览 mock。必须看到 `nativeAvailable=true` 对应断言通过及 `Tests run: 4, Failure: 0`；HDC 进程退出码不能替代 Hypium 结果。四项验证非法端点、未连接状态下的 SFTP 请求拒绝、空闲取消/状态及认证前置条件；不把离线拒绝扩展解释为已连接状态下全部 NAPI 入参校验通过。

Runner 离线回归：`.venv/bin/python tests/ssh-gui/test_runner.py`。

## 限制

模拟器结果不替代 ARM64 真机或 OpenSSH 兼容性验收。服务器不可达后，应用可能无法删除远端临时文件；强制断线测试分别记录断线时和重新认证后的残留数，重试前应已清除本轮临时文件，切后台仍要求立即清理。此前强停留下的设备缓存按操作前基线区分，不将历史目录算作本轮新增残留。

旧的 `tests/native/openssh_probe.py` 仅是服务器夹具探测，不是完整跨机器应用测试，本轮不连接或扩展它。

定向复跑示例（仍创建全新本地夹具，并运行 Native；只在已完成 SSH 回归时显式跳过它）：

```sh
.venv/bin/python tests/ssh-gui/run_local.py --native-client /absolute/path/to/ssh_client_test --gui-cases empty-large no-sftp --skip-ssh-regression
```


## 2026-11-11 实际结果

本地范围已全部执行：Native 8/8、真实设备契约 4/4、SSH GUI 7/7、SFTP GUI 11/12、离线驱动回归 2/2 通过。唯一实际失败是强制断线上传后留有一个远端临时文件，最终目标未发布，重连后重试成功。Picker 驱动问题修正后，空文件和 64 MiB 文件双向往返及哈希复跑通过。测试服务、转发、凭据及本轮设备导出文件已清理。

构建、复现、原始失败和操作影响见 [完整本地测试记录](../changes/2026-11-11-02-sftp-local-validation.md)。
