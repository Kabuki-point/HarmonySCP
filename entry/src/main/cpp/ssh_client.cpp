#include "ssh_client.h"
#include <libssh2.h>
#include <arpa/inet.h>
#include <fcntl.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>
#include <chrono>
#include <cstring>
#include <functional>
#include <stdexcept>
#ifdef HARMONYSCP_HILOG
#include <hilog/log.h>
#endif

namespace {
using Clock = std::chrono::steady_clock;
void LogState(const std::string &state) {
#ifdef HARMONYSCP_HILOG
    OH_LOG_Print(LOG_APP, LOG_INFO, 0xD003200, "HarmonySCP", "state=%{public}s", state.c_str());
#endif
}
void LogError(const char *stage, int code) {
#ifdef HARMONYSCP_HILOG
    OH_LOG_Print(LOG_APP, LOG_ERROR, 0xD003200, "HarmonySCP", "stage=%{public}s code=%{public}d", stage, code);
#endif
}
void Erase(std::string &value) {
    if (!value.empty()) {
        volatile char *p = &value[0];
        for (size_t i = 0; i < value.size(); ++i) p[i] = 0;
    }
    value.clear();
}
// Measured codes below come from libssh2 1.11.1; unrecognised values keep the raw
// code so a failed login can still be diagnosed without exposing the key material.
std::string KeyAuthMessage(int code) {
    switch (code) {
        case LIBSSH2_ERROR_PUBLICKEY_UNVERIFIED:
            return "服务器不接受这把公钥，请确认对应公钥已加入服务器 authorized_keys";
        case LIBSSH2_ERROR_AUTHENTICATION_FAILED:
            // libssh2 1.11 returns this both when the server rejects an unknown key and
            // when the username is wrong, so name the more likely cause first.
            return "服务器拒绝该私钥：请确认公钥已加入服务器 authorized_keys，且用户名正确";
        case LIBSSH2_ERROR_FILE:
            return "私钥无法解析，请确认文件为未加密的 OpenSSH 或 PEM 私钥，且口令正确";
        default:
            return "密钥认证失败（错误码 " + std::to_string(code) + "），请确认服务器已启用公钥登录";
    }
}
std::string Base64(const unsigned char *bytes, size_t size) {
    const char *table = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string out;
    unsigned int bits = 0; int count = 0;
    for (size_t i = 0; i < size; ++i) {
        bits = (bits << 8) | bytes[i]; count += 8;
        while (count >= 6) { count -= 6; out += table[(bits >> count) & 63]; }
    }
    if (count) out += table[(bits << (6 - count)) & 63];
    return out;
}
bool Address(const std::string &host, int port, sockaddr_storage &address, socklen_t &length) {
    if (port < 1 || port > 65535 || host.empty() || host.find('\0') != std::string::npos) return false;
    auto *v4 = reinterpret_cast<sockaddr_in *>(&address);
    if (inet_pton(AF_INET, host.c_str(), &v4->sin_addr) == 1) {
        v4->sin_family = AF_INET; v4->sin_port = htons(port); length = sizeof(*v4); return true;
    }
    auto *v6 = reinterpret_cast<sockaddr_in6 *>(&address);
    if (inet_pton(AF_INET6, host.c_str(), &v6->sin6_addr) == 1) {
        v6->sin6_family = AF_INET6; v6->sin6_port = htons(port); length = sizeof(*v6); return true;
    }
    return false;
}
}
SshClient::~SshClient() { Disconnect(); if (worker_.joinable()) worker_.join(); }
SshStatus SshClient::Status() { std::lock_guard<std::mutex> lock(mutex_); return status_; }
void SshClient::Set(const std::string &state, const std::string &message) {
    LogState(state);
    std::lock_guard<std::mutex> lock(mutex_); status_.state = state; status_.message = message;
}
bool SshClient::Connect(const std::string &host, int port) {
    sockaddr_storage address{}; socklen_t length = 0;
    if (!Address(host, port, address, length) || running_.exchange(true)) return false;
    if (worker_.joinable()) worker_.join();
    cancelled_ = false;
    {
        std::lock_guard<std::mutex> lock(mutex_);
        terminal_ = TerminalState{};
        execStatus_ = ExecStatus{};
        pendingExec_.reset();
        recoveryService_.clear();
        recoveryToken_.clear();
        status_ = {"connecting", "正在连接服务器…", "", status_.connectionId + 1};
        authenticate_ = false;
        authMethod_ = AuthMethod::Password;
        Erase(password_);
        Erase(privateKey_);
    }
    LogState("connecting");
    worker_ = std::thread(&SshClient::Run, this, host, port);
    return true;
}
bool SshClient::Authenticate(const std::string &user, const std::string &password, const std::string &fingerprint) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (cancelled_ || status_.state != "verify" || authenticate_ || user.empty() || user.size() > 256 ||
        password.empty() || password.size() > 4096 || user.find('\0') != std::string::npos ||
        password.find('\0') != std::string::npos || fingerprint != status_.fingerprint) return false;
    user_ = user; password_ = password; authenticate_ = true; authMethod_ = AuthMethod::Password; return true;
}
bool SshClient::AuthenticateWithKey(const std::string &user, const std::string &privateKey,
    const std::string &passphrase, const std::string &fingerprint) {
    // The caller owns its buffers and must erase them; this method only erases its own copies.
    // 64 KiB covers every supported OpenSSH/PEM key while bounding the copied buffer.
    if (user.empty() || user.size() > 256 || user.find('\0') != std::string::npos ||
        privateKey.empty() || privateKey.size() > 64 * 1024 || passphrase.size() > 4096 ||
        passphrase.find('\0') != std::string::npos || fingerprint.empty()) {
        return false;
    }
    std::lock_guard<std::mutex> lock(mutex_);
    if (cancelled_ || status_.state != "verify" || authenticate_ || fingerprint != status_.fingerprint) return false;
    user_ = user; privateKey_ = privateKey; password_ = passphrase;
    authenticate_ = true; authMethod_ = AuthMethod::PublicKey; return true;
}
void SshClient::Disconnect() {
    if (running_) LogState("cancelling");
    cancelled_ = true;
    std::lock_guard<std::mutex> lock(mutex_);
    recoveryService_.clear();
    recoveryToken_.clear();
    execStatus_.output.clear();
}
bool SshClient::StartTransfer(bool upload, int fd, const std::string &remotePath, uint32_t connectionId) {
    if (remotePath.empty() || remotePath.front() != '/' || remotePath.back() == '/' ||
        remotePath.size() > 4096 || remotePath.find('\0') != std::string::npos) return false;
    const auto name = remotePath.substr(remotePath.rfind('/') + 1);
    if (name == "." || name == "..") return false;

    std::lock_guard<std::mutex> lock(mutex_);
    if (cancelled_ || status_.state != "connected" || status_.connectionId != connectionId ||
        transferStatus_.state == "running" || remoteStatus_.state == "running" || terminal_.active ||
        execStatus_.state == "running") return false;
    auto request = std::make_unique<TransferRequest>(upload, remotePath);
    request->fd = fcntl(fd, F_DUPFD_CLOEXEC, 0);
    if (request->fd < 0) return false;
    transferCancelled_ = false;
    transferStatus_ = {"running", upload ? "正在上传…" : "正在下载…"};
    pendingTransfer_ = std::move(request);
    return true;
}

