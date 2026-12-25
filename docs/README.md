# 项目文档

根目录 [AGENTS.md](../AGENTS.md) 是 agent 工作入口；根目录 README 按约定保留空白。

## 项目与验证

- [项目范围、开发环境、构建与使用](project.md)
- [综合测试报告：分支审计、模块联测与补充验收（截至 2026-12-25）](validation/full-test-report-2026-12-25.md)
- [平板 SFTP 大文件导出测试意见](validation/sftp-large-export-advice.md)
- [模板阶段基线检查（历史）](validation/project-check.md)
- [MVP 验证、复现步骤及设备验收](validation/mvp-validation.md)
- [双 ABI 原生依赖重建与安装检查](validation/native-dependencies.md)
- [x86_64 模拟器 SSH 功能验证](validation/emulator-ssh-validation.md)
- [SSH GUI 脚本运行与 uv 环境](validation/ssh-gui-testing.md)
- [SFTP 单文件传输验证](validation/sftp-validation.md)
- [本地 SFTP 自动化测试](validation/sftp-test-suite.md)
- [2026-12-22 分支测试与合并评估](validation/branch-merge-audit-2026-12-22.md)
- [SSH 终端与 Phone 验证](validation/terminal-phone-validation.md)
- [第三方依赖来源与许可证](../third_party/NOTICE.md)

## Agent 改动记录

按任务新增文件，按时间和同日序号排列；具体要求见根目录 AGENTS.md。

- [2026-11-02 / 01：实现 SSH 登录 MVP](changes/2026-11-02-01-ssh-mvp.md)
- [2026-11-02 / 02：排查预览器登录与修复重试输入](changes/2026-11-02-02-preview-and-retry.md)
- [2026-11-02 / 03：整理文档规范并准备仓库交付](changes/2026-11-02-03-documentation-layout.md)
- [2026-11-02 / 04：更新约束描述与指定分支交付](changes/2026-11-02-04-remote-handoff.md)
- [2026-11-03 / 01：增加 x86_64 模拟器构建](changes/2026-11-03-01-x86_64-emulator.md)
- [2026-11-03 / 02：在模拟器验证 SSH 连接功能](changes/2026-11-03-02-emulator-ssh-test.md)
- [2026-11-03 / 03：保留 SSH GUI 测试脚本并使用 uv](changes/2026-11-03-03-ssh-gui-uv.md)
- [2026-11-03 / 04：填写软件领域调研与需求构思文档](changes/2026-11-03-04-requirements-doc.md)
- [2026-11-04 / 01：指定桌面工作区](changes/2026-11-04-01-desktop-workspace.md)
- [2026-11-04 / 02：实现 SFTP 单文件传输](changes/2026-11-04-02-sftp-single-file.md)
- [2026-11-04 / 03：功能分支命名与 DevEco 检查](changes/2026-11-04-03-feature-branch-and-deveco-check.md)
- [2026-11-04 / 04：模拟器验证 SFTP 单文件往返](changes/2026-11-04-04-sftp-emulator-round-trip.md)
- [2026-11-04 / 05：SFTP 远程文件管理](changes/2026-11-04-05-sftp-file-manager.md)
- [2026-11-04 / 06：按团队需求更新需求构思文档](changes/2026-11-04-06-update-requirements-doc.md)
- [2026-11-05 / 01：SFTP 模拟器异常验收（进行中）](changes/2026-11-05-01-sftp-device-acceptance.md)
- [2026-11-05 / 02：Windows x86_64 模拟器验证 SSH 与 SFTP（第一批）](changes/2026-11-05-02-windows-x86-emulator-validation.md)
- [2026-11-05 / 03：按项目进展更新需求构思文档并排除 docx 产物入库](changes/2026-11-05-03-update-requirements-doc.md)
- [2026-11-10 / 01：SSH 公钥认证（第一批：Native 核心与接口）](changes/2026-11-10-01-ssh-key-auth-native.md)
- [2026-11-10 / 01：接入 SSH 终端和 Phone 输入](changes/2026-11-10-01-termark-phone.md)
- [2026-11-12 / 01：公钥认证设备端验证尝试与阻塞](changes/2026-11-12-01-emulator-key-auth-attempt.md)
- [2026-11-15 / 01：SSH 公钥认证（第二批：UI 与设备端实测）](changes/2026-11-15-01-ssh-key-auth-ui.md)
- [2026-12-03 / 01：验证 SSH 终端分支并修复测试服务](changes/2026-12-03-01-termark-phone-verification.md)
- [2026-12-04 / 01：整合 SSH、SFTP 和终端基线](changes/2026-12-04-01-core-branch-integration.md)
- [新改动记录模板](changes/TEMPLATE.md)

- [2026-11-11 / 01：SFTP 测试基础扩展](changes/2026-11-11-01-sftp-tests.md)

- [2026-11-11 / 02：完整执行本地 SFTP 测试](changes/2026-11-11-02-sftp-local-validation.md)

- [2026-12-22 / 04：更新远端并评估各分支合并条件](changes/2026-12-22-04-branch-merge-audit.md)

- [历史来源：全分支、SFTP 与 GUI 测试（2026-12-23）](validation/full-test-report-2026-12-23.md)
- [2026-12-23 / 02：最新完整 GUI 回归与完整测试报告](changes/2026-12-23-02-full-test-report.md)

- [历史来源：补充验收（2026-12-25）](validation/remaining-tests-2026-12-25.md)
- [2026-12-25 / 01：补齐剩余验收脚本与测试](changes/2026-12-25-01-remaining-acceptance-tests.md)

- [2026-12-25 / 02：整合两份测试报告与联测结论](changes/2026-12-25-02-consolidated-test-report.md)

- [2026-12-25 / 03：断线上传重连清理](changes/2026-12-25-03-sftp-reconnect-cleanup.md)

- [2026-12-25 / 04：SFTP 断线修复与大文件专项复测](changes/2026-12-25-04-sftp-fix-retest.md)

- [2026-12-25 / 05：整理测试报告与版本验证结论](changes/2026-12-25-05-test-report-summary.md)
