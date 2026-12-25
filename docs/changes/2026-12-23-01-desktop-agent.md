# 完整 GUI 接入外部 Agent

- 日期：2026-12-23（Asia/Shanghai）
- 执行者：Codex
- 分支：feature/desktop-ui，直接继承外部 Agent 提交 10b2f5f，无 PR。

## 需求与目的

独立交付桌面、平板和紧凑窗口界面，接入已有 HTTP Agent。原主工作树中未提交的测试和文档保持不变。

## 具体操作

- 保留 [大屏 GUI](2026-12-22-05-desktop-ui.md) 中的页面、图标和设备配置。原记录序号 02 与业务分支重复，顺延为 05。同步 docs/project.md、docs/README.md、docs/api/external-agent.md 及 docs/validation/external-agent.md。
- entry/src/main/ets/pages/Index.ets、components 下 AssistantPanel、RecoveryPanel 与新增 ExternalAgentPanel 连接任务表单、授权确认、取消、证据和历史。自动流程复用恢复控制器，运行时限制导航。令牌仅用于当前任务。授权设为 115 秒，避免轻微时钟偏差超过后端 120 秒上限。
- ops/ExternalAgentEngine.ets 将终态证据检查移入独立方法，解决异步字段被 ArkTS 缩窄为 never 的编译错误。ops_agent/server.py 有界丢弃略超限的请求体，避免关闭连接时截断错误响应，仍只解析最多 32 KiB。

## 验证

- hvigorw.bat --mode module -p module=entry@default -p product=default assembleHap --no-daemon 成功。原有终端 READ_PASTEBOARD 警告保留，没有增加权限。
- node tests/ops/<名称>.test.cjs 分别运行 monitor、assistant、recovery、transport、trusted、external-agent，均通过。python -m unittest discover -s tests/agent -p 'test_*.py' 通过 16 项。初次出现 HTTP 413 响应截断，修复后使用 HttpTests.post 对 33000 字符合成负载重复 100 次均可读取 413 JSON。
- python tests/agent/run_cross_process.py --node /usr/bin/node --output build/agent-validation/http-composition.json 四场景通过，使用合成模型与 Native 夹具。
- hdc install -r、aa start、uitest 在 MatePad Pro 13 模拟器验证。合成 SSH 登录前核对夹具指纹。验证取消确认清除令牌、不可达任务标为 unverified。首次联测因两端时钟偏差拒绝授权，调整期限并重新构建安装后，环回 Agent 成功创建任务并接收两次 advance。SSH 夹具不允许 exec，界面记录 not_executed。测试端口转发已移除。
- git diff --check、git diff --cached --check、文档路径和新增文件清单检查通过。

## 限制与风险

本次未通过真机或真实模型对真实 systemd 服务执行恢复。任务取消后仍须复查已提交的启动。未复测紧凑窗口。

## 后续事项

用可控 Linux 测试单元验证设备端授权、启动、健康复查和断线流程。
