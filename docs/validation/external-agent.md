# 外部 Agent 部署与闭环验证

> 2026-12-23 更新：feature/desktop-ui 已接入授权、取消、证据与任务历史。以下关于尚未接入页面的描述仅指 2026-12-22 的业务提交。当前入口见[项目说明](../project.md)。

> 2026-12-24 更新：在 desktop-ui（`750af32`）模拟器上用真实 DeepSeek 和合成 SSH 主机完成了 UI 授权/调查/恢复闭环，回归与证据见 [desktop-ui 模拟器回归与真实 DeepSeek 链路](desktop-ui-regression.md)。真实 Linux/systemd 仍仅为此前 OpenSSH 测试适配的业务层验证。

2026-12-22（Asia/Shanghai）。代码基线 `1a51d96` 上新增外部 Agent 业务层；UI 按用户要求交队友接入，当前页面没有新增自动处置入口。接口见 [UI/业务契约](../api/external-agent.md)。

## 服务运行与配置

Python 3.12+ 标准库实现，无额外 pip 包，复用项目 `.venv`。本轮实测 Python 3.14.5、DevEco 自带 Node 与现有 TypeScript。模型协议使用 Chat Completions，默认 DeepSeek 非思考模式，仍支持已有配置方式。

| 变量 | 用途 |
| --- | --- |
| `HARMONY_AGENT_TOKEN` 或 `HARMONY_AGENT_TOKEN_FILE` | 手机访问 Agent 的访问令牌；24–4096 字符，文件优先，不能与模型密钥混用 |
| `HARMONY_AGENT_MODEL_KEY` 或 `HARMONY_AGENT_MODEL_KEY_FILE` | 模型 API key，只在服务端进程读取，文件优先 |
| `HARMONY_AGENT_MODEL_ENDPOINT` | 默认 `https://api.deepseek.com/chat/completions`；仅 HTTPS，无 URL 凭据/query/fragment |
| `HARMONY_AGENT_MODEL` | 默认 `deepseek-flash`；本轮用户指定 DeepSeek Flash，已实际调用 |
| `HARMONY_AGENT_CA_FILE` | 可选受信任 CA PEM 文件，用于本机 Python 默认 CA 缺失或管理方明确配置的企业 CA；不关闭 TLS 验证 |

从仓库根目录运行，变量仅设置在当前进程环境，不复制个人配置入库：

```sh
# 先由部署者在环境中提供 HARMONY_AGENT_TOKEN_FILE、HARMONY_AGENT_MODEL_KEY_FILE。
.venv/bin/python -m ops_agent.server --host 127.0.0.1 --port 18768
```

默认只监听环回。生产或真机网络访问使用 TLS 反向代理，手机配置 `https://<部署域名>/v1`，将 `/v1/` 转发到 `127.0.0.1:18768`。反向代理应限制请求体 32 KiB、设置请求超时，不记录 Authorization/请求与响应正文，不开放上游明文端口。HTTPS 证书信任及访问令牌由部署者管理；不要为连接成功关闭校验。服务不是生产多租户平台，同一部署的访问令牌持有者共享任务权限。

模拟器调试可用 `hdc rport tcp:18768 tcp:18768`，手机临时配置 `http://127.0.0.1:18768/v1`；该 HTTP 例外仅支持字面环回地址。真机的 127.0.0.1 是设备自身；正式接入应使用可达 HTTPS 域名。测试后清理相应转发，按本机 hdc 版本确认删除命令。

服务端内存最多 32 个任务；授权最多 120 秒，过期任务在后续新建时清理（保留约 180 秒用于诊断），不持久保存任务或自动恢复。每任务 grant id 去重，手机另行绑定当前 SSH 连接/指纹并拒绝重复动作。服务重启后手机旧任务也会失败停止，不能自动重建/重发；需要新的明确授权。服务端 HTTP 单次请求体最多 32 KiB，模型响应最多 64 KiB，模型请求最多 15 秒。

