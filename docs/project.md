# HarmonySCP 项目进度

更新时间：2026-12-23（Asia/Shanghai）。此文件记录项目背景与实际状态；agent 工作约束见根目录 [AGENTS.md](../AGENTS.md)。

## 桌面与平板前端

在 feature/desktop-ui 中，窗口宽度达到 840 vp 后显示侧边导航，登录后默认进入主机监控。达到 1100 vp 后，连接表单与指纹核对并列，SFTP 文件详情常驻右侧。窄窗口沿用紧凑布局。终端、文件和监控仍共享当前 SSH 会话。

桌面与紧凑界面均可从「运维助手」打开「外部 Agent 调查与恢复」。本版接入已有的独立 HTTP 服务，本地终端启动第三方工具的构想未实现。紧凑界面仍保留原有只读模型问答。

## 当前版本

已在原 DevEco Native C++ 模板上实现 SSH 登录、SFTP 单文件传输、远程文件管理和交互式 SSH 终端。

- ArkUI 中文连接页：IP、端口、用户名、密码、状态与错误提示。
- Native 后台线程完成 TCP、SSH 握手、SHA256 主机指纹获取，以及密码或私钥认证。
- 每次连接均需人工核对并确认指纹，确认前不发送认证凭据；不自动信任指纹。
- 支持取消、主动断开、失败重连、服务端 TCP 关闭检测；切后台断开。
- 密码不持久化、不写日志；认证后清除页面密码并覆盖 Native 密码缓冲区。
- TCP/握手/认证分别最多 15 秒；指纹确认最多 120 秒。
- 支持 ARM64 真机与 x86_64 模拟器构建及 IPv4/IPv6 字面地址。
- SFTP 单文件上传和下载复用已认证的 SSH 会话，支持进度与取消。上传拒绝覆盖同名远端文件，下载完成后可通过系统选择器导出。
- 上传中断后，同一应用进程会在相同地址、端口、主机指纹和账号重新认证后尝试清理已确认创建的临时文件。最多保留最近 64 条记录，退出进程后丢失。无法确认归属、发布状态不明或没有删除权限时，仍可能需要手动核对。
- 登录后显示服务器登录目录。可以进入文件夹、返回上一级、刷新或输入目录路径，也可从列表下载文件、上传到当前目录、新建文件夹、重命名和确认删除单个文件或空目录。
- 交互式 SSH 终端沿用已认证会话。终端与 SFTP 分时使用，返回文件页后可继续使用当前连接。
- 当前范围不包括域名、SCP、批量传输、递归删除、断点续传与连接收藏。

## SSH 运维助手分版

当前功能基线包含 **V3 · 故障处置（含 V1 / V2）**。原分版分支保留历史；本轮在 `feature/external-ops-agent` 交付，远程 main 是否已包含功能以 Git 引用为准，不能只依文档中的历史合并记录判断。

前端团队接手请先读 [业务与组件接口](api/README.md)、[Native 全部接口](api/native.md) 和 [模型提示词与调用契约](api/assistant-prompt.md)。文档按 `0547a1f` 的实际代码核对，标明现有能力和未实现的契约，不依赖当前页面视觉布局。

本轮增加 V1 SSH 实时监控、V2 只读运维助手及 V3 指定服务恢复的实现。主机只需 Linux SSH；沿用核对过指纹的当前会话和账号权限，不配置采集器或监控服务。只有 AI 问答需要本次页面的模型服务配置。V2 为首个 Agent 发布候选。

登录后打开“主机监控”，面板可见时采样；返回终端/文件或断线后停止，曲线只含实际会话采样。V2 的“检查主机”“高占用进程”“检查服务”和近期日志可离线于模型使用。V3 先指定允许恢复的 `.service`，核对建议后确认一次启动，再看状态及可选 HTTP 健康检查；断线后只复查。

实现、版本边界、自动验证和未完成的 Linux/设备验收见 [SSH 运维助手分版](validation/ssh-ops-delivery.md)。2026-12-17 在 x86_64 / API 26 模拟器上用 Paramiko 夹具完成的运维助手验收见 [模拟器验收记录](validation/ssh-ops-delivery-emulator.md)；该记录只代表夹具上的模拟器验证，不能替代真实 Linux、真实模型和 ARM64 真机的发布验收。

## 可信服务器注册列表

