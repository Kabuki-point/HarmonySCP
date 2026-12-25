# 补充验收脚本

这些脚本补充最新完整 GUI 的验收，不修改生产实现。业务源必须指定为包含运维、可信列表和外部 Agent 的分支，例如 `feature/desktop-ui`；旧 SFTP 分支自身不包含这些功能。测试实际版本以报告的 commit 为准。

## OpenSSH 跨机器应用

`openssh_application.cpp` 调用产品实际 SshClient/SFTP/PTY/exec，**不是 Paramiko 文件探针**。`run_openssh.py` 默认仅生成计划；只有 `--execute` 才连接。必须使用已有 `known_hosts` 和本地专用密钥，不自动信任、不修改 authorized_keys、不传输私钥到远端或模拟器。连接异常输出 SKIP；业务断言失败输出 FAIL，非零退出。临时目录有独立 ownership marker，清理前校验归属。

使用已有宿主 libssh2 1.11.1/OpenSSL 构建（不能链接 HarmonyOS 静态库）：

```sh
python tests/acceptance/build_native.py --source /path/to/latest-source \
  --libssh2-source /path/to/libssh2-1.11.1 --libssh2-build /path/to/host-libssh2-build \
  --output /tmp/harmonyscp-openssh-test
python tests/acceptance/run_openssh.py --host TEST_HOST --user TEST_USER \
  --identity /path/to/existing-agent-key --client /tmp/harmonyscp-openssh-test \
  --output build/acceptance/openssh.json
# 审阅计划后，添加 --execute 执行；--large 额外包含 64 MiB，单次传输等待最多 180 秒。
```

覆盖可信指纹拒绝、公钥认证、目录管理、中文空格名、空文件/1 MiB 双向逐字节校验、独占同名保护、真实 monitor/disks/processes、有界工具限制、PTY 和断开。64 MiB 不在默认快速板端组中，通过 `--large` 明确开启，不能把未开启记为通过。连接管理的 OpenSSH 已认证后，读取该可信主机的公开 host key 摘要，为 Native 实际协商算法提供验证集合；Native 匹配后才读取认证私钥。

`run_linux_unit.py` 使用同样参数，默认仅计划；`--execute` 创建独立 **用户级** systemd 临时单元、HTTP 200/503，调用产品 Native health，并验证用户服务不能冒充系统服务恢复。它不提权、不安装 curl、不改权限。缺少 curl 时标 BLOCKED；用户单元生命周期是环境验证，不能称产品系统服务恢复成功。正向系统服务恢复和真实模型需要另行准备具备已有权限的隔离 system unit 与服务端模型配置；最新源码的 `tests/agent/run_linux_validation.py` 提供该类验证，但其 root/真实模型前提不满足时不得执行或报告通过。

`run_local_native.py --source /path/to/latest-source --client /tmp/harmonyscp-openssh-test --output build/acceptance/local-large.json` 只连接自动创建的本机夹具，独立验证空/1 MiB/64 MiB 的双向内容与同名保护，使用临时合成公钥，不读取板端身份。可用于区分板端性能预算和本地核心功能。

## 真实 NAPI

```sh
python tests/acceptance/prepare_device_tests.py --source /path/to/latest-source \
  --ref feature/desktop-ui --output build/acceptance/device-source \
  --bundle com.example.har_scp.acceptance
```

输出必须是新目录，读取 git archive，生产业务源码不变，仅改 bundleName，增加自定义 OpenHarmonyTestRunner 和 `NativeContract.test.ets`。按项目原 SDK 设置 OHPM/JBR/Node 后构建、安装该副本的 `entry@default` 与 `entry@ohosTest`，再执行：

```sh
hdc -t DEVICE shell aa test -b com.example.har_scp.acceptance -m entry_test \
  -s unittest OpenHarmonyTestRunner -s timeout 15000
```

`install_device.py` 可先校验两个 HAP 的 pack.info 均属于指定隔离 bundle，再用 --execute 安装；同时核对 HDC 的成功标志，拒绝“进程码 0 但安装失败”，失败后不继续契约测试。WSL 下会转换给 Windows HDC 的文件路径。

第一项必须 `nativeAvailable=true`，加载 preview mock 会失败；覆盖实际 NAPI 参数、未认证状态、SFTP/PTY/exec/恢复范围和幂等取消。设备运行与构建结果分别记录。

## GUI