## 自动化复现

以下测试不读取个人模型配置：

```sh
/Applications/DevEco-Studio.app/Contents/tools/node/bin/node tests/ops/external-agent.test.cjs
.venv/bin/python -m unittest discover -s tests/agent -p 'test_*.py' -v
.venv/bin/python tests/agent/run_cross_process.py --output build/agent-validation/http-composition.json
```

- ArkTS 业务测试覆盖：授权范围/时限、日志 flush 前后取消/过期、同连接与指纹绑定、模型故障、重复/跳号动作、服务/URL 越权、无证据的成功结论、HTTP 失败不重放、脱敏、记录失败不提交、任务中断和历史记录恢复。
- Python 16 项测试覆盖：完整处置、active 不启动、503/未配置健康检查、启动未恢复不重试、模型越权/并行/不可用、结果上下文/时间、重复结果幂等、grant 重用、取消、模型进行中取消，以及真实 HTTP 的鉴权/大小/路由/取消。
- 跨进程组合测试加载真实 `ExternalAgentEngine`、`ExternalAgentHttp`、`ExternalAgentTools`、`OpsTools`、`monitorStore`、`opsTransport`、`RecoveryController`，与 Python 外部服务通过真实环回 HTTP 交互；仅用 NetworkKit 的 Node 适配和 Native SSH 夹具替换设备环境。四场景为正常恢复、503、原已运行和 start 后断线。

真实模型测试仅在获得授权后运行，参数是密钥**文件路径**，不把密钥放在命令行参数或日志中：

```sh
.venv/bin/python tests/agent/run_cross_process.py \
  --live-key-file "$HARMONY_AGENT_MODEL_KEY_FILE" \
  --model deepseek-flash \
  --output build/agent-validation/deepseek-live.json
# 如果 Python 默认 CA 文件缺失，可额外给 --ca-file "$HARMONY_AGENT_CA_FILE"。
```

实测环境中 Homebrew Python 的默认 CA 文件缺失。为本次测试将 macOS 已有系统信任的公开 CA 导出到忽略目录，再传 `--ca-file` 完成 TLS 验证；没有关闭校验、修改系统信任或全局 Python 环境。密钥只从用户指定文件读入内存，不复制、不输出、不入库。

## 本轮结果

| 验证 | 实际结果 | 边界 |
| --- | --- | --- |
| 原有 monitor/transport/assistant/recovery/trusted 测试 | 5 组 PASS | 本机逻辑/桩测试 |
| 新 external-agent 业务测试 | PASS | 控制器/策略/持久化与 HTTP 适配桩 |
| Python Agent 服务测试 | 16 项 PASS | 含真实环回 HTTP，模型为合成 |
| 四场景跨进程 HTTP 联测 | 全部 PASS | 真业务模块、真外部 HTTP；Native 与模型为夹具 |
| 真实 DeepSeek + 跨进程 HTTP | PASS，3 次模型调用 | 模型实际选择 recent_logs → processes → recover_service；SSH 仍是合成夹具 |
| 真实 Linux + DeepSeek + 外部 HTTP | 3 场景 PASS，合计 2 次模型调用 | 产品固定命令生成器 + OpenSSH 测试适配；非设备/libssh2 NAPI 验收 |

真实模型样例的实际工具顺序：`current_metrics → service_status → recent_logs → processes → recover_service → service_status → health_check`。指标两次采样算得 CPU 50%；先保存授权与处置记录，Native 夹具 start 恰好一次，随后 service active、HTTP 200；手机与服务端结论为 recovered。

合成样例中 HTTP 503 返回 health_failed；已 active 不调用模型/不 start；start 后断线保留 unverified 和待核实处置记录，未自动重放。详细本地产物在忽略目录 `build/agent-validation/`，测试脚本本身已入库，可由队友复现。

## 真实 Linux 服务器实测（用户追加授权）

