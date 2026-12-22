# 前端交接与业务接口

核对日期：2026-12-22。原接口基线 `0547a1f`，新增外部 Agent 基于 `1a51d96`，分支 `feature/external-ops-agent`。本轮没有改 UI，新增能力由队友按 [外部 Agent/UI 契约](external-agent.md) 接入。

## 阅读入口

| 文档 | 用途 |
| --- | --- |
| 本文 | 页面改版、业务调用、数据字段、状态和联调 |
| [Native 接口全表](native.md) | `libentry.so` 的 18 个接口及 `libtermatlas.so` 的 4 个接口，参数限制、返回值、互斥和原始输出 |
| [模型系统提示词与调用契约](assistant-prompt.md) | 当前实际发送的 system prompt、工具 Schema、HTTP 协议及已知缺口 |
| [外部 Agent 与 UI 业务契约](external-agent.md) | 授权、取消、自动调查/执行/复查、记录、HTTP 字段和状态，及队友的接入步骤 |
| [外部 Agent 部署与验证](../validation/external-agent.md) | 服务端环境变量、启动/部署、测试命令、真实 DeepSeek 联测和设备限制 |
| [分版与设备验收](../validation/ssh-ops-delivery.md) | 已验证内容与真实 Linux / 设备 / 模型待验收项 |

## 1. 前后端分工

基础 SSH/监控的“后端”仍是手机 ArkTS 业务层和 C++ Native。新增自动处置使用独立 `ops_agent` REST 服务：用户明确授权后，手机发送问题/主机标识/脱敏证据，Agent 请求模型并返回受限工具动作，手机复用当前 SSH 会话执行。模型 key 在服务端，Agent token 仅在当前手机页面内存中；没有恢复旧 Prometheus/MCP 监控地址或主机映射。V2 原只读问答仍按现有页面直接访问模型，两个入口的配置和提示词独立。

```mermaid
flowchart LR
  UI[ArkUI 页面] --> B[ArkTS 业务层]
  UI --> N[N-API / libentry.so]
  B --> N
  N --> W[C++ 单一 SSH 工作线程]
  W --> H[已核对指纹并登录的 Linux 主机]
  B -->|仅 AI 问答 HTTPS| M[用户配置的模型服务]
  B -->|用户授权后 HTTPS| A[独立 ops_agent 服务]
  A --> M
```

| 层 | 当前位置 | 前端改版时的用法 |
| --- | --- | --- |
| 连接与页面切换 | [Index.ets](../../entry/src/main/ets/pages/Index.ets) | 可以重排页面；保留指纹先于认证、连接上下文重置和凭据清理 |
| SSH / SFTP / PTY / exec | [Native 类型](../../entry/src/main/cpp/types/libentry/Index.d.ts) | 使用已声明接口，不在页面新增网络循环或任意命令 |
| 监控 | `monitorStore`、`opsTransport` | 页面负责启动/停止采样及读取快照，不自行再开一组定时 SSH 请求 |
| 只读助手 | `AssistantEngine`、`OpsTools`、`AssistantHttpModel` | 业务类可复用；页面负责输入、取消、证据和回答显示 |
| 服务处置 | `RecoveryController` | 页面负责确认交互，控制器负责预检、令牌、提交、复查 |
| 外部 Agent 自动处置 | `ExternalAgentEngine`、`ExternalAgentHttp`、`ExternalAgentTools`、`AgentJournalStore` | UI 负责明确授权和生命周期取消，业务层负责执行与独立核验；完整字段见新契约 |
| 终端渲染 | `Terminal`、`TerminalController`、`libtermatlas.so` | 优先复用 `Terminal`；网络和渲染接口互不代替 |

**当前没有统一的 `SshService`、`SftpService` 或页面无关的历史记录仓库。** SSH 连接编排在 `Index`，文件选择/导出/临时文件清理在 `SftpPanel`，处置记录适配器在 `RecoveryPanel` 内部。团队可抽取这些逻辑，但抽取属于后续代码变更，本文不虚构现成接口。

