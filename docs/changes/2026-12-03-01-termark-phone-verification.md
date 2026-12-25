# 验证 SSH 终端分支并修复测试服务

- 日期：2026-12-03（Asia/Shanghai）
- 执行者：DSH agent（workbuddy/deepseek-v4.1-flash）
- 关联：分支 `feature/termark-phone`，基于 `46b5ce3`；本次提交见分支历史

## 需求与目的

用户在本机签出 `feature/termark-phone` 用于模拟器测试，要求先验证终端功能、之后尝试合并。原分支的改动记录写明「按用户要求未构建、运行测试或调试」，因此本次需要独立完成三层验证：能否构建、本机集成测试能否通过、设备端终端功能是否可用。

## 具体操作

### 依赖解析

`entry/oh-package.json5` 已声明 `libtermatlas.so`，但本机 `entry/oh_modules` 是 11-02 的旧解析结果，只链接了 `libentry.so`。执行 `ohpm install` 后补齐两个本地依赖。

首次构建前曾用 `cp -r` 复制 `entry/oh_modules`（主仓库中它是指向 `types/libentry` 的符号链接），`cp -r` 解引用成实体目录，导致类型声明被主分支版本覆盖、报 `terminalCommand` 不存在。这是复制方式错误，非分支缺陷，用 `ohpm install` 重建后消失。

### 新增 `tests/ssh-gui/term_server.py`

在 `tests/ssh-gui/ssh_server.py` 基础上扩展，用于终端验证：

- `check_channel_request` 放行 `session`（缺失时 Paramiko 默认拒绝所有 channel，SFTP 与 shell 均无法建立）。
- `check_channel_pty_request` / `check_channel_window_change_request` / `check_channel_shell_request`，记录 `pty_request`、`resize`、`shell_request`。
- 最小行编辑 shell：CR/LF 视为回车，回显换行、打印 `ran: <输入>`、重发提示符，支持退格与 Ctrl+C。
- `BoundedSftp` + `SizedHandle`：注册 `sftp` 子系统，把访问限制在 `build/ssh-gui/sftp-root`；`SizedHandle.stat()` 用 `os.fstat()` 返回真实属性，否则客户端 `fstat` 取不到文件大小。
- 事件写入 `build/ssh-gui/status.json`，账号密码写入 `build/ssh-gui/credentials.json`。

### 修改 `docs/validation/terminal-phone-validation.md`

补充本机测试实测结果、模拟器验证结果表、测试脚手架缺陷记录与限制说明，并按实际执行情况更新 Phone 验收清单的勾选状态。

## 验证

### 构建

```sh
ohpm install
hvigorw --mode module -p module=entry@default -p product=default assembleHap --no-daemon
```

`BUILD SUCCESSFUL`。HAP 12.3 MB，含 `libs/arm64-v8a/libentry.so`、`libs/arm64-v8a/libtermatlas.so`、`libs/x86_64/libentry.so`、`libs/x86_64/libtermatlas.so` 与两架构 `libc++_shared.so`。

### 本机集成测试

MSYS2 `gcc 16.2.0` + `libssh2 1.11.0` 编译 `tests/native/ssh_client_test.cpp`（追加 `terminal_session.cpp`），`-std=gnu++17`。

```
PASS ok / bad / reject / remote-close / stall / refused
PASS sftp
PASS terminal
All SSH, SFTP and PTY scenarios passed
```

Windows 平台适配三处，均改在 `build/` 下的副本，未动仓库断言：`remote-close` 观察窗口 5→30 秒、跳过符号链接断言、本地临时文件路径由 `/tmp` 改为工作区目录。前两项在 `c70fc0e` 基线上同样失败，属环境差异。

### 模拟器验证（用户操作，agent 核对服务端）

x86_64 / API 26 模拟器，链路 `应用 127.0.0.1:2222 → hdc rport → 宿主机 23222 → term_server.py`。

通过项：终端入口出现、PTY 与 shell 建立、提示符与 ANSI 颜色正常、行编辑（回车换行与提示符重发）、中文输入显示正常、终端返回后 SFTP 仍可列出目录、下载完成后可正常开关终端。

未通过/未验证项：旋转屏幕（当前模拟器机型不支持旋转，无法触发）；双指缩放、外接键盘、粘贴授权、长按复制、切后台与断线重连均未执行；「传输中打开终端」因测试文件仅 26 字节、下载瞬时完成而无法验证互斥提示。

### 排查中修正的测试服务缺陷

下列问题最初都表现为应用缺陷，逐一核实后确认出在测试服务：

1. `record('resize', self.connection, f'{width}x{height}')` 与 `def record(kind, connection)` 参数数量不符，处理器抛 `TypeError`，Paramiko 捕获后关闭通道。表现：一点「打开终端」即提示「终端连接已中断」，终端无响应。
2. 未实现 `check_channel_request`，所有 channel 被拒。
3. `open()` 返回基类 `SFTPHandle`，`stat()` 返回空属性集，下载提示「无法读取远端文件大小」。
4. 未注册 `sftp` 子系统，返回文件页后提示「服务器未开启 SFTP」。

每次修正后均先用 Paramiko 客户端在宿主机独立复现同一调用序列确认服务端行为，再请用户复测。

## 限制与风险

- 仅覆盖 x86_64 模拟器，ARM64 真机、真实 OpenSSH 服务器均未验证。
- 服务端 shell 为最小行编辑模拟，不等同真实 bash/zsh；全屏程序、复杂转义序列行为不能据此判断。
- 旋转相关验证受模拟器限制完全缺失；`stty size` 与视口一致性未测。
- 互斥提示（传输中打开终端）未实际观察。
- 窗口尺寸变化仅确认服务端收到 `resize` 事件，未验证终端渲染区的重排效果。
- 本次未改动产品代码，只新增测试服务与文档。

## 后续事项

1. ARM64 真机补验终端：提示符、中文、功能键、旋转、粘贴授权、切后台重连。
2. 用一个足够大的文件制造传输窗口，验证「传输中打开终端」的互斥提示。
3. 在支持旋转的设备上验证 `stty size` 与视口一致性、全屏程序重绘。
4. 终端分支与 `feature/ssh-key-auth` 的合并（存在 5 处文件冲突，见后续记录）。