void SshClient::CancelTransfer() {
    std::lock_guard<std::mutex> lock(mutex_);
    if (transferStatus_.state == "running") transferCancelled_ = true;
}

TransferStatus SshClient::GetTransferStatus() {
    std::lock_guard<std::mutex> lock(mutex_);
    return transferStatus_;
}

bool SshClient::StartRemote(RemoteRequest request, uint32_t connectionId) {
    const auto &path = request.path;
    if (path.empty() || path.size() > 4096 || path.find('\0') != std::string::npos) return false;
    if (request.action == RemoteAction::List) {
        if (path != "." && path.front() != '/') return false;
    } else {
        if (path.front() != '/') return false;
        const auto parentLength = path.rfind('/') + 1;
        if (!IsRemoteName(path.substr(parentLength))) return false;
        if (request.action == RemoteAction::Rename &&
            (!IsRemoteName(request.newName) || parentLength + request.newName.size() > 4096)) return false;
    }
    std::lock_guard<std::mutex> lock(mutex_);
    if (cancelled_ || status_.state != "connected" || status_.connectionId != connectionId ||
        transferStatus_.state == "running" || remoteStatus_.state == "running" || terminal_.active ||
        execStatus_.state == "running") return false;
    pendingRemote_ = std::make_unique<RemoteRequest>(std::move(request));
    remoteStatus_ = {"running", "", "", {}};
    return true;
}

