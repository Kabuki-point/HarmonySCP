# 前端接口交接与模型提示词核对

- 日期：2026-12-07（Asia/Shanghai）
- 执行者：Codex
- 关联：V3 本地提交 `0547a1f`；V1 `e5a26e5`、V2 `fd1035f`

## 需求与目的

前端界面由团队成员继续设计，实现交接所需的完整前后端接口文档；核对模型回答是否已有系统提示词，列明当前实际内容和未完成部分。

## 具体操作

- 新增 `docs/api/README.md`：分清 ArkUI、ArkTS、Native 和模型服务边界；列出现有组件 props/回调、监控 Store、工具传输、只读工具、模型调查、服务恢复、终端组件的公开接口、字段、状态和接入顺序。
- 新增 `docs/api/native.md`：覆盖 `libentry.so` 18 个、`libtermatlas.so` 4 个导出接口，说明参数限制、异步提交语义、原始输出、文件描述符所有权、时间单位、互斥、取消与预览边界。
- 新增 `docs/api/assistant-prompt.md`：记录 `AssistantEngine.investigate()` 当前的系统提示词；固定前缀从源码提取，五个工具 Schema 从实际 modelTools 对象生成。说明模型 HTTP 消息、证据回传、脱敏、调用上限和 V3 独立处置流程。
- 明确当前缺少统一 ViewModel、结构化错误/进程/日志接口、固定回答 Schema、引用强校验及 V3 模型结构化计划；不把建议当作已有实现。
- 在 `docs/README.md`、`docs/project.md` 增加团队交接入口。本批仅修改文档，不改变业务代码、提示词或三个已交付版本分支的提交。

## 验证

- 使用脚本逐一比对 Native 类型声明的 22 个导出函数均在接口文档中出现；检查业务公开方法、页面 props 与工具名称覆盖。
- 比对文档中的 system 固定前缀和五个工具 JSON Schema 与当前源码/运行时定义一致，文档中的 JSON 示例可解析；生成过程未发模型请求。
- `python3` 文档一致性脚本通过：22 个 Native 导出、公开业务方法、精确 system 前缀、JSON 示例、84 处本地链接/锚点、Markdown 围栏及根 README 零字节检查均通过。
- DevEco 自带 Node 加载当前 `modelTools`（NetworkKit 用无网络桩）并与文档 JSON 比较，五个工具 Schema 完全一致；`git diff --check` 通过。
- 纯文档变更，共 6 个文件，不重复 HAP 构建、SSH 集成或真实模型测试。

## 限制与风险

- 这是 `0547a1f` 的现状说明；后续接口/提示词修改需要同步更新文档。
- 系统提示词确实已发送，但内容较简短；回答格式、证据引用与真实模型质量尚未完成生产验收。V3 当前没有由模型生成结构化处置计划的工具。
- 不把现有 UI 内的私有编排当成已经导出的业务 SDK；团队若抽离连接、文件选择或记录适配器，需要同步类型与测试。

## 后续事项

团队按接口文档改版 UI；若新增结构化回答、进程/日志数据或 V3 proposal 契约，另行实现并补充回归。真实 Linux、设备与模型验收继续沿用 V1/V2/V3 既有清单。

## 2026-12-09：本地提交与 GitHub 交付

用户授权将当前成果全部提交到 GitHub。接口文档提交在 `feature/service-recovery-v3`，`feature/ssh-ops-delivery` 同步包含完整代码与文档；V1 `e5a26e5`、V2 `fd1035f` 保留各自独立版本范围。

提交前执行 `git fetch --prune origin`，确认远程主线仍为 `2c57bdc`，四条交付分支尚不存在。重新检查文档的 22 个 Native 接口、实际 system 前缀、五个工具 Schema、84 处本地链接/锚点、JSON 示例及 `git diff --check`，均通过。检查忽略规则，交付包、缓存、凭据和旧 stash 不纳入提交。

本次授权的普通推送范围为 `feature/ssh-monitor-v1`、`feature/readonly-ops-v2`、`feature/service-recovery-v3`、`feature/ssh-ops-delivery`，目标为仓库 `origin`；不变更主线。最终提交号和同步状态以各远程分支引用为准。本次仅提交文档及上传既有代码提交，没有重复构建或新增设备/模型验收结论。
