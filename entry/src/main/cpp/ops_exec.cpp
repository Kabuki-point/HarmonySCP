#include "ops_exec.h"
#include <algorithm>
#include <cerrno>
#include <chrono>
#include <poll.h>
#include <regex>
#include <stdexcept>

namespace {
using Clock = std::chrono::steady_clock;
constexpr size_t OUTPUT_LIMIT = 65536;
const std::string SYSTEMD_CHECK =
    "if ! command -v systemctl >/dev/null 2>&1 || [ ! -d /run/systemd/system ]; then "
    "printf 'HARMONY_UNSUPPORTED_SYSTEMD\\n'; exit 69; fi; ";

bool HealthUrl(const std::string &url) {
    if (url.size() > 256) return false;
    static const std::regex pattern("^http://127\\.0\\.0\\.1:([0-9]{1,5})/[A-Za-z0-9_./?=&%+-]*$");
    std::smatch match;
    if (!std::regex_match(url, match, pattern)) return false;
    const int port = std::stoi(match[1].str());
    return port >= 1 && port <= 65535;
}
}

bool IsServiceName(const std::string &service) {
    if (service.size() > 136 || service.find("..") != std::string::npos) return false;
    static const std::regex pattern("^[A-Za-z0-9][A-Za-z0-9_.@-]{0,127}\\.service$");
    return std::regex_match(service, pattern);
}

bool BuildReadCommand(const std::string &kind, const std::string &argument, std::string &command) {
    const std::string prefix = "export LC_ALL=C; ";
    if (kind == "monitor" && argument.empty()) {
        // Each section is independent so one unreadable proc file does not hide others.
        command = prefix + "printf '__OS__\\n'; uname -s; "
            "printf '__CPU__\\n'; head -n 1 /proc/stat; "
            "printf '__MEM__\\n'; cat /proc/meminfo; "
            "printf '__NET__\\n'; cat /proc/net/dev; true";
    } else if (kind == "disks" && argument.empty()) {
        command = prefix + "printf '__DISKS__\\n'; df -Pk";
    } else if (kind == "processes" && (argument.empty() || argument == "cpu" || argument == "memory")) {
        command = prefix;
        if (argument != "memory") command +=
            "printf '__CPU_PROCESSES__\\n'; ps -eo pid=,pcpu=,pmem=,comm= --sort=-pcpu | head -n 20; ";
        if (argument != "cpu") command +=
            "printf '__MEMORY_PROCESSES__\\n'; ps -eo pid=,pcpu=,pmem=,comm= --sort=-pmem | head -n 20; ";
    } else if (kind == "service" && IsServiceName(argument)) {
        command = prefix + SYSTEMD_CHECK + "systemctl --no-pager show "
            "--property=Id,LoadState,ActiveState,SubState,CanStart,Result -- '" + argument + "'";
    } else if (kind == "logs" && IsServiceName(argument)) {
        command = prefix + SYSTEMD_CHECK + "journalctl --no-pager --output=short-iso "
            "--since='15 minutes ago' -n 80 --unit='" + argument + "'";
    } else if (kind == "health" && HealthUrl(argument)) {
        // Do not follow redirects, send auth, or expose response bodies to the model.
        command = prefix + "curl --noproxy '*' --silent --show-error --max-time 3 --connect-timeout 2 "
            "--output /dev/null --write-out '%{http_code}\\n' -- '" + argument + "'";
    } else {
        return false;
    }
    return true;
}

std::string BuildRecoveryCommand(const std::string &service) {
    if (!IsServiceName(service)) return "";
    // Recheck immediately before start; never restart an already active service.
    return "export LC_ALL=C; " + SYSTEMD_CHECK +
        "state=$(systemctl --no-pager show --property=ActiveState --value -- '" + service + "') || exit $?; "
        "if [ \"$state\" = active ]; then printf '__RECOVERY__\\nalready_active\\n'; exit 0; fi; "
        "if [ \"$state\" != inactive ] && [ \"$state\" != failed ]; then "
        "printf '__RECOVERY__\\nstate_changed\\n'; exit 75; fi; "
        "load=$(systemctl --no-pager show --property=LoadState --value -- '" + service + "') || exit $?; "
        "can=$(systemctl --no-pager show --property=CanStart --value -- '" + service + "') || exit $?; "
        "if [ \"$load\" != loaded ] || [ \"$can\" != yes ]; then "
        "printf '__RECOVERY__\\nprecheck_failed\\n'; exit 77; fi; "
        "printf '__RECOVERY__\\nstart_requested\\n'; systemctl --no-ask-password start -- '" + service + "'";
}