## 2. 跨页面共同规则

- 取 `ssh.status()` 中的 `connectionId`、`fingerprint` 作为真实连接上下文；页面显示的主机字符串不能用来替代连接校验。
- 当前 `host` 显示值由 `Index.opsHost()` 组成：`用户名@IP:端口`，IPv6 用方括号。它是界面/证据元数据，不是 `ssh.connect()` 的参数。
- 每次异步操作前后校验连接，重连即使还是同一 IP 也要使旧结果、旧调查、旧确认失效。`connectionId=0` 只作为页面未连接的占位。
- 普通 Native `boolean` 返回值仅表示请求被接收；读取对应状态才知道远端结果。不要把 `true` 显示为登录、传输或处置成功。
- SSH 工作线程一次处理一个终端、SFTP 或 exec 工作。忙时请求可能返回 `false` / Promise 拒绝；提示稍后重试，不自动并发或自动重放写入动作。
- UI 不应把 `undefined`、负数未知值、采样缺口转换成 `0`。毫秒时间戳可本地化展示；远端文件 `modified` 是秒，需乘 1000。
- 现有 `state` 类型多为 `string`，没有统一错误枚举或稳定错误码。按文档列出的状态分支处理，未知值保守展示；`message` 用于提示，不适合作为业务路由条件。
- 清理定时器及挂起请求。现有应用切后台会断开整个 SSH；新导航需区分“App 真正切后台”和“切换 App 内页面”，防止误用原 `Index.onPageHide()` 导致导航即断线。

### 当前读取节奏

| 数据 | 当前节奏 | 说明 |
| --- | --- | --- |
| SSH / SFTP 状态 | 200 ms | 页面轮询；不要重复绑定多个消费者去驱动同一操作 |
| PTY 输出 | 50 ms | `readTerminal` 会取走字节，只能有一个消费者 |
| exec 完成 | 100 ms | 由 `opsTransport` 内部轮询，页面通常无需再次轮询 |
| 监控界面快照 | 500 ms | 只在有变化时更新 UI；它不是远端采样频率 |
| 远端监控 | 约 5 秒 | 监控页可见才连续采样，磁盘约 30 秒；忙时跳过 |

## 3. 页面组件的现有输入与回调

这些是现有组件契约，改版可以替换视觉层。不要把组件私有方法当成已导出的服务。

| 组件 | 输入 | 回调 / 生命周期 |
| --- | --- | --- |
| `KeyAuthPanel` | `interactive:boolean=true`；`resetToken:number=0` | `onKeyChanged(material:KeyMaterial\|undefined, passphrase:string):void`；改变 resetToken 要清除选择 |
| `SftpPanel` | `connected:boolean=false` | 无公开业务回调；自身维护目录、文件选择、传输及导出 |
| `TerminalPage` | `connectionId:number=0` | `onReturn():void`；父层先提交 `terminalCommand('open',...)` 再展示；离开关闭 PTY |
| `MonitorPanel` | `connectionId=0`、`host=''`、`fingerprint=''`、`active=false`、`assistantEnabled=false` | `onAsk():void`；出现/参数变化绑定 Store；离开停止采样 |
| `MonitorTrendChart` | `points:MonitorChartPoint[]=[]`；`from=0`、`to=0`、`maximum=100`、`maxGapMs=10000`、`color='#2563EB'` | 按真实时间和缺口绘图；`MonitorChartPoint={timestamp:number,value:number\|undefined}` |
| `AssistantPanel` | `connectionId=0`、`host=''`、`fingerprint=''`、`allowRecovery=false` | `onRecoverySuggested(service:string):void` 只是打开恢复建议，不能视为用户确认 |
| `RecoveryPanel` | `connectionId=0`、`host=''`、`fingerprint=''`、`suggestedService=''` | 无公开回调；当前在出现时创建控制器、离开时 dispose |

`KeyMaterial`：`{data:ArrayBuffer,name:string,format:string,encrypted:boolean}`。父组件拥有 keyData，调用认证后覆盖字节；不要放入模型、持久存储、日志或响应式展示数据。

