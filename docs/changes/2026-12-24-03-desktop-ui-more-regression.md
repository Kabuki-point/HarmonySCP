# 补齐 desktop-ui 可做的异常与传输验证

- 日期：2026-12-24（Asia/Shanghai）
- 执行者：DSH agent（lead）
- 关联：`feature/desktop-ui` 基线 `750af32`，含在 02 中的 `RecoveryPanel` 修复；本次无新增应用源码改动

## 需求与目的

在没有真机和真实 Linux/systemd 主机的前提下，把模拟器 + 合成 SSH 夹具上还能验证的路径尽量补完：V2 手动检查、V3 取消与确认过期、SFTP 下载/保存/上传闭环、未授权公钥被拒、错误密码提示，并更新验证文档。

## 具体操作

- 在 `build/agent-test/ops_ssh_server.py`（忽略目录的测试夹具）：
  - 增加 V2/V3 异常模式与 `missing.service`、`unsupported.service`、`nostart.service`、`logs-denied`、`healthfail` 分支；
  - 补 PTY/shell 与 SFTP，支持终端、文件列表、下载和上传；
  - 补 `BoundedSftp.rename`：Native 上传先写 `.harmonyscp-*.part` 再 rename 发布，缺该方法时上传提示“无法发布远端文件…”。
- 验证动作：
  - 运维助手对 `demo.service` 执行「高占用进程」「近期日志」「检查服务」，分别得到 `E1 processes`、`E2 recent_logs`、`E3 service_status`，均为已观测。
  - 故障处置页在 inactive 服务上生成建议并确认前点击「取消」；重新生成并等待约 65 秒后点击确认，验证 60 秒过期。
  - SFTP：选中 `welcome.txt` → 下载 → 系统保存选择器保存到 `Download` → 从文件选择器重新选择该文件 → 进入 `sub` 目录 → 上传到当前目录；比较源文件与上传文件 SHA-256。
  - 公钥：把 `client_denied.pem` 放模拟器 Docs，选私钥后连接公钥夹具并确认指纹；核对服务端 `key_offered denied`、`auth_failed` 和应用错误文案。
  - 密码：使用错误密码连接并确认指纹，读取错误提示。
- 更新 `docs/validation/desktop-ui-regression.md` 的“继续补验”与“未验证 / 限制”；更新 `docs/README.md` 改动记录索引。

## 验证

- V2 手动检查：`E1 · processes · 已观测`、`E2 · recent_logs · 已观测`、`E3 · service_status · 已观测`（同一连接，均未调用模型）。
- V3 取消：“已取消处置，没有提交启动操作。”
- V3 过期：等待约 65 秒后确认，显示“确认已失效，请重新检查当前连接。”。
- SFTP：下载后保存到 Download，可在文件选择器看到 `welcome.txt` 26 B；上传到 `sub` 后远端也有 `welcome.txt` 26 B；源文件与上传文件 SHA-256 均为 `9f816e8abf81b66043d58af5fbedeed3de528e49fa3a0ce6c16206e473b3d3d4`。
- 未授权公钥：服务端 `key_offered 3 denied → auth_failed 3 unknown key`；应用显示“服务器拒绝该私钥：请确认公钥已加入服务器 authorized_keys，且用户名正确”。
- 错误密码：显示“密码认证失败（错误码 -18）：请检查凭据及服务器是否启用密码登录”。
- 文档链接检查、`git diff --check` 通过；本轮只在测试夹具（忽略目录）与文档上有改动。

## 限制与风险

- V3 的 start 后断线在本次新 UI 上未重新执行（此前外部 Agent 跨进程测试覆盖 dropped-after-start），所以没有把该项计入已通过。
- 本轮 SFTP 只覆盖 `welcome.txt` 小文件的下载/保存/上传闭环；未测大文件、取消传输、断线、覆盖冲突、重命名/删除等。
- 未验证 Ed25519、带口令私钥、ARM64 真机与签名 HAP；没有真实 Linux/systemd 主机。
- 测试夹具本身有缺陷（最初缺少 SFTP rename），属于测试工具问题，不代表应用 SFTP 上传功能失败。

## 后续事项

- 视需要提交验证文档、`RecoveryPanel` 修复与验证结果。
- 若后续获得真实 Linux 主机，可在设备 UI 上补“真实 systemd + Native libssh2”；真机仍缺。
