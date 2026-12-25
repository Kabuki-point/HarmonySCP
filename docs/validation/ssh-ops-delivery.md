# SSH 运维助手分版交付与验收

2026-12-07（Asia/Shanghai）。基线 `1bc6e78`，旧监控原型 `0c1dae3` 保留在 Git stash；没有恢复旧服务端或个人配置。

## 产品边界与交付顺序

人工核对指纹、通过 SSH 登录后，即可使用当前账号允许的监控和运维检查。服务器不安装采集器，手机不配置监控服务地址、令牌或主机映射。只有 AI 问答需要用户在本次页面会话填写可用的 DeepSeek 模型服务配置。

| 版本 | 本地功能分支 | 用户能力 | 发布前验收标志 |
| --- | --- | --- | --- |
| V1 | `feature/ssh-monitor-v1` | CPU、内存、每个挂载点、每个网卡和会话趋势 | 只有 SSH 的 Linux 主机无需模型可监控；持续采样后终端、SFTP 仍可用 |
| V2 | `feature/readonly-ops-v2` | V1，加手动检查和有限次 Function Calling 中文调查 | “这台机器为什么卡”回答包含观测时间、指标、证据；模型不可用时手动工具可用 |
| V3 | `feature/service-recovery-v3` | V2，加预检、人工确认、一次启动和恢复复查 | 测试服务停止后完整走通发现、诊断、确认、执行、验证 |

V2 是第一个 Agent 发布候选。分支按 V1 → V2 → V3 递进，版本源码和 HAP 可分别交付。是否满足“可发布”，仍以本文设备和 Linux 实机验收为准。

## 实现约束

- `ops_exec.*` 在既有 SSH worker 上运行固定白名单命令，禁止提交任意 shell。N-API、C++ 和 ArkTS 均校验连接、请求编号及参数。
- 一次 exec 最多等待 5 秒，清理最多约 1 秒，总输出最多 64 KiB。通道协议状态无法安全清理时废弃连接；取消不代表已经撤回远端已开始的操作。
- 面板可见时约每 5 秒采样，磁盘约 30 秒刷新。终端、SFTP 或调查占用时跳过，曲线保留缺口。文件/终端可能需要等待正在完成的短采样，再重试入口。
- CPU 由相邻 `/proc/stat` 差值计算，guest 不重复计数；首样本显示“采样中”。内存优先 `MemAvailable`，旧内核回退 free + buffers + cached 近似值。网络按实际间隔计算，计数回退和接口消失留空。
- 样本时间是手机完成 SSH 读取的时间。趋势最多保留一小时、721 个样本，磁盘最多 121 个；切换连接清空，不虚构登录前历史。
- V2 工具仅有缓存指标、会话趋势、现场进程排行、指定服务状态、最近 15 分钟最多 80 行日志。进程只取 `comm`，不取 argv、环境或终端内容。`ps %CPU` 为存活期间平均值，不能据此定位历史瞬时峰值的进程。
- 单次调查最多 6 次工具调用、45 秒；HTTPS 模型响应最多 64 KiB，无重定向和持久缓存。用户主动提问才请求模型。失败保留已取得证据。脱敏覆盖常见密钥、Bearer、口令键值和 URL 用户信息，不能保证识别任意未标记秘密。
- 工具输出作为不可信数据；模型无法越过工具白名单。三篇本地手册使用会话证据，不依赖 Prometheus / Exporter。
- V3 仅允许用户本次指定的一个 `.service`，固定 `systemctl --no-ask-password start`，不提权。Native 确认令牌绑定指纹、连接和服务，60 秒到期，提交时原子消费。执行前再检查，已运行时结束，过渡状态拒绝。
- 执行前先持久化本地待核实记录（最多 30 条），存储失败不执行；断线不重放，重连后从记录“仅复查当前状态”。可选健康检查只访问服务器 `127.0.0.1` 的 HTTP URL，限时、不跳转、不读取响应体。2xx 表示配置端点通过，端点是否代表实际业务由维护者定义。

