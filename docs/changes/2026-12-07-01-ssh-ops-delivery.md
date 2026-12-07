# SSH 监控、只读助手与服务恢复分版实现

- 日期：2026-12-07（Asia/Shanghai）
- 执行者：Codex 主 agent 与 Native、监控、助手子 agent
- 关联：基线 `1bc6e78`，旧原型 stash `0c1dae3`；本地交付分支 `feature/ssh-monitor-v1`、`feature/readonly-ops-v2`、`feature/service-recovery-v3`

本记录覆盖同一任务的三个递进版本；本分支实际交付范围见 `entry/src/main/ets/ops/OpsRelease.ets`。V1 包含共用 Native 工具基础及监控入口，V2 增加只读助手，V3 增加服务处置入口；早期分支不包含后续版本的 ArkTS 模块。

## 需求与目的

拆分 V1 SSH 监控、V2 只读调查和 V3 故障处置。人工核对指纹后复用 SSH 和当前账号权限，无采集器、监控地址或令牌；仅 AI 问答需要模型服务。

## 具体操作

- `cpp/ops_exec.*`：固定白名单 exec、超时、取消、输出上限和安全清理；仍在既有 worker 串行完成。
- `ssh_client.*`、`napi_init.cpp`、类型及 mock：连接/请求绑定、服务允许范围与一次确认，同步互斥终端/SFTP/exec。预览不产生真实采样或处置成功。
- `ops/Monitor*.ets`、`OpsTransport.ets`、监控组件：`/proc` / `df` 解析、会话缓存、实际时间趋势和缺口。
- `ops/Assistant*.ets`、`OpsTools.ets`、`Redact.ets`、`Runbooks.ets` 及助手组件：手动只读检查、有限次模型调查、证据、脱敏及本地手册。模型配置只在页面内存中。
- `RecoveryController.ets`、`RecoveryPanel.ets`：指定服务预检、确认、start、状态/健康复查和本地摘要，断线待核实、不重放。
- `pages/Index.ets`：保留原认证、终端和文件功能，增加版本入口，离开监控停止定时采样，连接变化清除旧上下文。
- `tests/ops/`、Native fixture：计数、历史、工具边界、取消和处置测试；文档与索引记录分版和实机缺口。根 README 空白、旧 stash 保留。

## 验证

Agent 实测：

- DevEco Node 运行 `tests/ops/{monitor,transport,assistant,recovery}.test.cjs`，四组通过。覆盖计数复算、首样本、网络重置和消失、多挂载点、缓存容量、趋势峰值与磁盘增长证据、连接隔离、非法工具/参数、日志合成凭据、取消、模型失败、一次确认和中断后只复查。
- Clang C++17 链接本机 libssh2 1.11.1 / OpenSSL 3，执行 `.venv/bin/python tests/native/integration.py /private/tmp/harmonyscp-ops-native-test`，17 个场景全部通过。新场景为 `ops`、`ops-denied`、`ops-timeout`、`ops-overflow`，并验证采样后同一会话的 PTY 输入、SFTP 以及一次启动和复查。环回端口使用沙箱批准的临时 Paramiko 服务；未执行真实 Linux 命令。
- 三版分别移除后续版本源码和入口后，沿用项目 `assembleHap --no-daemon` 命令构建，V1/V2/V3 均成功。HAP 内 `libentry.so` 的 ELF e_machine 分别为 ARM64 183 / x86_64 62。未签名 HAP 保存在忽略的 `build/ops-delivery/`，不入库。
- `git diff --check` 通过，新增文件为源码/测试/文档；未改凭据、签名或依赖版本。改动文档的本地链接存在，根 README 为零字节，旧 stash 仍保留。

首轮构建修正随机数头文件兼容问题；`ohpm install` 补齐本机缺失的终端类型依赖解析，未改全局环境或依赖版本。

构建仍提示既有终端剪贴板权限和未设置签名；未擅自增加权限或签名材料。

用户于同日授权本地提交。按已验证的三版源码快照分成三个递进提交，各功能分支停在对应版本；集成分支与 V3 保持相同最终提交。提交前复核快照、暂存差异、敏感文件排除和忽略规则。提交号以各分支 `git log -1 --oneline` 为准。

## 限制与风险

- 无设备与真实 Linux systemd 全流程结果；HDC 当前无法连接。构建不等于设备运行。
- 无真实模型调用；使用合成模型验证，DeepSeek 实测仍待完成。
- exec、systemd 和日志受主机能力及账号权限限制，不自动提权或修改权限。
- 脱敏不能识别任意未标记秘密；模型数据边界见验收说明。既有第三方库来源限制沿用 NOTICE。

## 后续事项

按 [分版验收](../validation/ssh-ops-delivery.md) 完成 V1 持续采样组合操作、V2 真实中文调查及 V3 systemd 恢复；此前不标记为已发布。
