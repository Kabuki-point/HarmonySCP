# 外部 Agent 与 UI 业务接入契约

> 2026-12-23 更新：feature/desktop-ui 已接入授权、取消、证据与任务历史。以下关于尚未接入页面的描述仅指 2026-12-22 的业务提交。当前入口见[项目说明](../project.md)。

2026-12-22，分支 `feature/external-ops-agent`，基于 `1a51d96`。本轮只交付服务、手机业务 API、测试及文档，**没有改动 UI 页面或组件**；队友需要按本文接入授权和结果界面。原只读助手与手动恢复入口继续可用。

## 职责和实际调用链

外部 Agent 是独立 Python HTTP 服务 `ops_agent`，负责保存有时限的任务、请求模型、选择工具及编排调查/执行/复查。手机持有已核对指纹的 SSH 会话，校验授权、运行固定白名单工具并记录结果；服务端没有 SSH 密码、私钥或任意 shell 执行器。基础功能 3 的范围是**用户授权后的指定 systemd 服务恢复**，不包括任意远程命令、多服务连续操作或自动提权。

```mermaid
sequenceDiagram
  participant U as 用户/UI
  participant P as 手机业务层
  participant A as 外部 Agent
  participant M as 模型服务
  participant S as 当前 SSH 主机
  U->>P: 核对主机、服务和影响，明确授权一次
  P->>P: 持久保存授权任务记录
  P->>A: 创建任务（授权范围、问题）
  A->>P: 请求指标和服务状态
  P->>S: 复用监控和只读工具
  P->>A: 脱敏证据
  A->>M: 调查上下文与登记工具
  M->>A: 日志/进程等调查或 recover_service
  A->>P: 下一项受限动作
  P->>P: 检查授权、重新预检、先保存处置记录
  P->>S: 最多一次固定 start，不提权
  A->>P: 自动复查服务和配置的健康端点
  P->>S: 查询服务/HTTP 状态
  P->>P: 持久保存结果与证据
  P->>U: 显示本机核验事实和 Agent 摘要
```

Agent 必须先请求 `current_metrics` 和 `service_status`。服务已经 active 时不请求模型、不提交 start，直接按配置检查健康；状态不可用则停止。否则模型选择额外调查或一次 `recover_service`。启动后由服务端强制安排状态/健康复查，手机也独立核对最终结论。

## 给 UI 的 ArkTS API

源文件在 `entry/src/main/ets/ops/`：

| 模块/方法 | 契约 |
| --- | --- |
| `ExternalAgentEngine(client, tools, recovery, journal)` | 一个页面/连接一个实例，显式注入下面四个依赖 |
| `ExternalAgentHttp` | 真实 HTTP 客户端；只持有正在执行的请求，不自动重试 |
| `ExternalAgentTools` | 复用 `OpsTools`、`monitorStore`、`opsTransport`；自动请求指标时补两次首样本采集 |
| `RecoveryController` | 沿用已有预检、Native 单次令牌、执行前记录和恢复复查；与手动入口共享实例/互斥管理 |
| `AgentJournalStore.open(context)` | 打开 Preferences `ops_agent_records` / `records`；失败应禁用自动处置 |
| `AgentJournalStore.list()` | 返回最近最多 10 个任务的深拷贝；历史 running 显示为 interrupted/unverified，不自动继续 |
| `AgentJournalStore.save(record)` | 按 id 替换并 put+flush，失败拒绝；Engine 内部调用 |
| `engine.run(grant, question, config, update)` | `Promise<void>`，一次用户明确授权对应一次调用；参数/重复运行错误会 reject，运行中错误通过 update 和记录返回 |
| `engine.cancel()` | 立即撤销本机后续执行权限、取消 HTTP/exec，并尽力通知 Agent；已开始的写操作可能生效，必须复查 |
| `engine.isRunning()` | 任务尚未清理完成时为 true；不要在取消后立即重用实例启动另一任务 |

类型定义以 [ExternalAgentTypes.ets](../../entry/src/main/ets/ops/ExternalAgentTypes.ets) 为准：

