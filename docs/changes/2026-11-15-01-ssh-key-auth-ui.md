# SSH 公钥认证（第二批：UI 与设备端实测）

- 日期：2026-11-15（Asia/Shanghai）
- 执行者：DSH agent（workbuddy/deepseek-v4.1-flash）
- 关联：分支 `feature/ssh-key-auth`，基于 `d83b28e`

## 需求与目的

第一批只完成了 Native 核心与接口（见 [11-10 记录](2026-11-10-01-ssh-key-auth-native.md)）。11-12 尝试用 ohosTest 验证时受阻：测试模块 `entry_test` 不携带 `libentry.so`，设备端用例实际绑定预览 mock（见 [11-12 记录](2026-11-12-01-emulator-key-auth-attempt.md)）。

本批补齐 UI 入口，使公钥认证能经真实页面操作验证，并完成设备端实测。

## 具体操作

### 新增 `entry/src/main/ets/components/KeyAuthPanel.ets`

- `DocumentViewPicker` 选择私钥文件，读取后按 PEM 头识别格式：OpenSSH、PEM RSA、PEM EC、PEM DSA、PKCS#8。
- PuTTY（`PuTTY-User-Key-File`）明确拒绝并提示转换；无法识别时同样拒绝。
- 加密判定：识别 `Proc-Type: 4,ENCRYPTED` / `DEK-Info:`，对 OpenSSH 格式再解析二进制体的 cipher 字段；只有加密私钥才显示口令输入框。
- 64 KB 上限，与 Native 侧校验一致，超限在调用前拦截。
- 私钥字节存于组件 `private` 字段而非 `@State`，重置与 `aboutToDisappear` 时逐字节清零。
- `resetToken` 由父组件递增以强制清空选择。

### 修改 `entry/src/main/ets/pages/Index.ets`

- 新增 `authMode: 'password' | 'key'` 状态与「密码 / 私钥」切换按钮，切换时清空另一侧凭据。
- `connect()` 按认证方式分别校验（密码非空 / 已选私钥）。
- 新增 `login()` 统一两种认证：密码走 `ssh.authenticate`，私钥走 `ssh.authenticateWithKey`，取代原先内联的密码认证调用。
- 连接结束或失败时，若处于私钥模式则调用 `dropKey()`：清零缓冲区、清空口令、递增 `keyResetToken`。用户确认可接受「失败后需重新选密钥」。
- 标题栏动态显示「密码认证 / 私钥认证」。

### 修改 `entry/src/main/cpp/ssh_client.cpp`

设备实测发现 `LIBSSH2_ERROR_AUTHENTICATION_FAILED` (-18) 的文案会误导用户：libssh2 在服务端拒绝未知公钥时返回 -18 而非 -19，原提示「请检查用户名与私钥是否匹配」把用户引向错误方向。改为「服务器拒绝该私钥：请确认公钥已加入服务器 authorized_keys，且用户名正确」，把更常见的原因放在前面。

### 修改 `tests/ssh-gui/key_server.py`

设备实测暴露三处测试服务缺陷：

1. **缺少 `check_channel_request`**：Paramiko 未实现该方法时默认拒绝所有 channel，SFTP 永远无法启动。补上后仅放行 `session` 类型。
2. **密钥每次重启重新生成**：改为持久化到 `build/ssh-gui/`，存在即复用，避免每次重启都要重新推送密钥到设备。
3. **缺 SFTP 子系统**：新增 `BoundedSftp`，把文件访问限制在 `build/ssh-gui/sftp-root` 内，越界路径返回 `EACCES`；注册 `set_subsystem_handler('sftp', ...)`。

## 验证

### 构建

DevEco 26.0.0.865 hvigor `assembleHap` 成功。HAP 含 `libs/arm64-v8a/libentry.so` 与 `libs/x86_64/libentry.so`。

编译过程中修正三个 ArkTS 错误：

- `enabled` 与 `CustomComponent` 基类属性冲突 → 改名为 `interactive`。
- `arkts-no-any-unknown` → `fileIo.stat` 返回值显式标注 `fileIo.Stat`。
- `fileIo.fstat` 不存在 → 改用 `stat(file.fd)`。

### 设备端实测（用户操作页面，agent 核对服务端）

环境：x86_64 / API 26 模拟器（`127.0.0.1:5555`），链路 `应用 127.0.0.1:2222 → hdc rport → 宿主机 23222 → Paramiko`。

| 验证项 | 结果 | 证据 |
| --- | --- | --- |
| 私钥登录 UI 可操作 | 通过 | 用户确认页面出现切换按钮与私钥面板 |
| 真实 Native 库（非 mock） | 通过 | 服务端记录完整握手事件 |
| 设备读取 Picker 选中的私钥 | 通过 | 认证成功 |
| OpenSSH/PEM 格式解析 | 通过 | 认证成功 |
| `frommemory` 传 NULL 公钥 | 通过 | 无需 `.pub` 文件 |
| 主机指纹双向核对 | 通过 | 两侧均为 `SHA256:qqiBAYZG0/Ims...` |
| 公钥登录成功 | 通过 | 页面显示「已安全连接」 |
| 公钥会话下 SFTP 目录列表 | 通过 | 用户看到文件；服务端事件含 `auth_success` |
| 未授权私钥被拒 | 通过 | 服务端记录 `key_offered(denied)` + `auth_failed` |
| 修正后的错误提示 | 通过 | 用户确认提示为「服务器拒绝该私钥…」 |
| 普通文本文件被拒 | 通过 | 提示「无法识别该私钥格式」 |
| PuTTY 格式被拒 | 通过 | 提示「不支持 PuTTY 格式」 |

服务端事件序列（成功场景）：

```
accepted → handshake_done → key_offered(allowed) → auth_success
```

失败场景：

```
accepted → handshake_done → key_offered(denied) → auth_failed('unknown key')
```

这补上了 11-12 因 ohosTest 打包机制而无法验证的缺口：公钥认证与 SFTP 在真实设备、真实 libssh2 上完整跑通。

## 限制与风险

- **ARM64 真机未验证**：仅在 x86_64 模拟器上完成，ARM64 打包二进制与真机路径仍未覆盖。
- **主机指纹仍需每次人工核对**：未实现可信服务器列表（`demand.md` 细节要求 2），本批未涉及。
- **密钥格式覆盖**：实测用的是 RSA（PEM 与 OpenSSH 两种封装）；Ed25519 在宿主机 libssh2 测试中通过，但**未在设备端用 Ed25519 密钥实际登录过**。
- **未验证加密私钥的设备端流程**：UI 已实现口令框，但设备端未实际用带口令私钥登录。
- 认证失败后需重新选择私钥是既定的交互取舍，非缺陷。
- 模拟器熄屏会触发 `onBackground` 断开连接，长会话验证需先执行 `power-shell timeout`。

## 后续事项

1. 设备端补验 Ed25519 私钥与带口令私钥。
2. ARM64 真机验证。
3. 可信服务器注册列表（`demand.md` 细节要求 2），可顺带缓解每次人工核对指纹的负担。
4. 终端模拟与 AI 接入仍未开始。