`RecoveryPanel` 当前只在出现时读取 props；换主机应销毁重建，不能让原控制器带着新显示信息继续工作。`AssistantPanel` 监听 connectionId 变化；重建时也要清除 API 密钥。监控/助手/处置在现有 `Index` 中是条件挂载，SFTP 面板保留挂载以保留目录。

## 4. V1 监控业务接口

导入：

```ts
import { monitorStore } from '../ops/MonitorStore';
```

| 方法 | 返回 | 语义 |
| --- | --- | --- |
| `setContext(connectionId:number, host:string, fingerprint:string)` | `void` | 相同上下文不变；任一不同则停采、清空样本和计数基线 |
| `start()` | `void` | 可见时开始一次采样并设置约 5 秒定时器；重复调用不重复开定时器 |
| `stop()` | `void` | 停定时器，若当前有监控采样则取消；保留当前会话历史 |
| `cancel()` | `void` | 当前等同 `stop()` |
| `sampleNow()` | `Promise<void>` | 一次采样，必要时刷新磁盘；已有采样时直接返回，不排队；错误主要记录在 snapshot，不以 Promise 成功代表指标齐全 |
| `snapshot()` | `MonitorSnapshot` | 当前快照的独立副本 |
| `trend(minutes:number)` | `MonitorTrend` | 最近 1–60 分钟，范围裁剪到现有缓存；不发 SSH 请求 |

### 数据结构与单位

```ts
interface NetworkRate {
  name: string;
  rxBytesPerSecond: number | undefined;
  txBytesPerSecond: number | undefined;
}
interface DiskMetric {
  filesystem: string;
  mount: string;
  totalBytes: number;
  availableBytes: number;
  usedPercent: number;
}
interface MonitorSnapshot {
  connectionId: number;
  host: string;
  fingerprint: string;
  sampledAt: number;
  cpuPercent: number | undefined;
  memoryAvailableBytes: number | undefined;
  memoryTotalBytes: number | undefined;
  networks: NetworkRate[];
  disks: DiskMetric[];
  diskSampledAt: number;
  message: string;
  errors: string[];
  running: boolean;
}
interface MonitorSample {
  timestamp: number;
  cpuPercent: number | undefined;
  memoryUsedPercent: number | undefined;
  networkRxBytesPerSecond: number | undefined;
  networkTxBytesPerSecond: number | undefined;
  gap: boolean;
}
interface DiskSample { timestamp: number; disks: DiskMetric[]; }
interface MonitorTrend {
  from: number;
  to: number;
  availableFrom: number;
  samples: MonitorSample[];
  diskSamples: DiskSample[];
}
```

所有时间均为手机 Unix 毫秒；`sampledAt=0` 表示无成功样本。`running` 是本次采样是否进行中，不等于“页面定时器仍在运行”。CPU/内存百分比用 0–100；磁盘 `df` 百分比可能超过 100，不能改原始值。网速单位是 **字节/秒**，不是 bit/s；趋势网络值合计非 `lo` 接口，可用于总体趋势，不承诺消除虚拟网卡重复计流量。

`availableFrom=0` 表示没有缓存样本；非零只是最早保留样本时间，不能证明该范围内连续采样。`from` 是请求范围，显示覆盖起点还需结合 availableFrom 和实际 samples。最多一小时、721 个通用样本、121 个磁盘样本，重连清空。

首个 CPU 样本、间隔超过 10 秒或计数回退时 cpuPercent 为 undefined。网卡消失会保留一次空速率，重现需重新建立差值。单项读取失败用 errors 表达，其他项可继续显示。失败/忙时会写入 gap，不能解释为主机空闲；磁盘可能仍是上次读数，必须显示独立 diskSampledAt。

### 最小页面接法

