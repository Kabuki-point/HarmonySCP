# Native 接口全表

代码基线：`0547a1f`，2026-12-07 核对。页面层用法见 [前端交接](README.md)，模型协议见 [提示词与调用契约](assistant-prompt.md)。

## 1. 导入、返回值及共同约定

```ts
import ssh from 'libentry.so';
import { SshStatus, TransferStatus, RemoteEntry, RemoteStatus, TerminalSnapshot, ExecStatus } from 'libentry.so';
```

权威声明：[libentry/Index.d.ts](../../entry/src/main/cpp/types/libentry/Index.d.ts)。入参检查：[napi_init.cpp](../../entry/src/main/cpp/napi_init.cpp)，连接/调度：[ssh_client.cpp](../../entry/src/main/cpp/ssh_client.cpp)。

这是同步 N-API 提交 + 后台工作线程处理 + 同步取快照的接口，没有 HTTP 路由、订阅事件、Promise 或错误对象。`boolean=true` 表示接收请求，`false` 表示参数/状态/忙等条件不允许，且不保证更新 message；调用方自己显示“未能开始”。

`connectionId` / `requestId` 经 N-API 检查为 uint32 整数。requestId 必须非零；调用方生成并匹配结果，原生层不提供跨请求去重（恢复令牌另有单次限制）。原生字符串长度限制按 **UTF-8 字节**，不是 JS 字符数。主机、认证字段、路径和服务名不得包含 NUL，且受各自规则限制；终端输入另按控制字符数据处理。

普通状态读取不会取走结果；**`readTerminal` 除外，它会排空已缓冲输出**。所有状态轮询必须在组件离开时清理。SSH 实际网络操作始终在唯一 worker 中运行。

## 2. 结构体

```ts
interface SshStatus {
  nativeAvailable: boolean;
  state: string;
  message: string;
  fingerprint: string;
  connectionId: number;
}
interface TransferStatus {
  state: string;
  message: string;
  bytes: number;
  total: number;
}
interface RemoteEntry {
  name: string;
  kind: string;
  size: number;
  modified: number;
}
interface RemoteStatus {
  state: string;
  message: string;
  path: string;
  entries: RemoteEntry[];
}
interface TerminalSnapshot {
  state: string;
  message: string;
  output: ArrayBuffer;
}
interface ExecStatus {
  state: string;
  message: string;
  output: string;
  exitCode: number;
  requestId: number;
  connectionId: number;
  sampledAt: number;
}
```

| 字段 | 单位 / 特殊值 |
| --- | --- |
| `fingerprint` | `SHA256:` 开头的 SSH 主机公钥哈希，需用户通过可信渠道比对 |
| `connectionId` | 每次 Connect 接收后递增；新连接必须视为新上下文 |
| `TransferStatus.bytes/total` | 已传/总字节；初始 0；total=0 也可为空文件，不能直接除以零 |
| `RemoteEntry.kind` | `directory`、`file`、`link`、`other` |
| `RemoteEntry.size` | 字节；`-1` 表示服务器未提供 |
| `RemoteEntry.modified` | Unix **秒**；`-1` 表示未知 |
| `RemoteStatus.path` | 服务端规范化目录路径，操作失败时可能为空 |
| `TerminalSnapshot.output` | 原始字节流；可能在 UTF-8 字符中间切开，需持续解码器 |
| `ExecStatus.exitCode` | 远端命令退出码；未取得为 `-1`，`0` 也不保证所有指标都可用 |
| `ExecStatus.sampledAt` | 手机完成读取时的 Unix **毫秒**，尚无结果为 0 |

注意：SFTP / Remote 快照没有 connectionId 和 requestId，调用者需保存自己提交时的连接，取结果前后检查 `ssh.status()`。重连后旧 SFTP 成功状态可能仍可读取，不能直接显示成新主机操作结果。

## 3. SSH 连接与认证（5 个）

```ts
connect(host: string, port: number): boolean;
authenticate(user: string, password: string, fingerprint: string): boolean;
authenticateWithKey(user: string, keyData: ArrayBuffer, passphrase: string, fingerprint: string): boolean;
disconnect(): void;
status(): SshStatus;
```

