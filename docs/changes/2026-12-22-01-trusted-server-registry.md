# 实现可信服务器注册列表

- 日期：2026-12-22（Asia/Shanghai）
- 执行者：DSH agent（lead）
- 关联：需求 `demand.md` 细节要求 2；分支 `feature/ssh-ops-verification`（本地提交，未推送）

## 需求与目的

实现“可信服务器注册列表”：用户核对主机指纹后可以登记服务器，后续连接时命中条目且指纹一致则标注可信来源，指纹变化时给出风险提示且不静默更新；条目只保存地址、端口、指纹摘要等非敏感身份数据，不保存任何认证凭据。

## 具体操作

- 新增 `entry/src/main/ets/trusted/TrustedRegistry.ets`：纯逻辑模块。
  - `TrustedServer` 字段：`alias`、`host`、`port`、`fingerprint`、`confirmedAt`。
  - `normalizeHost`（trim + 小写）、`validTrustedTarget`、`validTrustedFingerprint`（要求 `SHA256:` 前缀）、`trustedKey`。
  - `findTrusted` / `matchTrusted`（`none` / `match` / `mismatch`，以 `host:port` 为逻辑主键）。
  - `withTrustedEntry`（新增或替换，空别名回退 `host:port`，替换时保留旧别名，别名上限 64，条目上限 50）、`withoutTrustedEntry`。
  - `parseTrustedServers`（容忍损坏 JSON，丢弃非法与重复条目，只保留白名单字段，即使存储里有 password/privateKey 等字段也不会带入）；`serializeTrustedServers`。
- 新增 `entry/src/main/ets/trusted/TrustedStore.ets`：基于 Preferences（名称 `trusted_servers`、键 `entries`）的读写。
  - `loadTrustedServers`、`saveTrustedServer`、`removeTrustedServer`，写入采用读-改-写并 `flush()`，读取或写入失败返回空列表 / `false`，不阻塞连接流程。
- 修改 `entry/src/main/ets/pages/Index.ets`：
  - 指纹确认卡片按匹配结果展示不同文案：命中一致显示“已匹配可信服务器：别名。仍请确认本次指纹未发生变化。”；不一致显示“警告：当前指纹与可信记录不一致。可信记录不会被自动更新…”；未命中维持原提示。
  - 指纹卡片新增可选别名输入框与“加入可信服务器列表”按钮；已命中时如有新别名可“更新可信别名”；不一致时仅在用户点击“指纹已核对，更新可信记录”后覆盖；用户也可选择拒绝并断开。
  - 空闲页新增“可信服务器（N）”面板，点击“管理/收起”展开条目，逐条显示别名、地址端口、指纹和最近确认时间，并提供“移除”按钮（明确二次操作，移除后恢复普通确认流程）。
  - 连接流程仍保持“每次确认、确认前不发送凭据”，Native 侧指纹校验不变，可信列表只影响展示与运营便利，不改变认证安全边界。
- 新增 `tests/ops/trusted.test.cjs`：覆盖匹配/不一致、主机规范化、端口参与主键、替换保留别名、空别名回退、非法输入不破坏列表、别名截断、移除幂等、损坏 JSON/重复条目处理、无凭据字段固化为对象键。

## 验证

- `tests/ops/trusted.test.cjs`（DevEco 自带 Node + `HARMONYSCP_TYPESCRIPT`）：PASS。
- `tests/ops/monitor.test.cjs`、`transport.test.cjs`、`assistant.test.cjs`、`recovery.test.cjs` 回归：PASS。
- `hvigorw --mode module -p module=entry@default -p product=default assembleHap --no-daemon`：BUILD SUCCESSFUL（27 s 731 ms），产出的未签名 HAP 大小为 13,440,493 字节。
- 编译告警：既有终端剪贴板权限提示与未签名提示；新增代码无新增告警（`TrustedStore.ets` 的 `get` 告警已通过 try/catch 处理）。
- 模拟器实测（2026-12-22，x86_64 / API 26 `Mate 90 Pro`，最小 Paramiko 测试 SSH 服务）：首次连接显示普通指纹确认；填写别名 `lab-1` 并点“加入可信服务器列表”后显示“已匹配可信服务器：lab-1”；断开后展开“管理”可看到别名、`127.0.0.1:2222`、指纹和最近确认时间；重新连接命中一致，确认并登录后成功进入已连接状态。
- 模拟器实测（续）：更换测试服务主机密钥并重连后显示“当前指纹与可信记录不一致”警告，读取 Preferences 确认旧指纹未被自动更新；点击“指纹已核对，更新可信记录”后指纹更新并重新显示“已匹配可信服务器：lab-1”；移除条目后计数为 0、Preferences `entries` 为 `[]`，重连恢复普通指纹确认提示和“加入可信服务器列表”按钮。完整步骤和证据见 [可信服务器注册列表模拟器验收](../validation/trusted-servers.md)。

## 限制与风险

- 可信列表的指纹匹配是在 ArkTS 侧对当前会话指纹字符串做相等比较；Native 侧原有“确认前不发送凭据 + 指纹再校验”流程未变。
- 列出框的条件渲染跟随现有连接页状态刷新（200 ms 轮询），但登记/移除/别名更新在面板内异步执行；未做跨设备同步。
- 未实测“更新可信别名”的 UI 点击路径；IPv6、多条目、达到上限等场景也未在模拟器上覆盖。本次测试 SSH 服务只做密钥交换和密码认证、不提供 SFTP 子系统，真实 Linux 服务器、ARM64 真机和签名 HAP 仍未验证。
- 测试时 `hvigor clean` 清除了原有被忽略的 `build/ops-emulator` 与 `build/sshtest` 测试资产；本轮重新建立的 `build/trust-test`、`build/venv` 仍在忽略目录，不随提交入库。

## 后续事项

- 视时间补测“更新可信别名”、IPv6 与真实服务器；后续按需推送 `feature/ssh-ops-verification`。
