# 整合 SSH、SFTP 和终端基线

- 日期：2026-12-04（Asia/Shanghai）
- 执行者：Codex
- 关联：原主线 `8ed909c`、私钥认证 `221b6d6`、终端 `83175ae`、本地合并 `1bc6e78`

## 需求与目的

在继续开发前核对本地与远程分支，将已验证的基础功能集中到一条基线上。

## 具体操作

- 抓取远程更新，确认单文件传输和 SFTP 文件管理已是私钥认证分支的祖先。先合并私钥认证分支，再合并终端分支及其最新验证提交。
- 在当前仓库的隔离工作树处理五个冲突文件。合并 `Index.ets` 的认证与终端入口，合并 `ssh_client.cpp` 的凭据擦除与 PTY 清理，合并两条分支的集成测试与文档索引。
- 在 `tests/native/integration.py` 和 `tests/native/ssh_client_test.cpp` 保留密码和私钥场景，并验证私钥认证后打开 PTY、退出后切回 SFTP。
- 更新项目范围和使用说明。主工作树继续保留在 `feature/host-monitoring` 上，主机监控的未提交改动留在该工作树。
- 快进本地 `main` 和 `feature/termark-phone`。确认本地与远程提交均进入本地 `main` 后，删除本地 `feature/sftp-single-file`、`feature/sftp-file-manager` 和 `mullen/minest-ssh`。

## 验证

- `ohpm install` 和 `hvigorw --mode module -p module=entry@default -p product=default assembleHap --no-daemon` 成功。检查未签名 HAP 的 ELF 架构，确认 ARM64 和 x86_64 的 `libentry.so`、`libtermatlas.so` 和 `libc++_shared.so` 均正确。
- macOS 上使用 Clang C++17、libssh2 1.11.1、OpenSSL 3 和 Paramiko 5.1.0 运行 `tests/native/integration.py build/ssh_client_test`，13 个场景通过，包含密码认证、私钥认证、SFTP 文件传输及管理、PTY，以及私钥会话在 PTY 与 SFTP 间切换。
- 检查暂存差异、敏感文件、改动文档的相对链接和根目录 README 零字节状态。
- 使用 `git merge-base --is-ancestor` 核对三个待清理分支的本地和远程提交，使用 `git ls-remote` 核对 GitHub 分支。

## 限制与风险

- `hdc list targets` 未列出已连接设备。本轮未在设备上运行合并后的 HAP。构建仍有终端剪贴板 API 的权限提示，系统粘贴和真机交互需在设备上验收。
- 本轮远程 `main` 仍为 `8ed909c`，远程旧分支继续可用。同步远程 `main` 需要明确的发布授权。

## 后续事项

主机监控可以在新基线上继续集成。合并后的应用仍需在模拟器及 ARM64 真机上做组合功能验证。