RemoteStatus SshClient::GetRemoteStatus() {
    std::lock_guard<std::mutex> lock(mutex_);
    return remoteStatus_;
}

bool SshClient::StartExec(const std::string &kind, const std::string &argument,
    uint32_t requestId, uint32_t connectionId) {
    std::string command;
    if (!requestId || !BuildReadCommand(kind, argument, command)) return false;
    std::lock_guard<std::mutex> lock(mutex_);
    if (cancelled_ || status_.state != "connected" || status_.connectionId != connectionId ||
        terminal_.active || transferStatus_.state == "running" || remoteStatus_.state == "running" ||
        execStatus_.state == "running") return false;
    execCancelled_ = false;
    execStatus_ = {"running", "正在通过当前 SSH 账号检查…", "", -1, requestId, connectionId, 0};
    pendingExec_ = std::make_unique<ExecRequest>(ExecRequest{command, requestId, connectionId, false});
    return true;
}

void SshClient::CancelExec(uint32_t requestId, uint32_t connectionId) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (execStatus_.state == "running" && execStatus_.requestId == requestId &&
        execStatus_.connectionId == connectionId) execCancelled_ = true;
}

ExecStatus SshClient::GetExecStatus() {
    std::lock_guard<std::mutex> lock(mutex_);
    return execStatus_;
}

bool SshClient::ConfigureRecovery(const std::string &service, uint32_t connectionId) {
    if (!service.empty() && !IsServiceName(service)) return false;
    std::lock_guard<std::mutex> lock(mutex_);
    if (cancelled_ || status_.state != "connected" || status_.connectionId != connectionId) return false;
    recoveryService_ = service;
    recoveryToken_.clear();
    return true;
}

std::string SshClient::PrepareRecovery(const std::string &service, const std::string &fingerprint,
    uint32_t connectionId) {
    std::lock_guard<std::mutex> lock(mutex_);
    recoveryToken_.clear();
    if (cancelled_ || status_.state != "connected" || status_.connectionId != connectionId ||
        service.empty() || service != recoveryService_ || fingerprint != status_.fingerprint ||
        execStatus_.state == "running") return "";
    // The unpredictable token grants one fixed start on this verified connection for 60s.
    unsigned char bytes[24];
    const int randomFd = open("/dev/urandom", O_RDONLY | O_CLOEXEC);
    if (randomFd < 0) return "";
    const ssize_t count = read(randomFd, bytes, sizeof(bytes));
    close(randomFd);
    if (count != static_cast<ssize_t>(sizeof(bytes))) return "";
    const char hex[] = "0123456789abcdef";
    for (const auto byte : bytes) {
        recoveryToken_ += hex[byte >> 4];
        recoveryToken_ += hex[byte & 15];
    }
    recoveryExpires_ = Clock::now() + std::chrono::seconds(60);
    return recoveryToken_;
}

bool SshClient::StartRecovery(const std::string &token, uint32_t requestId, uint32_t connectionId) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!requestId || token.empty() || token != recoveryToken_ || Clock::now() >= recoveryExpires_ ||
        cancelled_ || status_.state != "connected" || status_.connectionId != connectionId ||
        recoveryService_.empty() || terminal_.active || transferStatus_.state == "running" ||
        remoteStatus_.state == "running" || execStatus_.state == "running") return false;
    const std::string command = BuildRecoveryCommand(recoveryService_);
    if (command.empty()) return false;
    recoveryToken_.clear(); // Consume under the same lock as scheduling: double taps cannot replay.
    execCancelled_ = false;
    execStatus_ = {"running", "正在执行已确认的服务恢复；断线后请查询状态", "", -1, requestId, connectionId, 0};
    pendingExec_ = std::make_unique<ExecRequest>(ExecRequest{command, requestId, connectionId, true});
    return true;
}

