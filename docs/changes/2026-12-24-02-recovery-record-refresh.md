# 补充异常路径回归并修复处置记录列表刷新

- 日期：2026-12-24（Asia/Shanghai）
- 执行者：DSH agent（lead）
- 关联：`feature/desktop-ui` 基线 `750af32`；本轮有 1 处源码修复（随本批文档一并提交并推送）

## 需求与目的

继续在无真机、无真实 Linux/systemd 主机的前提下，用模拟器 + 合成 SSH 夹具补齐异常路径验证。补验中发现：故障处置完成后，主结果已更新，但“本机最近处置记录”卡片仍显示旧的待核实结果，直到离开再进入页面才刷新；这会误导用户对处置结果的判断，因此一并修复。

## 具体操作

- `entry/src/main/ets/components/RecoveryPanel.ets`：将处置记录 `ForEach` 的键由 `record.id` 改为 `record.id + '|' + record.after + '|' + record.outcome`。同一条记录由待核实原地更新为终态时，键发生变化，迫使卡片重建并显示新内容。
- 通过测试夹具（`build/` 下忽略目录）增加 `missing.service`、`unsupported.service`、`nostart.service`、`logs-denied`、`healthfail` 分支以及合成 PTY/shell、SFTP，在 `desktop-ui` 模拟器上补测：
  - 可信服务器：不一致警告（旧指纹仍保存）→ 显式更新 → 重连命中 → 移除（`entries=[]`）；
  - V2/V3 异常：`missing.service`、`unsupported.service`、`nostart.service`、`logs-denied`、`healthfail`（HTTP 503）；
  - V1：连续监控 3 分钟 → 终端输入 `v1test` 回显 → SFTP 列出 `welcome.txt` → 回监控继续采样。
- 重新构建并安装修复后的未签名 HAP（13,655,523 字节），复测 `healthfail` 完成后记录卡片立即显示最终结果。
- 更新 `docs/validation/desktop-ui-regression.md` 的补充回归与结果、限制；更新 `docs/README.md` 索引。

## 验证

- 修复后 `hvigorw --mode module -p module=entry@default -p product=default assembleHap --no-daemon`：BUILD SUCCESSFUL，11 s 461 ms；保留既有 `READ_PASTEBOARD` 和未配置签名告警。
- 模拟器复测（`Mate 90 Pro`，`127.0.0.1:5555`）：`healthfail` 的确认启动后，同一页面无需切页，记录卡片立即显示 `inactive → active` 与“服务已启动，健康检查未通过，业务恢复仍待核实。”；Preferences 中的记录同样正确。
- 这轮补测实际观察到的关键结果：
  - 可信列表：新指纹 `SHA256:V6YL…` 与原记录 `SHA256:Ljs19…` 不一致时给出警告且未自动更新；显式更新后命中；移除后 `entries=[]`。
  - `missing.service` → `service_status · 受限` + “服务不存在”；`unsupported.service` → “主机不支持 systemd 或未提供相应工具”；`nostart.service` → `CanStart=no`，故障处置提示“该服务不允许启动…”；`logs-denied` → `recent_logs · 受限` 权限不足；`healthfail` → 启动成功、HTTP 503 提示。
  - 监控采样时间 `8:07:06 → 8:10:16`（期间读到 `8:08:16 / 8:09:16 / 8:10:16`）；终端输入 `v1test` 回显；SFTP 出现 `welcome.txt`；回监控后新采样 `8:11:43`、`8:11:53`、`8:11:57`，页面显示“本次会话覆盖 5 分钟”。
- 既有自动化测试在本轮开始前已通过（6 组独立 ops 测试、Python 16 项、跨进程四场景）；`external-agent-linux.test.cjs` 需要真实 Linux 环境，未重跑。

## 限制与风险

- 本轮所有 SSH 主机仍是合成 Paramiko 夹具，不是真实 Linux/systemd；无真机、无 ARM64/签名 HAP。真实主机仍需队友或有环境时再验。
- SFTP 只验证了目录浏览和进入/返回，未做大文件上传/下载；V3 的 start 后断线、确认过期、取消等路径没有在修复后的新 UI 上重跑；V2 模型不可用/超时未重跑。
- 处置记录刷新修复只针对 `ForEach` 的键；只在 `healthfail` 终态场景上复测，未逐一覆盖其它终态/异常分支。
- `summary_check.txt` 为既有未跟踪文件，未改动；本批修复和文档已随 2026-12-24 的验证记录一并提交并推送。

## 后续事项

- 后续补验见 03：SFTP 上传/下载、未授权私钥等已补齐；V3 start 后断线等仍需真机/主机环境。