## 自动验证

使用 DevEco 自带 Node 和 TypeScript，不新增依赖。V1 运行 monitor / transport；V2 增加 assistant；V3 增加 recovery：

```sh
/Applications/DevEco-Studio.app/Contents/tools/node/bin/node tests/ops/monitor.test.cjs
/Applications/DevEco-Studio.app/Contents/tools/node/bin/node tests/ops/transport.test.cjs
/Applications/DevEco-Studio.app/Contents/tools/node/bin/node tests/ops/assistant.test.cjs
/Applications/DevEco-Studio.app/Contents/tools/node/bin/node tests/ops/recovery.test.cjs
```

其他系统设置 `HARMONYSCP_TYPESCRIPT` 指向本机 `typescript.js`。测试仅使用合成凭据和模型桩，不读取个人 API 密钥。

Native 集成使用宿主机 libssh2 1.11.1 / OpenSSL 3；`HARMONYSCP_HOST_LIBSSH2` 指向宿主机静态库，不能使用 HarmonyOS 目标库：

```sh
mkdir -p build/ops-validation
clang++ -std=c++17 -pthread tests/native/ssh_client_test.cpp \
  entry/src/main/cpp/ssh_client.cpp entry/src/main/cpp/sftp_transfer.cpp \
  entry/src/main/cpp/terminal_session.cpp entry/src/main/cpp/ops_exec.cpp \
  -Ientry/src/main/cpp -Ientry/libs/include "$HARMONYSCP_HOST_LIBSSH2" \
  -L/opt/homebrew/opt/openssl@3/lib -lcrypto -lz -o build/ops-validation/ssh_client_test
.venv/bin/python tests/native/integration.py build/ops-validation/ssh_client_test
```

双 ABI HAP 构建沿用 [项目命令](../project.md#环境与构建)。实际结果见 [改动记录](../changes/2026-12-07-01-ssh-ops-delivery.md)。本机桩测试和构建不等于 Linux 主机或设备验收。

## 设备与 Linux 验收清单

本轮尚未执行以下实机项目。测试使用专用合成账号；不修改用户现有 SSH 安全配置。

| 范围 | 必须观察到的结果 | 当前状态 |
| --- | --- | --- |
| V1 普通 Linux SSH | 无模型看四类指标；首 CPU 采样中；两挂载点独立 | 待设备验收 |
| V1 连续 3 分钟 + 终端/SFTP | 仅覆盖 3 分钟，终端输入、大文件传输完成，再开监控有缺口 | 待设备验收 |
| V1 SFTP-only / 切主机 | 明确 exec 限制，断线停采，旧样本不进新连接 | 待设备验收 |
| V2 现场高占用 / 历史缺失 | 先取指标再查排行；无峰值时进程样本则不归因 | 待真实模型与设备验收 |
| V2 服务与权限 | 区别停止、不存在、无日志权限、不支持 systemd | 待设备验收 |
| V2 模型超时 / 取消 | 停止后续工具，保留证据，手动检查仍可用 | 本机桩；待设备验收 |
| V3 测试服务停止 | 核对主机/服务/影响；取消无写入，确认一次 start 并复查 | 本机 fixture；待 systemd 实机 |
| V3 active + HTTP 503 | 服务已启动，健康检查未通过，业务待核实 | 本机桩；待设备验收 |
| V3 执行中断线 | 待核实记录保留，重连只查询、不重放 | 本机桩；待设备验收 |

## 实现参考

- [libssh2 exec](https://libssh2.org/libssh2_channel_exec.html)：现有会话的非交互通道。
- [Linux /proc](https://docs.kernel.org/filesystems/proc.html)：计数定义。
- [DeepSeek Tool Calls](https://api-docs.deepseek.com/zh-cn/guides/tool_calls/)：非思考模式多轮工具协议。

ServerBox、Linux MCP Server、HolmesGPT 和 Rundeck 为需求阶段设计参考，本轮没有整体移植或新增运行依赖、MCP 服务。