指纹确认卡片提供“加入可信服务器列表”，可填写可选别名；空闲页的“可信服务器”面板可展开查看并移除条目。条目只保存别名、地址、端口、SHA256 指纹摘要和最近确认时间，保存在 Preferences `trusted_servers` 中，不保存用户名、密码或私钥。

每次连接仍核对当前会话指纹：命中且一致时提示“已匹配可信服务器”，仍需点击确认登录；命中但不一致时显示警告且不会自动更新条目，只有用户再次核对后点击更新才会覆盖；移除后回到普通确认流程。数据模型的规范化、匹配、损坏数据丢弃与凭据字段过滤由 `entry/src/main/ets/trusted/TrustedRegistry.ets` 负责，可用 `tests/ops/trusted.test.cjs` 验证。模拟器上的登记、命中、不一致警告、显式更新和移除实测见 [可信服务器注册列表模拟器验收](validation/trusted-servers.md)。

## 外部 Agent 自动处置（基础功能 3 业务交付）

独立 Python HTTP 服务 `ops_agent` 已实现有范围的用户授权任务：先读取当前指标/指定服务状态，模型选择额外调查及一次恢复，手机复用原 SSH 监控与 RecoveryController 执行，随后自动复查服务和配置的 HTTP 健康检查。仅允许当前连接/指纹对应的一个 `.service`，最多一次 start，授权最长 120 秒，不提权、不执行任意 shell、不重放中断操作。模型 key 只在服务端，手机不发送 SSH 凭据；授权和执行记录先 flush 再推进。

登录后进入「运维助手 → 外部 Agent 调查与恢复」，填写受信任的 HTTPS 服务地址（以 /v1 结尾）、本次 Agent 访问令牌、服务、可选健康地址和问题。点击「核对授权范围」，逐项核对后再「确认并授权一次」。界面授权 115 秒，为服务端 120 秒硬上限预留时钟偏差。不要输入 SSH 密码或模型密钥。执行期间可取消任务或断开连接。取消和中断不会撤销已经提交的操作，请在「服务恢复」从处置记录仅复查状态。任务历史按主机和指纹筛选。详见 [完整 UI/业务接口](api/external-agent.md)。

5 组既有测试、新增业务测试、16 项 Python 服务测试及四场景跨进程 HTTP 联测通过。真实 DeepSeek + Native 夹具样例 3 次模型调用闭环通过；用户追加授权后，子 agent 又在真实 Linux/systemd 测试服务上完成真实模型 2 次调用、授权 start=1、自动复查 active/200，以及已 active 不重复启动和 503 不报业务恢复，测试单元/端口/临时目录已清理。真实主机测试使用产品命令生成器与 OpenSSH 适配，仍不是设备/libssh2 NAPI/UI 验收。部署、接口及复现见 [外部 Agent 部署与验证](validation/external-agent.md)。可选安全告警后续另做。

## 环境与构建

DevEco Studio 26.0.0.865，目标 API 26，最低 API 24，Stage / Phone、Tablet、2in1，C++17，BiSheng，arm64-v8a / x86_64。

在 DevEco 打开本目录，同步 OHPM 依赖后构建 entry。CLI 示例（macOS 默认安装位置）：

```sh
export DEVECO_SDK_HOME=/Applications/DevEco-Studio.app/Contents/sdk
export JAVA_HOME=/Applications/DevEco-Studio.app/Contents/jbr/Contents/Home
export PATH=/Applications/DevEco-Studio.app/Contents/tools/node/bin:/Applications/DevEco-Studio.app/Contents/tools/ohpm/bin:$PATH
ohpm install
/Applications/DevEco-Studio.app/Contents/tools/hvigor/bin/hvigorw --mode module -p module=entry@default -p product=default assembleHap --no-daemon
```

输出 `entry/build/default/outputs/default/entry-default-unsigned.hap`。个人签名在 DevEco 本机配置，不入库。

Python 测试统一使用 uv 管理的本地 `.venv`，依赖版本记录在根目录 `requirements.txt`：

```sh
uv --cache-dir .uv-cache venv --python 3.12 --no-python-downloads .venv
uv --cache-dir .uv-cache pip sync requirements.txt
```

`tests/native/` 为纯 Native 核心集成测试；`tests/ssh-gui/` 为实际模拟器页面与 SSH 服务测试。HDC 配置、运行和清理步骤见 [SSH GUI 与 uv 说明](validation/ssh-gui-testing.md)。虚拟环境、uv 本地管理文件、缓存和测试运行产物不入库。

