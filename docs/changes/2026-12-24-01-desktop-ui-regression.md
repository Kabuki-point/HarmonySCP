# 补充 desktop-ui 模拟器回归与真实 DeepSeek 验证记录

- 日期：2026-12-24（Asia/Shanghai）
- 执行者：DSH agent（lead）
- 关联：`feature/desktop-ui` 的 `750af32`；本记录仅文档改动（后续补验与修复见 02、03）

## 需求与目的

把刚完成的 `desktop-ui` 新界面回归、真实 DeepSeek + 合成 SSH 主机的模拟器 UI 闭环，以及公钥登录验证结果补充为可复查的验证文档；同时让之前的验证页和收尾差距页指向最新结果。

## 具体操作

- 新增 `docs/validation/desktop-ui-regression.md`，记录：
  - 环境、构建（`750af32`，HAP 13,655,375 字节）和 `hdc rport` 链路；
  - 自动化检查结果：`tests/ops` 6 组独立通过，`run_cross_process.py` 四场景通过，Python 单测 16 项通过，`external-agent-linux.test.cjs` 需要真实 Linux 环境未重跑；
  - 真实 DeepSeek + 合成 SSH 的模拟器 UI 闭环：应用记录 `done/recovered`，证据工具链 `current_metrics → service_status → recent_logs → recover_service → service_status → health_check`，恢复记录 `inactive → active`、健康检查 200；
  - `desktop-ui` 界面回归：密码登录/指纹、监控、助手手动检查、故障处置已运行提示、终端（PTY、shell、输入回显）、SFTP 浏览/进入/返回、可信服务器登记与重连命中；
  - 公钥登录：系统文件选择器选择 `client_allowed.pem`、`PEM RSA`，服务端 `key_offered allowed → auth_success`，认证后私钥选择清空，公钥会话 SFTP 可见；
  - 未验证项（真实 Linux/systemd、未授权私钥、Ed25519/带口令私钥、SFTP 上传下载、可信不一致/更新/移除、ARM64/签名包）和真实模型非确定性的说明。
- 更新 `docs/validation/external-agent.md` 与 `docs/validation/course-final-readiness.md` 顶部链接，说明 2026-12-24 的 UI 验证进展仍不等于真实 systemd 验收。
- 更新 `docs/README.md` 的验证与改动记录索引。

## 验证

- 本轮验证命令和结果均来自实际执行：`tests/ops` 独立测试 6 组 PASS；Python `tests/agent` 单测 16 项 PASS；`run_cross_process.py` 四场景 PASS；`hvigorw assembleHap --no-daemon` BUILD SUCCESSFUL（58 s 465 ms）。完整说明以 `desktop-ui-regression.md` 为准。
- 真实模型链路：UI Agent 记录 `done/recovered`，工具证据 6 项均为 `ok=true`，恢复记录 `inactive → active`，健康检查 `200`。
- 公钥服务端事件：`accepted → handshake_done → key_offered allowed → auth_success`。
- 本轮仅文档改动，未重跑与文档无关的 Native 集成测试。

## 限制与风险

- 本轮模拟器验证的 SSH 主机是合成 Paramiko 夹具，不是真实 Linux/systemd；此前真实 Linux 测试使用的是 OpenSSH 测试适配，不是设备 UI。
- 真实模型存在非确定性：宿主机真实模型样例前两次未在 6 次工具预算内选择 `recover_service`，第三次通过；结果只覆盖一个受控闭环。
- `desktop-ui` 上未覆验可信服务器不一致警告/更新/移除，也未重测未授权私钥、SFTP 上传下载和长时间监控。
- 文档中的测试状态未改变代码；本记录已随 2026-12-24 的修复与验证文档一并提交并推送。

## 后续事项

- 未授权私钥、SFTP 上传下载、可信列表异常路径等后续已由 02、03 记录补充；真实 Linux/systemd 设备 UI 端到端验收仍需主机。
