# SFTP 断线修复与大文件专项复测

- 日期：2026-12-25（Asia/Shanghai）
- 执行者：Codex
- 需求：重测断线修复，按大文件测试意见补充证据；相关测试通过后仅提交本地 Git。
- 当前分支基线：`feature/sftp-file-manager @ c70fc0e`；完整 GUI 基线：`750af325919672a1aec7631f9e99e399a55fb0e6`。

## 修改目的与文件

保留工作区已有断线清理补丁及测试，增加可复现的隔离 GUI 验证。`tests/acceptance/prepare_sftp_retest.py` 校验补丁形状并覆盖到 GUI 快照；`SftpExportProbe.ets.inc` 仅在测试副本中注入异步缓存/实际返回文件摘要和阶段日志。`export_diagnostics.py` 区分缓存、选择器、SDK 阶段、文件名、大小、哈希，并持续采集避免日志覆盖；`ui_text.py` 对文件名回读及分块重试，修正 UITest 丢字导致的误判。`gui_sftp_matrix.py` 增加 large-only 及上述诊断接入。补充离线回归和使用说明。

生产代码改动为此前已存在的四个 C++ 断线清理文件，本轮未改写其内容；所有 7 个起始输入哈希核对一致。生产 GUI 工作树未改动，诊断代码不写入生产 SftpPanel。现有未提交测试和报告一并整理，SDK 锁文件、崩溃转储和构建产物不纳入提交。

## 已执行验证

- 当前分支+修复：C++17 构建后 `.venv/bin/python tests/native/integration.py /tmp/harmony-sftp-retest-20261225/current-native`，9/9 PASS。
- GUI 基线+同一修复：增强 Native 9/9 PASS；GUI 基线原有 Native 完整回归 17/17 PASS。宿主 libssh2 1.11.1/OpenSSL/zlib；仅既有 FILE deleter 属性警告。
- 隔离诊断 HAP assembleHap PASS（增加摘要后的构建 8.441 秒），pack.info 和安装成功标志核对后在平板模拟器运行。构建成功与以下运行结果分别记录。
- `save-picker` PASS（1 MiB、中文空格名、取消再保存）；`upload-interrupted` PASS（断线后 1 个临时文件，同身份重连后 0，重试 PASS）；`upload-background` PASS（即时与重连后均 0，重试 PASS）。
- 测试准备脚本生成的 5 个关键文件与实测快照逐字节相同。

## 失败分析与证据

此前预设缓存路径无法从 HDC 读取，不构成缓存损坏证据；诊断包改用 SDK 读取应用实际缓存。64 MiB 初次日志已证明缓存和导出大小/哈希相同，但自动化输入丢字导致实际文件名不同。增加输入回读后名称正确；随后发现长交互导致环形日志丢失缓存摘要，增加持续采集。重跑已有文件时系统要求覆盖，驱动仅对本轮预期合成文件确认替换。已保留初轮及文件名失败的原始记录，后续驱动失败见本记录，均不能算通过。

原始日志、合成测试数据、manifest 和构建快照位于忽略目录 `build/sftp-retest-20261225/`；本机运行日志另在 `/tmp/harmony-sftp-retest-20261225/`。不提交临时凭据。

## 限制与风险

GUI 使用 750af32 加断线修复及导出诊断的组合快照，不能宣称原始 750af32 已自动包含修复；异步摘要增加额外读取与时序。断线清理仍受进程生命周期、64 条上限、权限/超时及路径替换竞态限制。手机和板端实测继续按用户要求暂停；既有监控首次刷新问题不在本轮修复范围。未推送、未创建 PR。

## 后续事项

64 MiB large-only PASS（209.6 秒），缓存/实际导出/回传内容一致；最终复制 81 ms、关闭 1 ms。acceptance 离线 17/17、GUI runner 2/2、compileall 与相关空白/链接检查通过。综合报告和大文件意见已追加本次结果。按用户授权提交本地 Git，保留锁文件、设备测试和转储等原有未提交内容；不推送。合并前仍需处理综合报告中其他未关闭项。

## 收尾

本轮隔离包卸载成功，精确映射移除后为 Empty；四个已确认归属本轮的导出样本均删除。夹具收到 SIGTERM 后临时凭据已删除，25422 已关闭；确认 MatePad 身份后停止本轮模拟器。原正式应用、其他样本及 GUI worktree 保留不变。收尾核验记录在忽略的 results/final-verification.json。

本地功能、测试与报告提交：`cf7f293`（`feature/sftp-file-manager`）；54 个文件。提交后确认暂存区为空，剩余未提交项仅为此前锁文件、设备测试修改及崩溃转储；GUI worktree 仍干净。未推送。
