# 外部 Agent 授权自动调查、执行与复查

- 日期：2026-12-22（Asia/Shanghai）
- 执行者：Codex；用户追加要求后由子 agent `linux_agent_validation` 执行真实 Linux 联测
- 关联：基于 `1a51d96`，[交付分支 feature/external-ops-agent](https://github.com/Kabuki-point/HarmonySCP/tree/feature/external-ops-agent)；本批用户已授权提交并推送代码及接口文档，最终提交号以该分支 Git 引用为准

## 需求与目的

补齐基础功能 3：独立外部 Agent，复用当前 SSH 监控和服务恢复，在用户明确授权后自动调查、最多一次启动并复查。用户后续明确 UI 全部交队友，要求更新前后端 UI 接口文档并上传远程。可选告警不在本批范围。

## 具体操作

- 新增 `ops_agent/{policy,model,engine,server}.py`：标准库 HTTP 服务、访问鉴权、授权/工具/结果校验、独立模型循环、单次启动、强制服务/健康复查、取消、预算和幂等结果接收。模型/Agent 访问令牌从环境或文件读取；无 SSH 凭据或任意 shell 执行器。
- 新增 `ExternalAgent{Types,Http,Engine,Tools}.ets` 与 `AgentJournalStore.ets`：可给队友 UI 调用的业务 API，复用 monitorStore/OpsTools/opsTransport；本机独立限制连接/指纹/服务/期限/工具顺序/启动次数/复查证据，执行前先持久记录，取消和中断不重放。
- `RecoveryController.ets`：增加范围授权入口和停止接口；沿用预检/Native 一次性令牌/执行前日志/复查，异步日志 flush 后增加有效性检查。手动 confirm 调用兼容，Native ABI/NAPI/类型/mock 不变。
- 新增 `tests/ops/external-agent*.test.cjs`、`tests/agent/test_agent.py` 和 `run_cross_process.py`，覆盖本机边界、真实 HTTP 组合以及可显式启用的真实模型样例。
- 用户追加真实服务器测试后，新增 `run_linux_validation.py` / `external-agent-linux.test.cjs`：按既有 OpenSSH 信任与认证连接，仅操作随机独立测试单元/目录；直接提取产品命令生成器编译测试 CLI。
- 新增 `docs/api/external-agent.md`、`docs/validation/external-agent.md`；更新 API 首页、Native 授权说明、V2/外部 system 边界、项目范围及索引；对前一批差距检查追加后续进展。
- 按本机工具清单约定，登记外部 Agent 的本地入口、环境变量名和验证状态；没有写入配置值或凭据。
- 最终未改 `pages/`、`components/` 或页面资源；先前临时加入的自动授权控件已按用户指示移除。UI 队友需完成接入，业务测试不依赖新 UI。

## 验证

- DevEco 自带 Node 执行原 `monitor`、`transport`、`assistant`、`recovery`、`trusted` 五组测试，以及新增 external-agent 业务测试：PASS。
- `.venv/bin/python -m unittest discover -s tests/agent -p 'test_*.py' -v`：16 项 PASS，含真实环回 HTTP。初次在沙箱内监听失败；按用户测试授权允许临时环回服务后执行通过。
- `.venv/bin/python tests/agent/run_cross_process.py`：四场景通过；正常 recovered/start=1、503 health_failed/start=1、已 active 不调用模型且 start=0、start 后断线 unverified/start=1。真实 ArkTS 业务模块与外部 Python HTTP 服务互通，SSH 为 Native 夹具。
- 用户指定的 DeepSeek 密钥仅由测试进程读取。先只读查询模型 ID，再以 deepseek-flash 实测，最多 6 次模型调用预算，本轮实际 3 次：recent_logs → processes → recover_service。实际总工具链为指标、服务、日志、进程、恢复、服务复查、健康复查；start=1、active/200、recovered。只发送合成主机数据，未操作真实服务器。
- 上述为首轮合成 SSH 样例；用户随后明确要求真实服务器联测。子 agent 以既有 known_hosts 严格校验及现有账号权限在真实 Linux/systemd255 上实测：正常 failed→start→active/200，Agent 授权 start=1，模型 2 次选择 recent_logs→recover_service；已 active 与健康503场景均 start=0、模型调用=0。测试进程独立计数总2次（准备阶段故意失败1次+授权恢复1次），无额外重放。清理确认 unitUnloaded/portClosed/temporaryDirectoryRemoved 全为 true；未触碰既有业务服务，未修改安全/认证/权限。
- Python 默认 CA 路径缺失导致首轮 TLS 验证失败；从本机已有系统信任的公开 CA 导出到忽略目录并显式使用后成功。没有禁用证书验证、修改系统信任或全局工具环境。
- 构建按项目 SDK/JBR/Node 与 `assembleHap --no-daemon` 执行；最终结果、文档检查和提交前复核追加在下方。

### 最终本机构建与复核

- 最终 `assembleHap --no-daemon`：BUILD SUCCESSFUL，3 s 578 ms（增量）。产物为忽略目录中的未签名 HAP，保留既有终端 READ_PASTEBOARD 权限告警和未配置签名告警，无新增告警；不代表设备运行。
- ArkTS 初轮构建发现构造函数参数属性与结构类型的兼容问题，已按项目 ArkTS 约束改为显式成员及接口实现；最终构建通过。新增超时测试的模拟时钟曾固定在装载前，导致过期断言不可靠，已改为真实时钟偏移并验证取消/过期 flush 场景通过。
- `git diff --check`、本批文档相对链接与代码块、根 README 零字节检查通过。确认 pages/components 没有最终差异；build、CA 公共证书、模型测试产物、虚拟环境与个人密钥文件不入库。

## 限制与风险

- 本轮没有 UI 接入及设备运行结果；HDC 检查返回 Connect server failed。构建不能替代 UI/设备验收。
- 真实 Linux/systemd/HTTP/DeepSeek 基础闭环已测，但用 OpenSSH 测试适配替代设备 NAPI；其他账号权限、真实中断异常、设备终端/SFTP组合及 ARM64 真机仍待验证。
- 不重复构建/测试未修改的 C++ 核心；当前宿主机 libssh2 静态测试库不存在，既有 Native 历史证据继续保留，未声称本轮完成 Native 真实 SSH 回归。
- 外部服务内存任务和共享访问令牌适用于本轮受控部署，不是生产多租户系统；正式网络接入需要 HTTPS 反向代理。证据脱敏沿用既有规则，不能识别所有任意未标记秘密。
- UI 队友必须落实明确授权、生命周期取消、输入快照、令牌清理与单 SSH 通道互斥；接口文档已列具体要求。

## 后续事项

队友按新契约接入 UI，部署外部 Agent，完成设备端完整课程演示及异常回归；可选安全告警后续另做。未经新的明确授权不合入或推送 main。