```ts
// 示例为接入顺序，状态更新仍由 ArkUI 页面管理。
const current = ssh.status();
if (current.state === 'connected') {
  monitorStore.setContext(current.connectionId, hostLabel, current.fingerprint);
  monitorStore.start();
}
// UI 读取：monitorStore.snapshot()、monitorStore.trend(60)
// 页面不可见：monitorStore.stop()
// 连接结束：monitorStore.setContext(0, '', '')
```

解析层辅助函数在 [MonitorParser.ets](../../entry/src/main/ets/ops/MonitorParser.ets)：`parseMonitor(output):ParsedMonitor`、`parseDisks(output):DiskMetric[]`、`cpuPercent(previous,current):number|undefined`、`networkRates(previous,current,elapsedMs):NetworkRate[]`。原始类型 `CpuCounter={total,idle}`，`NetworkCounter={name,received,transmitted}`；`ParsedMonitor={linux,cpu,memoryAvailableBytes,memoryTotalBytes,networkCounters,errors}`。页面通常直接用 Store，不需要重复实现差值算法。

## 5. 共用 SSH 工具传输

导入 `opsTransport`，来自 [OpsTransport.ets](../../entry/src/main/ets/ops/OpsTransport.ets)。

| 方法 | 返回 | 说明 |
| --- | --- | --- |
| `busy()` | `boolean` | 只表示此 ArkTS 传输实例有活动请求；不能据此断言 Native / SFTP / 终端空闲 |
| `exec(kind:string, argument:string, connectionId:number)` | `Promise<ExecStatus>` | 管理请求 ID、100 ms 轮询、9 秒等待上限及指纹/连接检查 |
| `recover(token:string, connectionId:number)` | `Promise<ExecStatus>` | 共用请求槽，调用固定恢复接口；必须来自用户确认流程 |
| `cancel(connectionId:number)` | `void` | 取消该连接当前活动 exec，不区分工具所有者，页面不要无条件取消别人的任务 |

