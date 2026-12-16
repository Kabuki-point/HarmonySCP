#pragma once
#include <libssh2.h>
#include <cstdint>
#include <functional>
#include <string>

struct ExecRequest {
    std::string command;
    uint32_t requestId = 0;
    uint32_t connectionId = 0;
    bool recovery = false;
};

struct ExecStatus {
    std::string state = "idle";
    std::string message;
    std::string output;
    int exitCode = -1;
    uint32_t requestId = 0;
    uint32_t connectionId = 0;
    int64_t sampledAt = 0;
};

bool IsServiceName(const std::string &service);
// Every remote command is constructed here; callers cannot submit shell text.
bool BuildReadCommand(const std::string &kind, const std::string &argument, std::string &command);
std::string BuildRecoveryCommand(const std::string &service);
// False means libssh2 has unfinished state: the owner must discard the session.
bool RunExec(LIBSSH2_SESSION *session, int socket, const ExecRequest &request,
    const std::function<bool()> &cancelled, ExecStatus &result);
