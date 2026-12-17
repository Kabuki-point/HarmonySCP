# SSH 运维助手模拟器验收（2026-12-17）

2026-12-17（Asia/Shanghai）。在被测 HAP 上通过 x86_64 / API 26 模拟器实际操作并核对 Paramiko 夹具服务端事件。本文记录已执行项目、证据、测试夹具问题与未验证范围；真实 Linux systemd 主机、真实模型调用和 ARM64 真机仍以 [分版验收](ssh-ops-delivery.md) 的设备清单为准。

## 环境与链路

- 宿主机：Windows 11、DevEco Studio 26.0.0.865；`hvigorw --mode module -p module=entry@default -p product=default assembleHap --no-daemon` 构建成功。
- 模拟器：`Mate 90 Pro`，x86_64 / API 26，`127.0.0.1:5555`，`power-shell timeout -o 1800000` 防止锁屏触发切后台断连；未签名的 `entry-default-unsigned.hap` 通过 `hdc install` 安装成功。
- 应用代码：`main` 提交 `72134e3`；修复恢复面板按钮后重新构建为本地提交 `054e53c`。
- 测试服务：`build/ops-emulator/ops_server.py`（不入库），Paramiko 5.1.0，仅监听宿主机 `127.0.0.1:23222`；使用内存生成的 RSA 2048 主机密钥和一次性合成账号。
- 链路：应用连接模拟器 `127.0.0.1:2222` → `hdc -t 127.0.0.1:5555 rport tcp:2222 tcp:23222` → 宿主机 `23222` → 夹具服务。
- UI 操作：`hdc shell uitest`（dumpLayout / uiInput click、text、swipe、keyEvent）。测试服务端事件写入 `build/ops-emulator/status.json`，结果写入 `build/ops-emulator/results.json`；两者都在忽略的 `build/` 目录，不入库。

## 夹具能力

`ops_server.py` 只在固定命令模式下返回确定性数据，不执行提交的命令：

- `monitor`：`__OS__`、`__CPU__`、`__MEM__`、`__NET__`，CPU 与网络计数随每次请求递增。
- `disks`：`__DISKS__`，返回 `/` 与 `/data` 两个挂载点。
- `processes`：`__CPU_PROCESSES__`、`__MEMORY_PROCESSES__`。
- `service`：`LoadState`、`ActiveState`、`SubState`、`CanStart`；`demo.service` 跨连接保留 active 状态，start 后变 active 并累计 `starts`。
- `logs`：普通日志行（含合成 `password=` 用于脱敏断言）；`logs-denied` 返回权限不足 stderr。
- `health`：`200`；`health-fail` 返回 `503`。
- 异常模式：`ops-denied`（拒绝 exec 通道）、`ops-timeout`（7 秒不返回）、`ops-overflow`（输出 70 KiB）、`drop-after-start`（start 后主动断开）、`service-cannot-start`（`nostart.service` 的 `CanStart=no`）、`missing.service`、`unsupported.service`。
- `service-state` 文件用于预置服务状态，首次读取后立即删除（一次性消费）。

## 已执行并通过

| 场景 | 方式 | 观察结果 |
| --- | --- | --- |
| 基线：登录、入口、打开终端并返回 | 自动 + 手动 | 登录后出现“主机监控”“问运维助手”，打开终端后能返回文件页 |
| V1 监控采样 | 自动 | 页面显示 CPU、内存、`eth0`、`/` 与 `/data` 两个挂载点；服务端周期收到 `monitor`、`disks` 命令 |
| V1 离开监控面板停止采样 | 自动 | 离开面板后服务端不再收到 `monitor` 命令 |
| V2 助手四项手动检查 | 自动 | “检查主机”“高占用进程”“检查服务” `demo.service`、“近期日志”均生成证据卡片；日志 `password=` 显示为 `[已隐藏]` |
| V2 非法服务名 | 手动确认 + 自动 | 输入 `../demo.service` 后显示“请输入具体的服务单元名，例如 nginx.service。”，不发出 exec |
| V3 正常恢复（带健康检查） | 手动 | 预检 `inactive` → 确认启动 → 复查 `active` → 健康检查 200；页面显示“服务已启动，配置的 HTTP 健康检查通过，业务已恢复。”；服务端 `exec_start` 一次，`starts=1` |
| V3 仅复查不重放 | 手动 | 点“仅复查当前状态”显示当前状态，服务端未新增 `exec_start` |
| V3 已运行不重复启动 | 手动 | 服务 active 时生成建议提示“服务已在运行，本次无需启动”，未发 start |
| V3 取消不提交 | 手动 | 出现确认后点“取消”，显示“已取消处置，没有提交启动操作”，未发 start |
| V3 健康检查失败 | 手动 | 服务启动后返回 503，页面提示“服务已启动，健康检查未通过，业务恢复仍待核实” |
| V3 确认 60 秒过期 | 手动 | 等待超过 60 秒后确认被拒绝，提示确认已失效，未发 start |