| 接口 | 前置条件与参数 | 结果及页面处理 |
| --- | --- | --- |
| `connect` | 当前 worker 已结束；host≤128 字节，仅 IPv4/IPv6 字面地址，不带用户名/端口/IPv6 方括号；port 为 1..65535 整数 | true 后轮询 status；没有域名解析；旧 worker 未结束时 false |
| `authenticate` | `state='verify'`，未提交过认证；user 非空≤256 字节、password 非空≤4096 字节、均无 NUL；fingerprint≤128 字节且必须等于本次 status.fingerprint | 用户点击“指纹一致”后才能调用；true 后清除页面密码；继续看 status，不直接显示登录成功 |
| `authenticateWithKey` | verify；user 同上；keyData 为非空 ArrayBuffer、≤64 KiB；passphrase≤4096 字节、无 NUL，可为空；fingerprint 同上 | Native 拷贝用于一次认证；调用方仍拥有原 keyData，调用后覆盖字节并丢弃口令引用；OpenSSH/PEM 实际支持依 libssh2/密钥格式 |
| `disconnect` | 任意状态可调用 | 异步请求停止，撤销恢复允许范围/令牌、清 exec 输出；void 不代表已完成断开，应等 idle/error |
| `status` | 无 | Native 实际可用时 nativeAvailable=true；不返回用户名、密码或私钥 |

```text
idle/error → connecting → handshaking → verify → authenticating → connected
连接阶段失败 → error
主动断开/取消完成 → idle
```

TCP、握手、认证各约 15 秒；指纹确认等待 120 秒。`cancelling` 是现有页面自己的标记，不是 Native SshStatus 状态。用户拒绝指纹调用 disconnect，不调用 authenticate。切后台/应用销毁也会请求 disconnect。

最小顺序：

```ts
const accepted = ssh.connect('192.0.2.10', 22); // 文档示例地址
// 轮询到 verify → 界面显示 fingerprint → 用户可信核对并确认
// ssh.authenticate(username, password, ssh.status().fingerprint)
// 轮询到 connected → 允许使用终端/SFTP/监控
```

## 4. SFTP 文件与目录（5 个）

```ts
startTransfer(upload: boolean, fd: number, remotePath: string, connectionId: number): boolean;
cancelTransfer(): void;
transferStatus(): TransferStatus;
startRemote(action: string, path: string, newName: string, connectionId: number): boolean;
remoteStatus(): RemoteStatus;
```

### 4.1 单文件传输

`startTransfer` 要求 connected 且当前连接一致、没有其他终端/SFTP/exec；fd 为 0..INT_MAX 整数、有效的本地普通文件描述符。upload=true 读取本地文件上传，false 写入本地文件下载。

remotePath 必须为绝对文件路径，≤4096 字节、不能以 `/` 结尾、最后名称不能为 `.` / `..`，不含 NUL。上传需要远端父目录写权限；下载需要读权限和普通文件目标。

Native **在返回 true 前 dup fd**；前端仍负责关闭原 fd，可以在提交后关闭原 fd。dup 共享文件偏移，提交前应确保读写位置正确；不要依赖 Native 自动 rewind/truncate。本地 picker URI 不是 fd，必须先用 `fileIo.open` 得到文件 fd。

上传以临时文件写入，完成后发布目标名，拒绝覆盖；取消/失败可能因断线留下临时文件或远端结果待核实，读取 message。下载先写 App 缓存文件，传输成功后由前端通过系统 picker 导出；Native 没有“保存到下载目录”的独立 API。失败部分文件由前端清理。**不要自动重试写入操作。**

`transferStatus.state`：`idle` → `running` → `succeeded` / `failed` / `cancelled`。`cancelTransfer()` 仅取消文件传输，不取消目录操作或 exec，也不保证已经发布的远端文件被撤回。

单次 SFTP I/O 等待约 15 秒，资源清理约 2 秒，不是整个大文件只能传 15 秒。

### 4.2 目录与单项管理

| action | path | newName | 行为 |
| --- | --- | --- | --- |
| `list` | `.`（登录目录）或绝对目录 | `''` | 返回规范化 path 和 entries |
| `mkdir` | 新目录的绝对路径 | `''` | 创建单层目录；服务端目录权限请求 0755，不递归创建父目录 |
| `rename` | 现有普通文件/目录绝对路径 | 新的单个名称 | 同目录重命名，不是完整目标路径，不要求覆盖已有目标 |
| `unlink` | 普通文件绝对路径 | `''` | 删除单个普通文件；不能当作任意 symlink 删除接口 |
| `rmdir` | 空目录绝对路径 | `''` | 仅删除空目录，不递归 |