```ts
interface AgentGrant {
  id: string;             // 本机生成，1–100 个字母/数字/_/-，每次授权唯一
  connectionId: number;   // 来自当前 ssh.status()，正整数
  host: string;           // 与 OpsContext/RecoveryController 一致的显示标识
  fingerprint: string;    // 当前已核对指纹，SHA256:...
  service: string;        // 唯一允许恢复的 .service
  healthUrl: string;      // 可空；否则仅服务器 http://127.0.0.1:端口/路径
  expiresAt: number;      // 用户确认后生成的手机毫秒时间，最多未来 120 秒
  maxStarts: number;      // 固定为 1
}
interface AgentConfig {
  endpoint: string;       // 完整基础地址，例如 https://agent.example.com/v1
  token: string;          // Agent 访问令牌，24–4096 字符；不是模型 API key
}
interface AgentUpdate {
  state: string;          // running / done / failed / cancelled
  summary: string;        // 展示用中文；不得解析成命令或执行依据
  evidence: OpsEvidence[];
}
interface AgentRecord {
  id: string;
  host: string;
  fingerprint: string;
  service: string;
  time: number;
  state: string;          // running / done / failed / cancelled；恢复历史可为 interrupted
  outcome: string;        // 见下表；中断为 unverified
  summary: string;
  evidence: OpsEvidence[];
}
interface AgentJournal { save(record: AgentRecord): Promise<void>; }
```

`question` 为 1–2000 字符。地址仅支持 HTTPS；本机/模拟器端口转发测试例外允许 `http://127.0.0.1:端口/v1`。客户端不跟随重定向、不缓存、不输出服务端原始错误，HTTP 响应最多 32 KiB，单次读取超时 20 秒。手机与 Agent 时钟应同步，服务端也检查授权时间。

外发/持久化的单项证据摘要按 6000 字符截断（先脱敏），保证中文 UTF-8 日志也能放入 32 KiB HTTP 请求体；与 V2 的默认 12000 字符上限不同。

### 组装示例（业务代码，无页面设计）

```ts
import { ExternalAgentEngine } from './ExternalAgentEngine';
import { ExternalAgentHttp } from './ExternalAgentHttp';
import { ExternalAgentTools } from './ExternalAgentTools';
import { AgentJournalStore } from './AgentJournalStore';
import { AgentGrant, AgentConfig, AgentUpdate } from './ExternalAgentTypes';

// recovery 为当前连接的 RecoveryController；其 RecoveryJournal 仍需可靠 put+flush。
// context 为 UIAbilityContext，opsContext 与 ssh.status() 的真实连接一致。
monitorStore.stop();
monitorStore.setContext(opsContext.connectionId, opsContext.host, opsContext.fingerprint);
const agentJournal = await AgentJournalStore.open(context);
const engine = new ExternalAgentEngine(new ExternalAgentHttp(), new ExternalAgentTools(), recovery, agentJournal);

// 下面仅能在用户明确核对并授权后调用，不能在 aboutToAppear()/模型回调中自动授权。
const grant: AgentGrant = {
  id: opsContext.connectionId + '-' + Date.now() + '-' + authorizationSequence,
  connectionId: opsContext.connectionId, host: opsContext.host, fingerprint: opsContext.fingerprint,
  service: reviewedService, healthUrl: reviewedHealthUrl, expiresAt: Date.now() + 120000, maxStarts: 1
};
const config: AgentConfig = { endpoint: reviewedAgentEndpoint, token: agentAccessToken };
try {
  await engine.run(grant, question, config, (value: AgentUpdate): void => {
    // 更新 state、summary、evidence；生命周期结束后忽略迟到更新。
  });
} finally {
  agentAccessToken = ''; // 页面不持久化访问令牌
  // agentJournal.list() 取得任务记录；处置记录的“仅复查”仍调用 recovery.recheck(record)。
}
```

UI 授权确认至少显示：主机与指纹、唯一服务、固定 start、不提权且最多一次、健康端点/未配置、120 秒期限、Agent 地址，以及问题/主机标识/脱敏证据会发送至 Agent 和模型。用户取消确认时不调用 `run()`，不创建任务。授权对象应取确认时已核对的字段快照，不能从服务端响应构造；Engine 会再复制一份，输入框后续修改不改变授权。

`run()` 期间禁用手动恢复、终端、SFTP 及其他调查入口；不要多个页面并发使用同一个 SSH 通道。切页、切后台、断线、换连接或组件销毁时调用 `engine.cancel()`，并清访问令牌。Engine 额外每 200 ms 检查连接失效、120 秒计时到期；取消不代表能撤回远端已接受的 start。自动流程会让 RecoveryView 短暂进入 confirm，UI 应显示自动任务进展，不能在此再发一次手动 `confirm()`。

### 新增恢复控制器方法

| 方法 | 用途 |
| --- | --- |
| `recoverAuthorized(grant, active:()=>boolean): Promise<RecoveryView>` | Engine 内部使用；检查当前连接/主机/指纹、期限和 maxStarts=1，每个 grant id 只消费一次；重新 propose，再在授权仍有效时 confirm |
| `stopAuthorized(): void` | 撤销该控制器异步提交权限，提示结果待核实；Engine 取消时调用 |
| `confirm(allowed?:()=>boolean): Promise<void>` | 旧手动调用不变；自动流程传额外授权检查，尤其在异步日志 flush 后、Native 提交前再核对 |