bool RunExec(LIBSSH2_SESSION *session, int socket, const ExecRequest &request,
    const std::function<bool()> &cancelled, ExecStatus &result) {
    result = {"running", "", "", -1, request.requestId, request.connectionId, 0};
    const auto deadline = Clock::now() + std::chrono::seconds(5);
    LIBSSH2_CHANNEL *channel = nullptr;
    bool openingPending = false;
    bool commandPending = false;
    std::string errorOutput;
    auto wait = [&]() {
        const int directions = libssh2_session_block_directions(session);
        short events = POLLIN;
        if (directions & LIBSSH2_SESSION_BLOCK_OUTBOUND) events |= POLLOUT;
        pollfd p{socket, events, 0};
        return (poll(&p, 1, 20) >= 0 || errno == EINTR) && !(p.revents & (POLLERR | POLLHUP | POLLNVAL));
    };
    auto check = [&]() {
        if (cancelled()) throw std::runtime_error("cancelled");
        if (Clock::now() >= deadline) throw std::runtime_error("检查超时；已停止等待，远端动作结果需重新查询");
    };
    auto operation = [&](const auto &call) {
        int rc;
        do {
            check();
            rc = call();
            if (rc == LIBSSH2_ERROR_EAGAIN && !wait()) throw std::runtime_error("检查期间 SSH 连接中断");
        } while (rc == LIBSSH2_ERROR_EAGAIN);
        return rc;
    };
    try {
        const int opened = operation([&]() {
            channel = libssh2_channel_open_session(session);
            const int rc = channel ? 0 : libssh2_session_last_errno(session);
            openingPending = rc == LIBSSH2_ERROR_EAGAIN;
            return rc;
        });
        if (opened != 0 || !channel) throw std::runtime_error("账号不允许 SSH exec 通道（可能仅允许 SFTP），请联系管理员");
        if (operation([&]() {
            const int rc = libssh2_channel_exec(channel, request.command.c_str());
            commandPending = rc == LIBSSH2_ERROR_EAGAIN;
            return rc;
        }) != 0) {
            throw std::runtime_error("服务器拒绝 SSH 命令执行；仅允许 SFTP 的账号无法使用主机检查");
        }
        bool drained = false;
        while (!drained) {
            check();
            bool read = false;
            for (int stream = 0; stream < 2; ++stream) {
                char buffer[4096];
                const auto count = libssh2_channel_read_ex(channel, stream, buffer, sizeof(buffer));
                if (count > 0) {
                    if (result.output.size() + errorOutput.size() + static_cast<size_t>(count) > OUTPUT_LIMIT - 12) {
                        throw std::runtime_error("检查输出超过 64 KiB，结果已丢弃；请缩小检查范围");
                    }
                    (stream == 0 ? result.output : errorOutput).append(buffer, count);
                    read = true;
                } else if (count < 0 && count != LIBSSH2_ERROR_EAGAIN) {
                    throw std::runtime_error("读取检查结果失败，请检查 SSH 连接");
                }
            }
            drained = !read && libssh2_channel_eof(channel);
            if (!drained && !read && !wait()) throw std::runtime_error("检查期间 SSH 连接中断");
        }
        // wait_closed ensures the exit-status packet has been processed before reading it.
        if (operation([&]() { return libssh2_channel_close(channel); }) != 0 ||
            operation([&]() { return libssh2_channel_wait_closed(channel); }) != 0) {
            throw std::runtime_error("检查通道未正常关闭，结果待核实");
        }
        result.exitCode = libssh2_channel_get_exit_status(channel);
        result.state = result.exitCode == 0 ? "done" : "failed";
        if (!errorOutput.empty()) {
            result.output += "\n__STDERR__\n" + errorOutput;
        }
        if (result.exitCode == 69 && result.output.find("HARMONY_UNSUPPORTED_SYSTEMD") != std::string::npos) {
            result.message = "主机不支持 systemd，服务与日志工具不可用";
        } else if (result.exitCode != 0) {
            result.message = "检查未成功（退出码 " + std::to_string(result.exitCode) + "），请查看权限或主机能力证据";
        }
    } catch (const std::exception &error) {
        result.state = cancelled() ? "cancelled" : "failed";
        result.message = cancelled() ? "检查已取消；已提交的处置不能据此判断是否执行，请重新查询状态" : error.what();
        // Partial data cannot be mistaken for a complete sample or successful recovery.
        result.output.clear();
    }
    result.sampledAt = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
    if (openingPending || commandPending) return false;
    if (channel) {
        // A bounded close protects the UI; unfinished protocol state discards the session.
        const auto cleanupDeadline = Clock::now() + std::chrono::seconds(1);
        int rc;
        do {
            rc = libssh2_channel_free(channel);
            if (rc == LIBSSH2_ERROR_EAGAIN && !wait()) return false;
        } while (rc == LIBSSH2_ERROR_EAGAIN && Clock::now() < cleanupDeadline);
        if (rc != 0) return false;
    }
    return true;
}