所有 path≤4096 字节、非空无 NUL。变更操作要求最后名称有效；newName 不能空、为 `.` / `..`、含 `/` / NUL，须为有效 UTF-8，拼接后的完整目标≤4096 字节。N-API 对 action 上限 12 字节，newName 上限 4096 字节。

`remoteStatus.state` 与传输一样为 `idle/running/succeeded/failed/cancelled`。list 最多 5000 项、读取目录总等待约 30 秒；目录排前，同类按 name 排序，无法安全识别的文件名跳过并在 message 提示。失败时 entries/path 可能清空。没有独立 cancelRemote；断开连接可终止处理，但不保证撤回已提交变更。

## 5. 交互终端

```ts
terminalCommand(action: string, data: string, cols: number, rows: number, connectionId: number): boolean;
readTerminal(connectionId: number): TerminalSnapshot;
```

| action | data | cols / rows | 前置条件 |
| --- | --- | --- | --- |
| `open` | `''` | cols=2..500、rows=2..300 整数 | connected，当前 id，无活动终端/SFTP/exec |
| `resize` | `''` | 同上 | 终端已激活且不在 closing |
| `write` | 需要发送的 UTF-8 文本或控制字节字符串 | `0,0` | 终端 `open`，data 非空≤16384 字节，总待发队列≤65536 字节 |
| `close` | `''` | `0,0` | 活动终端；异步关闭 PTY，保留 SSH 连接 |

桥接层对 action≤6 字节、data≤16384 字节、cols=0..500/rows=0..300 整数做基础检查；具体动作再校验合法尺寸。不能传任意 action 名或省略参数。

状态：`closed → opening → open → closing → closed`；打开失败和远端 EOF 也会到 closed，用 message 区分。PTY 请求 `xterm-256color`；打开/单次协议操作最长约 15 秒，清理约 2 秒。

`readTerminal` 返回并取走此连接已缓存字节，最多约 256 KiB 缓冲，满时施加背压。调用不匹配 connectionId 返回 `{state:'closed',message:'连接已更换',output:空}`。用 [Utf8Decoder](../../entry/src/main/ets/terminal/TerminalBytes.ets) 连续解码；不要每包重新 new decoder，也不要同时由两页消费。`close` 不是 disconnect，返回文件页后可继续 SFTP。

## 6. 受限 exec

```ts
startExec(kind: string, argument: string, requestId: number, connectionId: number): boolean;
cancelExec(requestId: number, connectionId: number): void;
execStatus(): ExecStatus;
```

connected、当前 id、非零 requestId、终端/SFTP/exec 均空闲才接受。kind≤16 字节、argument≤512 字节（各工具另有限制）。**不存在任意 shell / command 参数**；命令仅由 [ops_exec.cpp](../../entry/src/main/cpp/ops_exec.cpp) 构造。

| kind | argument | 固定行为 / 原始 output |
| --- | --- | --- |
| `monitor` | `''` | `__OS__`+uname；`__CPU__`+/proc/stat 第一行；`__MEM__`+/proc/meminfo；`__NET__`+/proc/net/dev |
| `disks` | `''` | `__DISKS__` + `df -Pk`，容量单位 KiB，交给 ArkTS 转 bytes |
| `processes` | `''` / `cpu` / `memory` | 空参数分别给两组 Top 20；按需只取一组。`__CPU_PROCESSES__` / `__MEMORY_PROCESSES__` 后每行 pid、pcpu、pmem、comm |
| `service` | 有效 `.service` 名 | `systemctl show`，每行 `key=value`；Id、LoadState、ActiveState、SubState、CanStart、Result |
| `logs` | 有效 `.service` 名 | `journalctl --since='15 minutes ago' -n 80 --output=short-iso --no-pager` |
| `health` | 服务器回环 HTTP URL | `curl` 不跟随跳转、不读响应体、不用代理，正常 stdout 为三位 HTTP 状态码；最长 3 秒、连接最长 2 秒 |

服务名匹配 `^[A-Za-z0-9][A-Za-z0-9_.@-]{0,127}\.service$`，且不能含 `..`。Native 健康 URL：`^http://127\.0\.0\.1:([0-9]{1,5})/[A-Za-z0-9_./?=&%+-]*$`，≤256 字节，端口 1..65535。没有外网 URL、HTTPS 健康检查、认证头或可配置检查命令。