void SshClient::Run(std::string host, int port) {
    int fd = -1; LIBSSH2_SESSION *session = nullptr;
    std::string password, key;
    try {
        static const int initialized = libssh2_init(0);
        if (initialized != 0) throw std::runtime_error("SSH 初始化失败");
        sockaddr_storage address{}; socklen_t length = 0; Address(host, port, address, length);
        fd = socket(address.ss_family, SOCK_STREAM, 0);
        if (fd < 0 || fcntl(fd, F_SETFL, O_NONBLOCK) < 0) throw std::runtime_error("无法创建网络连接");
#ifdef SO_NOSIGPIPE
        int yes = 1; setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &yes, sizeof(yes));
#endif
        auto check = [&](Clock::time_point deadline) {
            if (cancelled_) throw std::runtime_error("cancelled");
            if (Clock::now() >= deadline) throw std::runtime_error("连接超时，请检查地址、网络或服务器");
        };
        auto deadline = Clock::now() + std::chrono::seconds(15);
        int rc = connect(fd, reinterpret_cast<sockaddr *>(&address), length);
        if (rc < 0 && errno != EINPROGRESS) {
            LogError("tcp-connect", errno);
            throw std::runtime_error("无法连接服务器，请检查 IP 和端口");
        }
        while (rc < 0) {
            check(deadline); pollfd p{fd, POLLOUT, 0};
            if (poll(&p, 1, 100) > 0) {
                int error = 0; socklen_t size = sizeof(error);
                if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &error, &size) < 0 || error) {
                    LogError("tcp-connect", error ? error : errno);
                    throw std::runtime_error("服务器拒绝连接或网络不可达");
                }
                break;
            }
        }
        check(deadline);
        Set("handshaking", "正在进行 SSH 安全握手…");
        session = libssh2_session_init();
        if (!session) throw std::runtime_error("无法创建 SSH 会话");
        libssh2_session_set_blocking(session, 0);
        auto operation = [&](const std::function<int()> &fn) {
            auto limit = Clock::now() + std::chrono::seconds(15);
            int result;
            do {
                check(limit); result = fn();
                if (result == LIBSSH2_ERROR_EAGAIN) {
                    int directions = libssh2_session_block_directions(session);
                    short events = 0;
                    if (directions & LIBSSH2_SESSION_BLOCK_INBOUND) events |= POLLIN;
                    if (directions & LIBSSH2_SESSION_BLOCK_OUTBOUND) events |= POLLOUT;
                    pollfd p{fd, static_cast<short>(events ? events : POLLIN), 0}; poll(&p, 1, 100);
                }
            } while (result == LIBSSH2_ERROR_EAGAIN);
            return result;
        };
        rc = operation([&]() { return libssh2_session_handshake(session, fd); });
        if (rc != 0) {
            LogError("handshake", rc);
            throw std::runtime_error("SSH 握手失败（错误码 " + std::to_string(rc) + "），请检查服务器算法支持");
        }
        const char *hash = libssh2_hostkey_hash(session, LIBSSH2_HOSTKEY_HASH_SHA256);
        if (!hash) throw std::runtime_error("无法获取服务器 SHA256 指纹，已停止连接");
        { std::lock_guard<std::mutex> lock(mutex_);
          status_ = {"verify", "请通过可信渠道核对服务器指纹，再确认登录",
              "SHA256:" + Base64(reinterpret_cast<const unsigned char *>(hash), 32), status_.connectionId}; }
        LogState("verify");
        deadline = Clock::now() + std::chrono::seconds(120);
        std::string user;
        AuthMethod method = AuthMethod::Password;
        while (true) {
            check(deadline);
            { std::lock_guard<std::mutex> lock(mutex_);
              if (authenticate_) {
                  user = user_; password.swap(password_); key.swap(privateKey_);
                  method = authMethod_; authenticate_ = false; break;
              } }
            std::this_thread::sleep_for(std::chrono::milliseconds(50));
        }
        if (method == AuthMethod::PublicKey) {
            Set("authenticating", "正在验证私钥…");
            // Passing no public key data makes libssh2 derive it from the private key.
            rc = operation([&]() {
                return libssh2_userauth_publickey_frommemory(session, user.c_str(), user.size(),
                    nullptr, 0, key.c_str(), key.size(), password.empty() ? nullptr : password.c_str());
            });
            Erase(key);
            Erase(password);
            if (rc != 0) {
                LogError("publickey-auth", rc);
                throw std::runtime_error(KeyAuthMessage(rc));
            }
        } else {
            Set("authenticating", "正在验证用户名和密码…");
            rc = operation([&]() { return libssh2_userauth_password_ex(session, user.c_str(), user.size(), password.c_str(), password.size(), nullptr); });
            Erase(password);
            if (rc != 0) {
                LogError("password-auth", rc);
                throw std::runtime_error("密码认证失败（错误码 " + std::to_string(rc) + "）：请检查凭据及服务器是否启用密码登录");
            }
        }
        Erase(key);
        if (cancelled_) throw std::runtime_error("cancelled");
        const UploadOwner owner{host, port, Status().fingerprint, user};
        if (!RecoverUploads(session, fd, [&]() { return cancelled_.load(); }, owner, abandonedUploads_)) {
            throw std::runtime_error("清理中断上传时连接断开，请重新连接");
        }
        if (cancelled_) throw std::runtime_error("cancelled");
        Set("connected", "SSH 登录成功，连接已建立");
        libssh2_keepalive_config(session, 1, 10);
        while (!cancelled_) {
            bool terminalActive;
            std::unique_ptr<TransferRequest> request;
            std::unique_ptr<RemoteRequest> remote;
            std::unique_ptr<ExecRequest> exec;
            {
                std::lock_guard<std::mutex> lock(mutex_);
                terminalActive = terminal_.active;
                request = std::move(pendingTransfer_);
                remote = std::move(pendingRemote_);
                exec = std::move(pendingExec_);
            }
            if (terminalActive) {
                RunTerminal(session, fd, terminal_, mutex_, cancelled_);
                continue;
            }
            if (remote) {
                RemoteStatus result;
                auto outcome = RunSftpRemote(session, fd, *remote, [&]() { return cancelled_.load(); }, result);
                result.state = outcome.state;
                result.message = outcome.message;
                {
                    std::lock_guard<std::mutex> lock(mutex_);
                    if (!outcome.sessionUsable && !cancelled_) {
                        status_.state = "error";
                        status_.message = "远端操作期间连接中断，请重新连接";
                    }
                    remoteStatus_ = std::move(result);
                }
                if (!outcome.sessionUsable) break;
                continue;
            }
            if (request) {
                auto outcome = RunSftpTransfer(session, fd, *request,
                    [&]() { return cancelled_ || transferCancelled_; },
                    [&](uint64_t bytes, uint64_t total) {
                        std::lock_guard<std::mutex> lock(mutex_);
                        transferStatus_.bytes = bytes;
                        transferStatus_.total = total;
                    });
                if (!outcome.abandonedUpload.empty()) {
                    // Bound retained paths even if a server permanently denies removal.
                    if (abandonedUploads_.size() == 64) abandonedUploads_.erase(abandonedUploads_.begin());
                    abandonedUploads_.push_back({owner, std::move(outcome.abandonedUpload), outcome.uploadLimit});
                }
                request.reset();
                {
                    std::lock_guard<std::mutex> lock(mutex_);
                    if (!outcome.sessionUsable && !cancelled_) {
                        status_.state = "error";
                        status_.message = "文件传输期间连接中断，请重新连接";
                    }
                    transferStatus_.state = outcome.state;
                    transferStatus_.message = outcome.message;
                }
                if (!outcome.sessionUsable) break;
                continue;
            }
            if (exec) {
                ExecStatus result;
                const bool usable = RunExec(session, fd, *exec, [&]() { return cancelled_ || execCancelled_; }, result);
                {
                    std::lock_guard<std::mutex> lock(mutex_);
                    if (cancelled_) {
                        result.output.clear();
                        result.state = "cancelled";
                    }
                    execStatus_ = std::move(result);
                    if (!usable && !cancelled_) {
                        status_.state = "error";
                        status_.message = "运维检查通道中断，请重连；已提交的处置不会自动重放";
                    }
                }
                if (!usable) break;
                continue;
            }
            pollfd p{fd, POLLIN, 0}; poll(&p, 1, 100);
            char byte;
            if (p.revents & (POLLERR | POLLHUP | POLLNVAL)) throw std::runtime_error("服务器连接已断开");
            if ((p.revents & POLLIN) && recv(fd, &byte, 1, MSG_PEEK | MSG_DONTWAIT) == 0) throw std::runtime_error("服务器连接已关闭");
            int seconds = 0;
            rc = libssh2_keepalive_send(session, &seconds);
            if (rc != 0 && rc != LIBSSH2_ERROR_EAGAIN) throw std::runtime_error("连接保活失败");
            std::this_thread::sleep_for(std::chrono::milliseconds(100));
        }
    } catch (const std::exception &error) {
        if (!cancelled_) Set("error", error.what());
    }
    Erase(password);
    Erase(key);
    // Closing the transport first makes cleanup bounded even for an unresponsive peer.
    if (fd >= 0) shutdown(fd, SHUT_RDWR);
    if (session) libssh2_session_free(session);
    if (fd >= 0) close(fd);
    { std::lock_guard<std::mutex> lock(mutex_); Erase(password_); Erase(privateKey_); authenticate_ = false;
      if (terminal_.active) terminal_.snapshot.message = status_.message;
      terminal_.active = false;
      terminal_.close = true;
      terminal_.snapshot.state = "closed";
      Erase(terminal_.input);
      pendingTransfer_.reset();
      pendingRemote_.reset();
      pendingExec_.reset();
      recoveryService_.clear();
      recoveryToken_.clear();
      execStatus_.output.clear();
      if (execStatus_.state == "running") {
          execStatus_.state = cancelled_ ? "cancelled" : "failed";
          execStatus_.message = "SSH 已断开，检查或处置结果待核实；重连后先查询状态";
      }
      if (remoteStatus_.state == "running") {
          remoteStatus_.state = cancelled_ ? "cancelled" : "failed";
          remoteStatus_.message = "连接已断开，远端操作未执行";
      }
      if (transferStatus_.state == "running") {
          transferStatus_.state = cancelled_ ? "cancelled" : "failed";
          transferStatus_.message = cancelled_ ? "传输已取消" : "连接已断开，传输未完成";
      }
      if (cancelled_) { status_.state = "idle"; status_.message = "连接已断开"; } }
    LogState(Status().state);
    running_ = false;
}

