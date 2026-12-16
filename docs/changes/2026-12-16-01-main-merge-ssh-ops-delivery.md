# 将 SSH 运维助手合入主线

- 日期：2026-12-16（Asia/Shanghai）
- 执行者：DSH agent（lead）
- 关联：合并提交 `85ec478`；来源 `feature/ssh-ops-delivery`（`b4e7b50`）

## 需求与目的

将已完成并验证的 SSH 运维功能（V1 主机监控、V2 只读运维助手、V3 服务恢复）合入 `main`，使主线成为唯一交付基线。V1 / V2 / V3 原分支保留在远程作为历史记录，不再单独发布。

## 具体操作

- 核对本地与远程状态：`main` 与 `origin/main` 同为 `2c57bdc`，工作区干净，提交身份为 `zmqblm <862553015@qq.com>`。
- 使用 `--no-ff` 将 `origin/feature/ssh-ops-delivery` 合入 `main`，生成合并提交 `85ec478`。合并无冲突，带入 41 个文件的改动（原生 exec 白名单、监控解析与缓存、助手引擎与脱敏、恢复控制器、三个面板组件、ops 测试、接口文档与三条改动记录）。
- 更新 `docs/project.md`：更新时间改为 2026-12-16，将“当前分支交付 V3”改为“主线已合入 V3（含 V1 / V2），原分支保留为历史记录”。

## 验证

- 合并后在 `main` 上运行 `tests/ops/{monitor,transport,assistant,recovery}.test.cjs`（DevEco 自带 Node 与 TypeScript），四组全部 PASS。
- `git diff --check` 通过。
- 使用本机 DevEco Studio 26.0.0.865 执行 `ohpm install` 与 `hvigorw --mode module -p module=entry@default -p product=default assembleHap --no-daemon`，构建成功。
- 核对产物 `entry-default-unsigned.hap`：包含 arm64-v8a 与 x86_64 两套 `libentry.so`、`libtermatlas.so`、`libc++_shared.so`，ELF e_machine 分别为 ARM64（183）与 x86_64（62）。
- 构建告警：终端剪贴板权限提示（既有）与未配置签名（既有）。

## 限制与风险

- 本机未执行原生集成测试（无宿主机 libssh2/OpenSSL 与 clang++ 环境），沿用分支内 `tests/native/` 的既有结论。
- 未在设备或模拟器上运行合并后的 HAP；V1/V2/V3 的实机与真实 Linux systemd、真实模型调用验收仍待完成。
- V1 / V2 分支的 Native 层与 NAPI 仍保留恢复接口（`configureRecovery` / `prepareRecovery` / `startRecovery`），版本裁剪只覆盖 ArkTS 入口与面板；按决定 A，这两条分支不再单独发布，不构成发布阻塞。

## 后续事项

- 推送 `main` 到远程（待授权）。
- 设备与真实 Linux / 模型验收：按 `docs/validation/ssh-ops-delivery.md` 清单执行。
- 需求侧待定范围：可信服务器注册列表、外部 Agent 接入、安全软件告警接入。