服务/日志先检查 systemctl 命令及 `/run/systemd/system`。不支持时输出 `HARMONY_UNSUPPORTED_SYSTEMD`、退出码 69；服务不存在可由 `LoadState=not-found` 判断；服务 inactive 本身不等于接口失败。日志权限不足可能同时有有效部分输出，应由 OpsTools 识别说明。

### 6.1 状态与错误

`execStatus.state`：`idle → running → done/failed/cancelled`。每次 start 重置结果，回填原 connectionId/requestId。`done` 通常表示退出码 0，不能据此判断业务健康；monitor 为支持单项失败故意让批次结束为 0，需逐项解析。

正常输出中若有 stderr，会在 stdout 后附 `\n__STDERR__\n` 和 stderr。exec 本身的 output **未脱敏**；进入模型前必须走 OpsTools/Redact，不直接把 execStatus.output 发给模型或写日志。输出过量、读取失败、超时和取消时清除不完整 output；远端非零退出若已完整读取，仍可保留输出作为证据。

一次 exec 整体等待最多 5 秒，加最多约 1 秒清理；stdout+stderr 总量限制约 64 KiB。取消匹配当前 requestId/id 才生效；协议状态清理不完整时整个 SSH 会话会转 error 并断开。取消等待并不保证远端已开始的进程停止。

```ts
const connection = ssh.status();
const requestId = 101; // 示例；实际应使用 OpsTransport 统一分配
if (ssh.startExec('service', 'demo.service', requestId, connection.connectionId)) {
  // 轮询 execStatus；必须同时匹配 id、requestId，且 state !== running。
}
```

### 6.2 合成输出示例

```text
__OS__
Linux
__CPU__
cpu 100 0 50 850 0 0 0 0 0 0
__MEM__
MemTotal:       2097152 kB
MemAvailable:  1048576 kB
__NET__
eth0: 1000 1 0 0 0 0 0 0 2000 1 0 0 0 0 0 0
```

这是协议说明的合成计数，不是真实主机数据。CPU 使用率需要第二次计数，不能凭这一包算百分比。

## 7. 单次服务恢复（3 个）

```ts
configureRecovery(service: string, connectionId: number): boolean;
prepareRecovery(service: string, fingerprint: string, connectionId: number): string;
startRecovery(token: string, requestId: number, connectionId: number): boolean;
```

| 接口 | 条件 / 返回 |
| --- | --- |
| `configureRecovery` | 用户指定本次连接允许的一个服务。connected/id匹配、服务名有效；`service=''` 可撤销。重新配置清除旧令牌；不发远端命令，不验证用户是否有启动权限 |
| `prepareRecovery` | 相同当前连接和指纹、服务已登记且非空、无运行中 exec；生成 24 字节随机数编码的 48 字符 token，有效 60 秒；拒绝返回 `''`，每次调用都会先清掉旧 token |
| `startRecovery` | token 非空且匹配、未过期、当前连接未取消、有效服务、请求编号非零且终端/SFTP/exec空闲；接收时原子消费 token，重复提交失败 |

桥接层 service≤200 字节、fingerprint≤128 字节、token≤64 字节；服务仍受上一节严格语法限制。断开、重连、重新登记都会使旧确认失效。不要把 token 放入页面可复制文本、持久记录或模型消息。

**Native 本身不显示确认框，也不记录用户点击证据。** 手动入口经 RecoveryController 完成“预检→建议→人工确认→持久记录→startRecovery”。新增外部 Agent 入口须先按 [授权契约](external-agent.md) 获得用户对当前连接/指纹/单服务的明确授权，再由 Engine 调用 `recoverAuthorized()` 复用预检、持久记录与一次执行；不能只调用 prepareRecovery 然后自动 start，也不能把模型建议当用户授权。当前账号权限由远端 systemd 最终判断，`CanStart=yes` 只是服务支持 start，不证明该账号一定获授权。本轮 Native ABI/类型/mock 未变。

worker 再检查当前状态：active 返回 `__RECOVERY__\nalready_active`，不执行 start；非 inactive/failed 返回 `state_changed`、退出码 75；LoadState 非 loaded 或 CanStart 非 yes 返回 `precheck_failed`、退出码 77；满足条件时输出 `start_requested` 再执行固定 `systemctl --no-ask-password start -- '服务名'`。没有 sudo、restart、任意动作或自动重试。