环境变量：`HDC`、`HDC_TARGET`、`HARMONY_ACCEPTANCE_DIR`（忽略的运行目录）、`HARMONY_TEST_BUNDLE`（只允许隔离测试应用）、`HARMONY_SOURCE`（最新源码）。使用现有工具，不修改全局配置。先核实 `hdc fport ls`，拒绝覆盖占用端口。

- `services.py`：环回 SSH 25222 / Agent HTTP 25280，临时合成凭据 0600；SIGTERM 删除凭据。模拟器 rport 2255→25222、2256→25280。
- `gui_trusted.py`：登记、匹配、指纹变化、显式更新、移除，认证前不发送密码。
- `gui_agent_scenarios.py`：运行中取消、真实 115 秒到期、SSH 断线后历史不重放；用当前任务表单解锁和令牌清空判断结束，不能匹配旧历史提前通过。全程合成模型，没有模型费用或真实 systemd start。
- `gui_compact.py`：Phone 紧凑布局登录、监控首次/重开、SFTP、PTY、Agent 授权核对/取消、断开。
- `gui_sftp_matrix.py --tests-root /path/to/repo --data RUN_DIR`：调用已有完整 SFTP 12 场景（包括系统 Picker/哈希、取消、后台/断线、64 MiB、无子系统），适配最新宽布局及中文系统文案。先在独立 DATA 用既有 `tests/ssh-gui/ssh_server.py` 启动夹具并指定 `SSH_GUI_HOST_PORT=25322`，rport 2265→25322。保存样本是上传场景前提，前提失败应先修正驱动/记录 BLOCKED，不能把后续 KeyError 当产品缺陷。

不要并发操作同一设备的 UITest；主机内存不足时 Phone/Tablet 串行测试。GUI 布局只在内存读取，不落盘或打印凭据。测试后仅卸载隔离 bundle、移除本轮精确转发、停止本轮夹具、检查凭据已删除；不清空原应用数据。仅清理本轮 `hscp-<运行目录名>-*` 导出文件，不能删除用户其他文件。

## 离线回归和汇总

```sh
python tests/acceptance/test_acceptance.py
python tests/acceptance/summarize.py build/acceptance/openssh.json \
  --output build/acceptance/summary.json
```

离线回归验证 plan 不联网、严格主机身份失败/超时安全跳过、不输出原始异常。汇总保留 PASS/FAIL/BLOCKED/SKIP/NOT_RUN；有失败退出 1，只有缺项退出 2，不把跳过当全绿。原始失败与修正驱动后的重跑结果分别保留。

## 断线修复与大文件专项复测

`prepare_sftp_retest.py` 为指定 GUI 提交生成新目录，将 `--fix-source` 工作树中已审阅的断线清理补丁覆盖到隔离副本。它校验补丁形状，遇到不同实现应停止并人工适配，不能视为通用分支合并工具。`--export-diagnostics` 额外注入 `SftpExportProbe.ets.inc`，只在隔离包记录阶段、数字错误码、合成文件名、缓存及实际返回文件的字节数/SHA256；不记录完整 URI 或凭据。生成的 manifest 记录基线 SHA 和五个关键源文件哈希。诊断版增加异步哈希读回，不能冒充未插桩生产包的运行结果。

```sh
python tests/acceptance/prepare_sftp_retest.py --source /path/to/full-gui \
  --fix-source /path/to/cleanup-fix --ref 750af32 \
  --output build/acceptance/sftp-retest --bundle com.example.har_scp.retest \
  --export-diagnostics
# 使用项目现有 SDK 构建、核对 pack.info 后，仅安装隔离应用。
HARMONY_EXPORT_DIAGNOSTICS=1 python tests/acceptance/gui_sftp_matrix.py \
  --tests-root /path/to/repo --data RUN_DIR --bundle com.example.har_scp.retest \
  --port UNUSED_DEVICE_PORT --cases save-picker upload-interrupted upload-background large-only
```

诊断判断使用本轮进程和最新导出序号。`export_diagnostics.py` 持续收集缓冲区日志，防止选择器交互过久丢失缓存摘要；缺少摘要仍判失败，不以旧文件或保存提示替代。`ui_text.py` 对文件名输入回读核实，发生 UITest 丢字时清空并分块重试，三次不一致则失败；不能打印输入内容。核对选择器实际返回文件名、关闭后大小和 SHA256，再将 64 MiB 文件上传并与服务端源文件比较。预设路径缺失单独记录，不直接认定内容损坏。

离线回归：`python -m unittest discover -s tests/acceptance -p 'test_*.py'`。其中包括诊断分类、日志覆盖及文件名丢字重试。测试后按运行记录清理本轮隔离应用、映射和合成导出文件。