## 测试夹具与驱动的修正（非应用缺陷）

- 监控夹具最初每次返回相同的 `/proc/stat` 计数，`cpuPercent()` 因 `Δtotal=0` 返回 `undefined`，页面一直是“采样中”；改为每次请求递增 CPU 与网络计数后恢复正常显示。
- 自动化场景曾误把按钮文案当作 Text 节点断言、滚动位置停在键盘遮挡区、以及 `Ctrl+A` 后输入留下全角字符残片；这些属于驱动脚本/模拟器输入问题。恢复面板的按钮禁用则是应用问题，已单独修复并记录于 [改动记录](../changes/2026-12-17-01-recovery-panel-button.md)。
- `ops_server.py` 的 `sync_service_from_mode()` 原先在每次 exec 前重置服务状态，导致 start 成功后的复查显示回 `inactive`；改为首次读取 `service-state` 后删除文件，避免重复重置。

## 未执行或未验证

- V3 执行中断线（`drop-after-start`）、`missing.service`、`unsupported.service`、`nostart.service` 等错误分支。
- V2 模型不可用降级（配置不可达 HTTPS 地址后的提示、证据保留与 API 密钥不进入页面文本）。
- V1 的 `ops-denied`、`ops-timeout`、`ops-overflow`、`logs-denied` 异常模式。
- V1 连续监控 3 分钟以上及终端/SFTP 占用时的缺口表现。
- 真实 Linux systemd 主机、真实 DeepSeek 模型调用、ARM64 真机与签名安装包。

## 复现步骤

```sh
# 1. 构建并安装（在仓库根目录）
export DEVECO_SDK_HOME="D:/DevEco Studio/sdk"
export JAVA_HOME="D:/DevEco Studio/jbr"
export NODE_HOME="D:/DevEco Studio/tools/node"
export PATH="/d/DevEco Studio/tools/node:/d/DevEco Studio/tools/ohpm/bin:/d/DevEco Studio/tools/hvigor/bin:$PATH"
ohpm install
hvigorw --mode module -p module=entry@default -p product=default assembleHap --no-daemon

# 2. 启动模拟器（带窗口），等待 hdc targets 出现 127.0.0.1:5555
"/d/DevEco Studio/tools/emulator/Emulator.exe" -start "Mate 90 Pro"
hdc -t 127.0.0.1:5555 shell "power-shell timeout -o 1800000"
hdc -t 127.0.0.1:5555 install entry/build/default/outputs/default/entry-default-unsigned.hap

# 3. 启动夹具并建立反向端口转发
build/sshtest/Scripts/python.exe build/ops-emulator/ops_server.py
hdc -t 127.0.0.1:5555 rport tcp:2222 tcp:23222

# 4. 手动测试：连接 127.0.0.1:2222，凭据与主机指纹从
#    build/ops-emulator/credentials.json 与 status.json 读取（不写入日志）
#    服务模式通过 build/ops-emulator/mode，服务预置通过 service-state（一次性）
```

测试结束后删除 `hdc fport` 映射、停止夹具与模拟器，并删除 `credentials.json`、`status.json` 等临时状态文件。

## 限制

- 所有结果来自 Paramiko 夹具与 x86_64 模拟器，**不等于**真实 Linux systemd 主机、真实模型调用或 ARM64 真机验收；[分版验收](ssh-ops-delivery.md) 的发布门槛仍未全部满足。
- 测试脚本位于忽略目录 `build/ops-emulator/`，未纳入版本控制；需要队友复现时可另行整理到 `tests/`。
- 权限、systemd、日志能力均以测试服务返回的桩数据模拟，未覆盖真实账号限制。