bool SshClient::TerminalCommand(const std::string &action, const std::string &data,
    int cols, int rows, uint32_t connectionId) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (cancelled_ || status_.state != "connected" || status_.connectionId != connectionId) return false;

    const bool validSize = cols >= 2 && cols <= 500 && rows >= 2 && rows <= 300;
    if (action == "open") {
        if (terminal_.active || transferStatus_.state == "running" || remoteStatus_.state == "running" ||
            execStatus_.state == "running" ||
            !validSize) return false;
        terminal_ = TerminalState{};
        terminal_.active = true;
        terminal_.cols = cols;
        terminal_.rows = rows;
        terminal_.snapshot.state = "opening";
        return true;
    }
    if (!terminal_.active) return false;
    if (action == "close") {
        terminal_.close = true;
        terminal_.snapshot.state = "closing";
        return true;
    }
    if (terminal_.close) return false;
    if (action == "resize" && validSize) {
        terminal_.cols = cols;
        terminal_.rows = rows;
        return true;
    }
    if (action == "write" && terminal_.snapshot.state == "open" &&
        !data.empty() && data.size() <= 16384 && terminal_.input.size() + data.size() <= 65536) {
        terminal_.input += data;
        return true;
    }
    return false;
}

TerminalSnapshot SshClient::ReadTerminal(uint32_t connectionId) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (status_.connectionId != connectionId) return {"closed", "连接已更换", ""};
    TerminalSnapshot result{terminal_.snapshot.state, terminal_.snapshot.message, ""};
    result.output.swap(terminal_.snapshot.output);
    return result;
}