## 使用

预览器仅展示界面，不能连接 SSH；请在顶部运行目标选择 ARM64 真机或 x86_64 / ARM64 模拟器。双 ABI 依赖重建与安装检查见 [原生构建说明](validation/native-dependencies.md)。设备排错可在 HiLog 按 tag `HarmonySCP` 筛选状态与错误码。

1. 用满足 API 24 的 ARM64 手机或 ARM64 / x86_64 模拟器运行；服务器需启用所选的 SSH 认证方式。
2. 输入设备可达的服务器 IP、端口和用户名，填写密码或选择私钥。加密私钥还需输入口令。模拟器的 127.0.0.1 指向模拟器自身。
3. 点击连接，等待出现指纹卡片（小屏幕向下滚动）。
4. 从可信渠道取得服务器指纹，例如管理员在服务器执行 `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub -E sha256`。服务器可能协商其他类型主机密钥，应核对实际对应的密钥。
5. 指纹一致才确认登录；不一致则拒绝。成功后显示“已安全连接”，可主动断开。

SFTP 服务器需启用 `sftp` 子系统。 登录后在「SFTP 远程文件」选择文件夹，点击「打开文件夹」，或在路径栏输入远端目录。选择文件后可点击「下载文件」，下载完成后用「保存下载文件」导出。上传时先选本地文件，再点击「上传到当前目录」。如果系统选择器触发切后台，可重连后继续上传已选文件，或在断开时导出已完成的下载。选中普通文件或文件夹后可以重命名或确认删除，服务器会拒绝删除非空文件夹。

登录后点击“打开终端”。在可见输入框完成组字后，通过“发送”或输入法回车提交。功能键栏可直接发送 Ctrl+C、Tab、Esc 和方向键。用系统“粘贴”按钮授权后可将纯文本发送到终端，长按终端输出可选择并复制。返回文件页会关闭 PTY。切到后台会断开整个 SSH 会话。

## 验证与后续

- 私钥认证与终端分别在 x86_64 模拟器上验证过，见 [私钥认证记录](changes/2026-11-15-01-ssh-key-auth-ui.md) 和 [终端验证](validation/terminal-phone-validation.md)。

- 2026-11-04 双 ABI HAP 构建与 macOS 本机 SFTP 集成测试通过。同日在 Mate 90 Pro ARM64 模拟器上连接 Mac OpenSSH，完成单文件下载、系统 Picker 保存和上传，两个方向的 SHA-256 均一致。真机与设备端异常场景待验证。详见 [SFTP 验证](validation/sftp-validation.md)。

- `assembleHap` 已实际通过，HAP 包含 ARM64 libentry.so 与 libc++_shared.so。
- 2026-11-03 agent 构建双 ABI HAP 通过，包内 ARM64 / x86_64 的 libentry.so 与 libc++_shared.so 架构均正确；x86_64 模拟器安装、启动及进程存活检查通过，详见 [构建记录](changes/2026-11-03-01-x86_64-emulator.md)。
- 同日 agent 在 x86_64 / API 26 模拟器上通过实际 UI 完成 7 个 SSH 场景：密码登录及主动断开、拒绝指纹、错误密码、服务端关闭、握手取消、不可用端口、切后台断开与回前台。服务端为 WSL 临时 Paramiko 环回服务，使用合成账号；断线提示存在延迟，ARM64 真机、系统 OpenSSH 与完整设备验收仍未完成，详见 [模拟器验证](validation/emulator-ssh-validation.md)。
- 原生连接核心在 macOS + 同版本 libssh2 1.11.1（本机构建、OpenSSL 3 后端）通过 6 个真实本机 SSH 集成场景。
- agent 未执行设备端 Hypium 测试；本机测试不等同于验证打包的 ARM64 二进制。
- 2026-11-02 用户反馈“我验证了没问题”。设备型号、镜像版本和逐项测试结果未提供，未据此将完整设备验收清单标为通过。
- 依赖来源、校验值、版本限制见 [第三方依赖记录](../third_party/NOTICE.md)。参考工程的 OpenSSL 预编译依赖构建来源与补丁不完整，发布前需替换为可复现构建、完成安全审核和设备验证。
- 设备验收清单与测试复现见 [MVP 验证记录](validation/mvp-validation.md)。

团队仓库：https://github.com/Kabuki-point/HarmonySCP 。提交与同步状态以 Git 为准。