结果与普通 exec 共用 execStatus。即使 start 退出码 0，也必须重新读取 service，并按需要执行 health；执行过程中断时先查询状态，不能复用旧 token 或自动重新 prepare/start。

## 8. `libtermatlas.so` 渲染 ABI（4 个）

声明：[libtermatlas/Index.d.ts](../../entry/src/main/cpp/types/libtermatlas/Index.d.ts)，桥接：[termatlas/napi_init.cpp](../../entry/src/main/cpp/termatlas/napi_init.cpp)。这些接口只画终端，不连接 SSH，也不等于执行命令。普通页面改版复用 Terminal 组件即可。

```ts
import atlas from 'libtermatlas.so';

submitFrame(
  width: number, height: number, cols: number, rows: number,
  cellW: number, cellH: number, fontPx: number, fontFamily: string,
  clearRgb: number, cells: ArrayBuffer, extra: ArrayBuffer,
  cursorCol: number, cursorRow: number, cursorShape: number,
  cursorRgb: number, accentRgb: number,
  barX: number, barY: number, barW: number, barH: number,
  barTrackA: number, barThumbA: number
): void;
measureCellWidth(fontPx: number, fontFamily: string): number;
surfaceWidth(): number;
surfaceHeight(): number;
```

| 参数组 | 语义 |
| --- | --- |
| width/height | 实际绘制表面像素，非 ArkUI vp |
| cols/rows、cellW/cellH | 格子数、每格像素宽高 |
| fontPx/fontFamily | 字号像素、字体名 |
| clearRgb、cursorRgb、accentRgb | 解析后的 RGB 数值；accent 用于块光标内文字对比 |
| cells/extra | 行优先单元格二进制和复杂字形 UTF-8 扩展池，下面定义 |
| cursorCol/cursorRow/cursorShape | 0 起点格子位置及现有终端模型的光标形状编码；不要自行发明编码 |
| barX/barY/barW/barH | 滚动条像素矩形 |
| barTrackA/barThumbA | 轨道/滑块透明度 |

`measureCellWidth` 返回字形测量宽度，未就绪或参数错误可为 0；surfaceWidth/Height 返回当前表面像素，未创建时可为 0。submitFrame 没有成功布尔值或状态回调；渲染依赖 XComponent surface 生命周期。该 ABI 当前仅做基础参数类型检查，不能当作完备校验接口。

### 单元格布局

由 [TerminalAtlas.ets](../../entry/src/main/ets/terminal/components/TerminalAtlas.ets) 编码。每格 16 字节、行优先、多字节 little-endian：

| 偏移 | 类型 | 内容 |
| --- | --- | --- |
| 0 | uint32 | Unicode code point 或 extra 池偏移 |
| 4 | uint32 | 前景 RGB |
| 8 | uint32 | 背景 RGB |
| 12 | uint16 | attrs，属性位取自 TerminalState |
| 14 | uint8 | 显示宽度 |
| 15 | uint8 | flags：1=普通字形，2=extra 字形，0=无字形 |

extra 在对应偏移以 uint16 小端字节数开头，随后是该复杂字形的 UTF-8 字节。cells 应与 cols×rows×16 匹配。现有编码器处理组合字符、宽字符、选区及隐藏/闪烁；重做页面时不要仅用字符串截取重建该协议。

## 9. 互斥、预览与未实现项

终端激活期间不会采样；SFTP 传输、目录操作和 exec 期间，另一个操作的 start 可能返回 false。网络操作不会阻塞 ArkUI，但正在处理的短 exec 不会因为用户想开终端就自动让出。前端提示并允许重试。

[Libentry.mock.ets](../../entry/src/mock/Libentry.mock.ets) 的 start/auth/恢复接口都拒绝，status 返回 `nativeAvailable=false,state='preview'`，终端/exec 显示预览限制；不能用于证明真实 SSH 成功。libtermatlas 没有同等的业务成功 mock 契约，Preview 中是否可渲染需单独验证。

现有接口没有 SCP、多文件/递归传输、递归删除、断点续传、主机能力清单、任意命令 exec、多 SSH 会话、结构化错误码、自动提权或监控服务 HTTP 地址。若团队新增接口，必须同步声明、N-API、C++ 调用方、ArkTS 和 mock。