用户明确要求子 agent 使用指定服务器验证。子 agent 通过已有 OpenSSH 认证及 `StrictHostKeyChecking=yes` 登录，主机身份由既有 known_hosts 校验，没有自动信任未知密钥、修改 SSH 设置、账号权限或任何现有业务服务。服务器为 Linux/systemd 255，已有账号权限可创建隔离测试单元，无提权或安装软件。

新增 [真实 Linux 驱动](../../tests/agent/run_linux_validation.py) 和 [ArkTS/OpenSSH 测试适配](../../tests/ops/external-agent-linux.test.cjs)：编译时直接从产品 `ops_exec.cpp` 提取 `BuildReadCommand`/`BuildRecoveryCommand` 生成 CLI，避免手写测试命令与产品不一致。保留真实 ArkTS Engine/工具/Store/Transport/RecoveryController 和真实外部 HTTP/DeepSeek，仅将设备 NAPI SSH 调用替换为严格校验主机的 OpenSSH。

使用随机命名 `harmony-scp-agent-test-*.service` transient unit 和专用临时目录。准备阶段让测试进程首次故意失败，保留 failed 供调查；授权恢复后运行隔离的本机 HTTP 服务。未 enable、未修改既有服务，健康端点仅监听服务器 127.0.0.1。

| 场景 | 实际结果 |
| --- | --- |
| failed → 授权自动恢复 | 真实指标采样、service_status、模型选择 recent_logs → recover_service，授权启动 1 次；自动复查 active/HTTP 200，outcome=recovered；模型 2 次调用，处置日志 2 条 |
| 再次检查已 active 服务 | start=0，模型调用=0，健康检查 200，outcome=already_active |
| 同一测试服务健康端点切 503 | start=0，模型调用=0，明确 health_failed；未把 active 解释为业务恢复 |
| 服务端独立计数 | 测试进程共启动 2 次，其中 1 次是准备阶段故意失败，另 1 次为唯一授权恢复；Agent 没有额外重放 |
| 清理 | unitUnloaded=true、portClosed=true、temporaryDirectoryRemoved=true |

正常样例实际工具顺序：`current_metrics → service_status → recent_logs → recover_service → service_status → health_check`，真实 CPU 差值约 5.34%。结果在忽略目录 `build/agent-validation/linux-live.json`，不公开真实目标地址、认证配置或个人密钥路径。

只有获得对应服务器授权、具备既有可信主机记录和合适账号权限时才运行：

```sh
.venv/bin/python tests/agent/run_linux_validation.py \
  --target "$HARMONY_AGENT_TEST_SSH_TARGET" \
  --fingerprint "$HARMONY_AGENT_TEST_FINGERPRINT" \
  --live-key-file "$HARMONY_AGENT_MODEL_KEY_FILE" \
  --ca-file "$HARMONY_AGENT_CA_FILE" \
  --output build/agent-validation/linux-live.json
```

脚本不会更改授权方式、自动提权或安装工具；如果账号没有测试服务权限或主机身份不能核对，应停止，不通过放宽安全设置继续。该结果证明真实 Linux/systemd/HTTP 与真实模型的业务闭环，仍不能等同于 HarmonyOS 设备、打包 Native libssh2 或 UI 运行验收。

## 待真实环境验收

- 队友按契约接入 UI 后，在设备/模拟器运行授权、取消、切页/后台及状态显示；本轮未操作设备，HDC 检查返回 Connect server failed。
- 真实 Linux/systemd 与 HTTP 基础闭环已通过；其他账号权限、非 systemd/不存在服务、执行中真实断线及终端/SFTP 组合操作仍需设备侧回归。
- ARM64 真机与签名安装包；未签名构建不代表设备运行成功。
- 真实模型的本次样例只验证一个受控闭环，不代表全面回答质量、复杂注入评估或生产可用性。

最终构建命令/结果与远程提交引用见 [本批改动记录](../changes/2026-12-22-03-external-ops-agent.md)。
