# 可信服务器注册列表模拟器验收（2026-12-22）

2026-12-22（Asia/Shanghai）。在 x86_64 / API 26 的 Mate 90 Pro 模拟器上，用最小 Paramiko SSH 服务验证可信服务器注册列表的登记、命中、指纹不一致、显式更新、移除与恢复普通确认流程。该验证只覆盖指纹确认与登记界面（未验证 SFTP、真实服务器和真机）。实现见 [改动记录](../changes/2026-12-22-01-trusted-server-registry.md)。

## 环境

- HAP：`entry/build/default/outputs/default/entry-default-unsigned.hap`，13,440,493 字节，包含可信服务器列表实现；`hdc install` 成功。
- 设备：`Mate 90 Pro` 模拟器，`hdc list targets` 为 `127.0.0.1:5555`。
- 测试 SSH 服务：`build/trust-test/ssh_server.py`（忽略目录，不提交），Paramiko 5.1.0，监听宿主机 `127.0.0.1:23222`，仅做主机密钥交换与密码认证，不提供 SFTP 子系统。
- 端口链路：应用连接模拟器 `127.0.0.1:2222`，通过 `hdc rport tcp:2222 tcp:23222` 转到宿主机 `23222`。
- 主机密钥：先用 `host_key1`（指纹 `SHA256:PTYr72thlnxKE3GzAo/aUeLbzl88yzAtKT8XEAPpjkY`），随后切换为 `host_key2`（指纹 `SHA256:1Wt6XP3oG9lEPFtshHj3+xuiIHAFYgV5FE8yMI+iNws`）。两者都是本机生成的测试密钥，不是真实服务器密钥。
- 凭据：Paramiko 服务只接受本机为本次验证生成的合成账号与密码，未写入文档或仓库。

## 实际执行与结果

1. **首次连接进入指纹确认**：连接 `127.0.0.1:2222` 后页面显示“确认服务器指纹”、说明文字、`SHA256:PTYr…`、别名输入框和“加入可信服务器列表”按钮。说明：首次使用、未命中可信条目。
2. **登记可信服务器**：别名输入 `lab-1`，点击“加入可信服务器列表”。页面变为“已匹配可信服务器：lab-1。仍请确认本次指纹未发生变化。”，并显示“已加入可信服务器列表，下次连接且指纹一致时会标注可信来源”；`加入可信服务器列表` 按钮消失，“更新可信别名”仅在别名非空时显示。
3. **持久化与列表管理**：点击“拒绝并断开”回到空闲页，出现“可信服务器（1）”和“管理”。点“管理”展开，显示 `lab-1`、`127.0.0.1:2222`、`SHA256:PTYr…`、“最近确认：12/22/2026, 1:51:17 PM”和“移除”按钮。应用 Preferences 文件 `trusted_servers` 的 `entries`（`/data/app/el2/100/base/com.example.har_scp/haps/entry/preferences/trusted_servers`）确认只有 alias、host、port、fingerprint、confirmedAt 字段，**没有用户名、密码或私钥字段**。
4. **再次连接命中一致**：重新填写密码并连接后，再次显示“已匹配可信服务器：lab-1。仍请确认本次指纹未发生变化。”，确认命中来自持久化条目。此时点击“指纹一致，确认并登录”，页面进入已连接状态（出现“断开连接”“打开终端”“主机监控”“问运维助手”），登录未被阻塞。该最小测试服务没有 SFTP 子系统，不在此次验证范围内。
5. **指纹不一致但不自动更新**：停止 `host_key1` 服务、以 `host_key2` 重启（只保留新进程，旧进程已确认结束），断开并重连。页面显示“警告：当前指纹与可信记录不一致。可信记录不会被自动更新，请重新通过可信渠道核对后再确认。”，并给出当前 `SHA256:1Wt6…`；“指纹已核对，更新可信记录”按钮代替“加入可信服务器列表”。此时读取 Preferences 文件仍为旧指纹 `SHA256:PTYr…`，证明未静默更新。
6. **显式更新后匹配**：点击“指纹已核对，更新可信记录”，页面变回“已匹配可信服务器：lab-1。…”，并显示“已加入可信服务器列表，下次连接且指纹一致时会标注可信来源”；Preferences 文件条目中指纹变为 `SHA256:1Wt6…`、`confirmedAt` 更新，`host`、`port`、`alias` 保持不变。
7. **移除并恢复普通确认**：断开连接，点“管理”展开 → “移除”，页面显示“可信服务器（0）”“暂无可信服务器。请在指纹确认卡片中核对后加入。”“已从可信服务器列表移除”，Preferences `entries` 变为 `[]`。再次重连时页面恢复为普通提示“请向服务器管理员核对下方 SHA256 指纹。每次连接都需要确认。”，并重新出现“加入可信服务器列表”按钮。

## 同时执行的其他检查

- `tests/ops/trusted.test.cjs`：PASS（匹配/不一致、主机规范化、端口主键、替换保留别名、空别名回退、非法输入、别名截断、移除幂等、损坏 JSON/重复条目、无凭据字段）。
- `tests/ops/monitor.test.cjs`、`transport.test.cjs`、`assistant.test.cjs`、`recovery.test.cjs`：PASS。
- `hvigorw --mode module -p module=entry@default -p product=default assembleHap --no-daemon`：BUILD SUCCESSFUL，未签名 HAP 13,440,493 字节。

## 未验证与限制

- 未测试“更新可信别名”的实际 UI 点击路径（登记时设置了 lab-1，未再为已存在条目改别名）；该路径与登记共用 `saveTrustedServer`，仅做单元测试层面的 upsert 覆盖。
- 未做 IPv6 地址、多个条目的排序/滚动、达到条目上限后的表现和真实设备上的行为验证。
- 本测试服务只做密钥交换和密码认证，没有 SFTP 子系统，没有验证其他 SSH 功能；真实 Linux 服务器、ARM64 真机和签名 HAP 仍未验证。
- 可信列表在 ArkTS 层比较当前会话指纹与登记的 SHA256 字符串；Native 的“确认前不发送凭据、认证时再次校验指纹”流程未改动。

## 复现要点

```sh
# 1) 构建并安装
hvigorw --mode module -p module=entry@default -p product=default assembleHap --no-daemon
hdc -t 127.0.0.1:5555 install entry/build/default/outputs/default/entry-default-unsigned.hap

# 2) 启动本地测试 SSH 服务（分别在更换主机密钥时重启）
build/venv/Scripts/python.exe build/trust-test/ssh_server.py host_key1
hdc -t 127.0.0.1:5555 rport tcp:2222 tcp:23222

# 3) 在 app 中连接 127.0.0.1:2222，填写合成凭据；按上文 1–7 操作。
# 查看持久化的可信条目：
hdc -t 127.0.0.1:5555 shell cat /data/app/el2/100/base/com.example.har_scp/haps/entry/preferences/trusted_servers
```

测试脚本 `build/trust-test/` 位于忽略目录，不属于仓库交付物。测试完成后已停止测试 SSH 服务并关闭模拟器。
