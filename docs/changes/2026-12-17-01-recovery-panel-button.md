# 修复恢复面板按钮始终禁用

- 日期：2026-12-17（Asia/Shanghai）
- 执行者：DSH agent（lead）
- 关联：本地提交（未推送）；验证于 x86_64 / API 26 模拟器 `Mate 90 Pro`

## 需求与目的

手动测试 V3 故障处置时，「指定该服务并生成恢复建议」按钮在进入面板后一直为灰色不可点击，即使 `service`、`healthUrl` 已填写、本机处置记录也能读取。目标是让按钮在控制器初始化完成后可用。

## 具体操作

- `entry/src/main/ets/components/RecoveryPanel.ets`：
  - 新增 `@State private ready: boolean = false;`
  - `load()` 成功构造 `RecoveryController` 并赋值 `view` 后设 `ready = true`；`catch` 分支与 `aboutToDisappear()` 设 `ready = false`。
  - 按钮启用条件由 `this.controller !== undefined && !this.busy()` 改为 `this.ready && !this.busy()`。
- 根因：`controller` 是普通私有字段，`aboutToAppear()` 里异步 `load()` 在 `await preferences.getPreferences()` 之后才赋值；首次渲染时 `controller` 为 `undefined`，普通字段赋值不触发重渲染，按钮停留在初始禁用状态。

## 验证

- 本机 `hvigorw --mode module -p module=entry@default -p product=default assembleHap --no-daemon` 构建成功（1 min 1 s）。
- 新 HAP 安装到模拟器 `127.0.0.1:5555` 成功，应用启动正常。
- 用户手动测试：修复后按钮可点击，生成恢复建议、确认启动、复查流程走通；页面显示“服务已启动，配置的 HTTP 健康检查通过，业务已恢复。”，执行前 `inactive` → 复查 `active`。
- 用户手动测试（模拟器 + Paramiko 夹具，2026-12-17 晚）：V3 的仅复查不重放、已运行不重复启动、取消不提交启动、健康检查失败提示、确认 60 秒过期均通过；服务端事件核对未出现预期外的 `exec_start`。
- 服务端事件核对（`build/ops-emulator/status.json`）：连接 1 上 `exec_start` 一次，`starts=1`，`service.active=true`，之后有一次服务状态复查和一次 `curl` 健康检查（均未再次 start）。
- 测试夹具 `build/ops-emulator/ops_server.py` 的 `sync_service_from_mode()` 改为一次性读取并删除 `service-state`，避免每次 exec 重置服务状态导致恢复复查显示 `inactive`（夹具问题，不属于应用代码，位于忽略目录）。

## 限制与风险

- 带健康检查的正常恢复、仅复查、已运行、取消、健康检查失败、确认过期已验证；执行中断线（drop-after-start）、服务不存在/不支持 systemd/不允许启动等错误分支仍需继续验证。
- 真实 Linux systemd 主机与真实模型调用仍未验证；本轮测试服务为 Paramiko 夹具。
- 修复仅在本地提交，未推送到 `origin/main`。

## 后续事项

- 继续手动验收 V3 其余场景、V2 模型不可用降级与 V1 异常分支。
- 后续需要时再决定是否推送 `main`。
