# 断线上传重连清理

- 日期：2026-12-25（Asia/Shanghai）
- 执行者：Codex
- 关联：当前工作区 c70fc0e，另验证候选 750af32 的隔离副本。无提交或 PR。

## 需求与目的

强制断线后旧 SSH 会话无法删除上传临时文件。重新认证后补清理，保留未发布目标保护。另提供大文件导出测试意见。

## 具体操作

- entry/src/main/cpp/sftp_transfer.cpp、sftp_transfer.h 记录独占创建成功、未确认发布且清理未完成的临时文件。重连按准确路径执行 lstat，检查普通文件和大小上限后删除，不扫描远端目录。发布结果不明确时不自动删除。
- 同目录 ssh_client.cpp、ssh_client.h 在 SSH 工作线程中按地址、端口、指纹及账号匹配，认证成功后、报告已连接前执行有界清理。
- tests/native/integration.py、ssh_client_test.cpp 增加真实环回中断、账号隔离、其他临时文件保护及重试。tests/ssh-gui/run_sftp.py 分开记录断线和重连时的残留，保留切后台即时清理断言。
- 更新 docs/project.md、docs/README.md 和 [测试说明](../validation/sftp-test-suite.md)，新增[大文件测试意见](../validation/sftp-large-export-advice.md)。

## 验证

- C++17 链接现有宿主 libssh2 1.11.1、OpenSSL 和 zlib。修复前新增重连测试复现残留。修复后运行 `.venv/bin/python tests/native/integration.py /tmp/hscp-reconnect` 和同命令替换为 `/tmp/hscp-candidate`，两套均通过 9/9。编译仍有既有 FILE deleter 属性警告。
- `python -m py_compile tests/native/integration.py tests/ssh-gui/run_sftp.py`、本批补丁空白检查通过。

## 限制与风险

记录仅在进程内保存，最多 64 条。无法确认创建、权限不足、超时、进程退出等仍可能残留。SFTP 路径检查与删除不原子，无法识别同路径同类型且大小相符的替换文件。未构建 HAP 或重跑平板 GUI，不改写历史测试结果。

## 后续事项

平板重跑 upload-interrupted、upload-background，按测试意见复测大文件导出。