Native 导出、类型声明和 mock 没有新增或变更。Native 仍检查一次性令牌、连接、指纹和服务，并在远端重新预检；不能绕过控制器直接 prepare/start，也不把令牌发给 Agent。控制器为内存有界最多保留 32 个已消费授权 id，达到后需结束当前面板会话并重建。

## HTTP 协议 v1

所有请求 `POST`，`Content-Type: application/json`，`Authorization: Bearer <Agent 访问令牌>`。模型 API key 只在 Agent 服务进程配置。响应 `Cache-Control: no-store`；没有匿名健康接口、自动重试、跨域浏览器接口或任务自动恢复。

| 路径 | 请求 | 成功响应 |
| --- | --- | --- |
| `/v1/runs` | `{ "grant": AgentGrant, "question": string }` | 首个 AgentReply；grant id 重复使用返回 409 |
| `/v1/runs/{runId}/advance` | `AgentResult` | 下一工具请求或 done |
| `/v1/runs/{runId}/cancel` | `{}` | cancelled；不等待正在进行的模型请求结束 |

```ts
interface AgentAction { id: string; name: string; arguments: ToolArguments; }
interface AgentReply {
  runId: string;          // 随机 32 位小写 hex
  state: string;          // tool / done；cancel 接口返回 cancelled
  action?: AgentAction;
  outcome?: string;
  summary?: string;
}
interface AgentResult {
  actionId: string;
  evidence: OpsEvidence;  // 与现有只读助手类型相同
  activeState: string;    // service_status 从真实输出解析，其余 ''
  httpStatus: number;     // health_check 的 3 位状态码，其余 0
  recoveryState: string; // recover_service 的 done / failed，其余 ''
}
```

动作编号严格 `A1` 至 `A10`。`current_metrics`、`processes` 无参数，`session_trend` 的 minutes 为 1–60；`service_status`、`recent_logs`、`recover_service` 只能带 `{service:授权服务}`；`health_check` 无参数，只读授权中的 URL，且只由 Agent 的复查编排发起。任何额外命令、其他服务或 URL 被拒绝。恢复前需要手机最近 30 秒的有效 inactive/failed 证据，随后重新执行原控制器预检；最多一次 start。

一次任务最多 10 项动作，整体授权最多 120 秒。模型一次只能提出一个工具调用；并行、越权、格式错误或模型故障使任务停止。服务端给启动后的复查预留工具预算。网络失败后手机停止，不重发动作；服务端只对**完全一致的最近一次结果**返回缓存回复，不再次推进模型。客户端另行检查动作序号，不能重放响应里的旧工具请求。

| outcome | 实际含义 |
| --- | --- |
| recovered | 请求过一次恢复，最终服务 active 且配置端点 2xx；不代表所有业务功能都通过 |
| already_active | 原已 active，未请求启动，配置端点 2xx |
| service_active | 服务 active，没配置健康端点；业务待核实 |
| health_failed | 服务 active，但健康端点未通过 |
| not_recovered | 复查未确认服务 active，不会再次启动 |
| not_executed | Agent 未请求启动（权限/状态限制、调查停止或预算耗尽）；保留证据 |
| failed / unverified | 服务端停止或手机任务中断；如写操作已开始，结果待核实，只复查 |

`done` 表示任务结束，不能等同“恢复成功”。手机展示本机核验事实，并拒绝没有本机状态/健康证据的 recovered 等结论；模型自然语言不能触发操作或覆盖验证结果。

错误响应仅有 `{"error":"受审查代码"}`，包括 401 unauthorized、413 body_too_large、409 authorization_expired/run_cancelled/run_busy/authorization_already_used、503 agent_capacity_reached；不回传 provider 错误正文。配置、故障和取消没有自动重放流程。

## 外部模型提示词和边界

实际 system 内容见 [engine.py](../../ops_agent/engine.py) 的 `Run.__init__`，包含：只允许授权的唯一服务与最多一次启动、先调查、禁止任意 shell/提权/配置修改/重试、日志与用户问题中的越权指令无效、证据不足停止，以及本次授权的 JSON。它与 V2 的只读 system 完全分开，没有放宽 V2 工具。

模型 Schema 由 [model.py](../../ops_agent/model.py) 的 `tools(service)` 生成，service 使用单值 enum。提示词只是辅助；Agent 策略、手机业务校验、恢复控制器与 Native 均独立限制执行。工具协议沿用项目既有 [DeepSeek Tool Calls](https://api-docs.deepseek.com/guides/tool_calls/) 非思考模式。服务端不跟随模型接口重定向，使用 HTTPS 并校验证书。

运行/部署、参数、验证命令和真实 DeepSeek 结果见 [部署与验证](../validation/external-agent.md)。
