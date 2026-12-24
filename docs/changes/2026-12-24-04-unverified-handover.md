# 整理 desktop-ui 未验证事项移交说明

- 日期：2026-12-24（Asia/Shanghai）
- 执行者：DSH agent（lead）
- 关联：`feature/desktop-ui` 的 `9c1bd25`；仅新增/更新文档

## 需求与目的

整理一份可直接交给队友的说明，列清在无真机、无真实 Linux/systemd 主机条件下尚未验证的项目、需要的外部环境、补验步骤和验收时的记录要求。

## 具体操作

- 新增 `docs/validation/unverified-handover.md`，内容包括：
  - 交接基线 `feature/desktop-ui@9c1bd25` 和 `main` 仍为旧提交的提醒；
  - P0 缺口：真实 Linux/systemd 主机上的设备 UI 端到端、ARM64 真机和签名 HAP；
  - P1 未验证项：V3 start 后断线/仅复查、SFTP 大文件与取消/冲突/删除、V2 模型不可用/超时、Ed25519/带口令私钥、外部 Agent 取消/不可达、登录异常、V1 权限/超时/溢出、可信服务器别名更新/IPv6/上限；
  - 可选“安全软件告警联动”仍未实现，不属于待验证项；
  - 已通过、无需重复的核心范围和证据链接；
  - 测试夹具位于忽略目录 `build/`、不在版本控制中的说明。
- 更新 `docs/README.md` 的验证文档与改动记录索引。

## 验证

- 文档内容依据 `docs/validation/desktop-ui-regression.md`、`docs/validation/ssh-ops-delivery.md`、`docs/validation/external-agent.md` 及本轮实际测试结果整理。
- 本轮仅文档改动，未改动应用源码或测试夹具；未重复运行与文档无关的测试。
- `git diff --check` 与文档相对链接检查通过。

## 限制与风险

- 文档指向的测试夹具（`build/agent-test/ops_ssh_server.py` 等）在忽略目录，不在仓库中；队友若需复跑模拟器场景需索取或重建。
- 交接基线的本地 `summary_check.txt` 仍是未跟踪文件，未纳入提交。
- 本批文档改动已随 2026-12-24 的验证文档一并提交并推送。

## 后续事项

- 文档已提交并推送，可直接交给队友。