Promise resolve 后仍需检查 `state` / `exitCode`；远端退出非零可 resolve 为 `failed`。Promise reject 常见于忙、Native 不接受请求、连接变化或等待超时。并发第二次 exec 直接拒绝，不自动排队。允许的 kind、参数和输出见 [Native exec](native.md#6-受限-exec)。

## 6. V2 只读工具接口

导入 `OpsTools`，来自 [OpsTools.ets](../../entry/src/main/ets/ops/OpsTools.ets)。手动检查和模型共用这个工具执行器。

```ts
interface OpsContext { connectionId: number; host: string; fingerprint: string; }
interface ToolArguments { minutes?: number; service?: string; }
interface OpsEvidence {
  id: string;
  host: string;
  connectionId: number;
  observedAt: number;
  tool: string;
  target?: string;
  summary: string;
  ok: boolean;
}
interface ToolRunner {
  run(name: string, args: ToolArguments, context: OpsContext): Promise<OpsEvidence>;
  cancel(connectionId: number): void;
  current(connectionId: number, fingerprint: string): boolean;
}
```

| name | args（必须精确匹配） | 数据来源与口径 |
| --- | --- | --- |
| `current_metrics` | `{}` | 只读 V1 缓存，不主动采样；CPU/内存/磁盘/网络及各自时间 |
| `session_trend` | `{minutes:整数1..60}` | 只读缓存，汇总有效样本峰值/平均、真实覆盖、缺口及各挂载点变化；不包含历史进程 |
| `processes` | `{}` | 按需 exec，CPU 和内存分别 Top 20，PID/%CPU/%MEM/comm；无命令参数 |
| `service_status` | `{service:'demo.service'}` | systemd LoadState/ActiveState/SubState/CanStart/Result 等 |
| `recent_logs` | `{service:'demo.service'}` | systemd 日志最近 15 分钟，最多 80 行，脱敏后摘要 |

服务名需匹配 `^[A-Za-z0-9][A-Za-z0-9_.@-]{0,127}\.service$`，且不包含 `..`；不能传 shell 片段、路径、通配符或额外参数。非法工具/参数、连接变化会抛 Error；主机不支持、无权限等也可能返回 `ok=false` 证据，UI 仍应展示它。

`summary` 是**已脱敏、长度受限的字符串**，不是统一的强类型进程/日志对象。`current_metrics` 中 disks/networks 当前还是 JSON 字符串；`session_trend` 是 JSON 汇总文本；其余主要是文本输出。前端若需要表格化进程/日志，应另加解析层和明确类型，不能假设已有 `ProcessInfo[]`、`LogEntry[]`。证据 ID 按一个 OpsTools 实例从 E1 递增，不是跨会话永久 ID。

趋势摘要字段：`requestedFrom/requestedTo/availableFrom/actualFrom/actualTo`、`sampleCount/gapCount/gapTimes`（最近最多 24 个缺口时间）、`cpuPeak:{value,observedAt}`、`cpuAveragePercent`（样本算术平均）、`memoryUsedPeak`、`latest`、`diskChanges`、`diskMountCount`、`note`。缺失值 JSON 序列化时省略。`diskChanges` 最多 20 个挂载点，每项含 `mount/filesystem/from/to/beforeUsedPercent/afterUsedPercent/changePercentagePoints/beforeAvailableBytes/changeUsedBytes/availableBytes`；只对同挂载点、文件系统、总容量的前后样本比较。`changeUsedBytes>0` 表示可用空间减少，不代表已经查明写入进程。

### 手动检查示例

```ts
const tools = new OpsTools();
const status = ssh.status();
const context: OpsContext = {
  connectionId: status.connectionId, host: hostLabel, fingerprint: status.fingerprint
};
const result = await tools.run('service_status', { service: 'demo.service' }, context);
// 保存并展示 result.id / observedAt / target / summary / ok。
```

“检查主机”要先调用 `monitorStore.sampleNow()`。现有助手页在 CPU 还无差值时等待约一秒再采一次；取消后不再继续第二次采样。不要让“手动检查”依赖 API 密钥。

## 7. V2 模型调查接口

```ts
interface ModelConfig { endpoint: string; model: string; apiKey: string; }
interface AssistantUpdate { state: string; answer: string; evidence: OpsEvidence[]; }
// 构造：new AssistantEngine(modelClient, toolRunner)
// investigate(question, context, config, update, budgetMs=45000): Promise<void>
// cancel(): void
```

`ModelClient` 的完整消息结构及 HTTPS 请求见 [提示词与调用契约](assistant-prompt.md)。当前模型实现为 `new AssistantHttpModel()`，工具实现为 `new OpsTools()`。

| 项目 | 当前行为 |
| --- | --- |
| `question` | 非空、最多 2000 个 JS 字符；发模型前脱敏 |
| `context` | 当前真实 connectionId/fingerprint，加 host 显示元数据 |
| `config` | HTTPS 完整 chat completions URL，模型名最多 128 字符，非空密钥最多 4096 字符；配置仅在页面内存 |
| `update` | 回调返回 `running` / `done` / `failed`，包含中文 answer 和已取得 evidence |
| 总预算 | 最多 45 秒、最多 6 次工具调用；budgetMs 只能缩短，不能扩大上限 |
| 并发 | 一个 Engine 正在调查时再次 investigate 直接返回，不排队 |
| 取消 | 使旧代次失效、销毁 HTTP 请求、取消当前工具；不会发布独立的 `cancelled` 状态，页面自行结束 loading 并保留证据 |
| 错误 | 参数校验可 reject；调查内部错误通常通过 `failed` 回调发布；断连/取消可能直接结束而不回调 |
| 回答 | 普通字符串，不是固定 JSON 卡片结构；当前没有流式增量、跨问题聊天历史或模型持久会话 |

```ts
const engine = new AssistantEngine(new AssistantHttpModel(), tools);
await engine.investigate(question, context, config, (value: AssistantUpdate) => {
  // 用 value.state 控制忙闲，用 value.answer 展示文本，证据始终独立可展开。
});
// 用户取消：engine.cancel()；页面也需让自己发起的预采样/手动检查停止。
```

现有 `AssistantPanel.ask()` 在调查前预采样，外层 45 秒预算包含预采样。直接复用 Engine 时应自行复用这一编排，否则 `current_metrics` 可能只有旧缓存或无样本。离开页面/换连接后取消并清空 API 密钥。不要将模型回答拼入 Native 命令，也不要仅凭文本中出现“建议启动”就触发确认或执行。

## 8. V3 处置控制器

导入 [RecoveryController.ets](../../entry/src/main/ets/ops/RecoveryController.ets)。V2 模型没有该控制器引用，仍无写工具；外部 Agent 新增 `recover_service`，手机只有在已有明确授权时通过 Engine 调用控制器。所有入口均没有任意 shell 工具。

```ts
interface RecoveryView {
  state: string;
  message: string;
  service: string;
  before: string;
  after: string;
  expiresAt: number;
}
interface RecoveryRecord {
  id: string;
  host: string;
  fingerprint: string;
  service: string;
  time: number;
  before: string;
  after: string;
  outcome: string;
}
interface RecoveryJournal { save(record: RecoveryRecord): Promise<void>; }
```

构造：`new RecoveryController(connectionId, host, fingerprint, journal, changed)`，其中 `changed(view:RecoveryView):void` 更新页面。控制器绑定构造时的连接；换连接请 dispose 并重建。

| 方法 | 返回 | 业务含义 |
| --- | --- | --- |
| `snapshot()` | `RecoveryView` | 当前 view，当前实现返回原对象；页面只读，勿修改字段 |
| `propose(service:string, healthUrl:string)` | `Promise<void>` | 只读预检，再登记本次允许的服务并申请确认令牌；不会提交 start |
| `cancel()` | `void` | 仅在 confirm 阶段有效，丢弃本控制器令牌，不提交 start；不是执行中撤销 |
| `confirm(allowed?:()=>boolean)` | `Promise<void>` | 旧手动调用不变；自动流程附加授权检查，flush 后再次核对，再一次 start/复查 |
| `recoverAuthorized(grant, active)` | `Promise<RecoveryView>` | 外部 Agent Engine 内部使用；仅用户明确授权的连接/指纹/单服务，最多消费一次 |
| `stopAuthorized()` | `void` | 取消自动流程后续提交；已开始的操作留待复查 |
| `recheck(record:RecoveryRecord)` | `Promise<void>` | 同 host/fingerprint 才查询服务当前状态；不再次启动，也不补做健康检查或改写原处置历史 |
| `dispose()` | `void` | 使异步 UI 结果和本地 token 失效；不承诺撤销 Native 已接收的操作 |

`healthUrl` 可为空，否则当前控制器仅接受 `http://127.0.0.1:1..65535/路径`，总长≤256，路径字符集 `[A-Za-z0-9_./?=&%-]`。从**服务器**访问其自身回环地址，不是访问手机。Native 还接受路径中的 `+`，当前前端校验更严格；不要绕过控制器扩展允许范围。

### 状态与显示

```text
idle → checking → confirm → executing → verifying → done
          ├→ done（已经 active，无需启动）
          └→ failed
confirm → idle（取消） / failed（确认失效）
checking / executing / verifying → failed（在仍有效连接下发生错误）
```

主机改变/断开或 dispose 时，异步流程可能直接停止更新，页面必须依连接状态退出忙态，不能一直等 changed。`before/after` 是 systemd ActiveState 文本或“未知”，不是枚举成功标志。`done` 只表示流程结束，**不等于业务恢复**：

| 结果 | 应保留的结论 |
| --- | --- |
| 服务未确认 active | 尚未确认恢复 |
| active，无健康检查 | 服务已启动，业务仍待核实 |
| active，健康检查非 2xx 或失败 | 服务已启动，健康检查未通过 |
| active，用户配置健康端点 2xx | 配置的健康检查通过；端点是否充分代表业务由服务维护者定义 |
| 操作中断 | 结果待核实，重连后先查询，不自动重放 |

手动确认页面必须显示主机/指纹、服务、固定 start 动作、可能影响及到期信息，点击后才调用 confirm。自动入口按 [外部授权契约](external-agent.md) 一次确认范围后调用 Engine，不在每个自动工具步骤重复确认。UI expiresAt 为手机毫秒时间，Native 令牌仍以自身单调时钟判定 60 秒过期。

### 本地记录边界

当前 `LocalRecoveryJournal` 在 `RecoveryPanel` 内部，**未导出**。它用 `preferences` 名 `ops_recovery_records`、键 `records` 保存 JSON 数组，按 id 替换，最新在前，最多 30 条；save 必须完成 put+flush 才 resolve。存储不可用时不得继续 start。改版若不复用整个面板，需自行提供满足该接口的存储适配器。

执行前的记录先标“待核实”。断线、退出面板或复查中断可能保留该标记；重连后按同主机和指纹展示并提供“仅复查当前状态”，不能把挂起记录当待执行队列。当前没有删除记录、导出审计、结构化结果码或历史查询服务 API。

`serviceProperty(output,key):string`、`validRecoveryService(service):boolean`、`validHealthUrl(url):boolean` 为现有导出辅助函数。它们做解析/参数校验，不替代用户确认和 Native 最终校验。

## 9. 终端 UI 可复用边界

`Terminal` 的输入为 `controller:TerminalController`、`options:TerminalOptions`、`showKeyBar=true`、`inputEnabled=false`；回调为 `onData(data):boolean`、`onResize(cols,rows):void`、`onTitleChange(title):void`、`onOptionsChange(options):void`。`onData=false` 表示未提交，不能乐观显示输入已发送。

`TerminalController` 公开方法：`setReply(fn)`、`getBuffer()`、`attachUI(hooks)`、`detachUI()`、`write(data)`、`focus()`、`clear()`、`reset()`、`paste()`、`getCols()`、`getRows()`。write 接收解码后的终端文本；clear/reset 是本地显示/缓冲操作，不等于远端清屏命令或断开 SSH。buffer/parser 是终端内部结构，页面改版通常无需依赖。

`TerminalOptions` 支持 `create()`、`clone()`、`withFontSize()`、`withFontFamily()`、`withLineHeight()`、`withTheme()`、`withCursorStyle()`、`withCursorBlink()`、`cursorShapeCode()`；改变外观时替换对象触发绘制。Native 字节流及底层绘图 ABI 见 [终端接口](native.md#5-交互终端)。

## 10. 前端交接验收

| 场景 | 前端必须保留的行为 |
| --- | --- |
| 未登录 / 核对指纹 | 不显示伪造监控；确认指纹前不发送认证凭据 |
| 登录成功 | 清密码/私钥引用；主机、账号、时间可辨认 |
| 首样本 / 中断 | CPU 显示采样中，缺口留空，独立展示各挂载点和网卡 |
| 终端 / SFTP 忙 | 不抢占会话，不把本次未采样显示成 0 |
| 模型未配置 / 故障 | V1 和手动检查仍可用，已有证据可打开 |
| 取消 / 切主机 | 不追加旧答案、旧样本或旧确认；取消后 loading 可结束 |
| 服务恢复 | 建议、用户确认、执行结果、健康结果分阶段展示；双击不重复提交 |
| 执行中断 | 待核实记录可见，只复查，不自动再次执行 |
| Preview | 明确静态预览，不能展示真实登录/真实处置成功 |

## 11. 已知接口缺口

现有代码足以复用业务逻辑，但还不是完整的设计系统或统一前端 SDK：缺统一页面 ViewModel、结构化错误码、结构化进程/日志列表、可配置能力清单、多会话管理、历史记录仓库导出、流式回答和多轮聊天历史。模型证据引用和回答格式目前也未强校验，详见 [提示词说明](assistant-prompt.md)。团队做 UI 时应按当前契约接入；如需要这些新契约，单独设计并同步 Native、ArkTS 和测试。
