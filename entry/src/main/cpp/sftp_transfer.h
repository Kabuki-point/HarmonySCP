#pragma once
#include <libssh2.h>
#include <cstdint>
#include <functional>
#include <string>
#include <vector>

struct TransferRequest {
    bool upload;
    std::string remotePath;
    int fd = -1;

    TransferRequest(bool upload, const std::string &remotePath);
    ~TransferRequest();
    TransferRequest(const TransferRequest &) = delete;
    TransferRequest &operator=(const TransferRequest &) = delete;
};

struct TransferStatus {
    std::string state = "idle";
    std::string message;
    uint64_t bytes = 0;
    uint64_t total = 0;
};

struct TransferOutcome {
    std::string state;
    std::string message;
    bool sessionUsable = true;
    std::string abandonedUpload{};
    uint64_t uploadLimit = 0;
};

TransferOutcome RunSftpTransfer(LIBSSH2_SESSION *session, int socket, const TransferRequest &request,
    const std::function<bool()> &cancelled, const std::function<void(uint64_t, uint64_t)> &progress);

struct UploadOwner {
    std::string host;
    int port;
    std::string fingerprint;
    std::string user;

    bool operator==(const UploadOwner &other) const {
        return host == other.host && port == other.port && fingerprint == other.fingerprint && user == other.user;
    }
};

struct PendingUpload {
    UploadOwner owner;
    std::string path;
    uint64_t limit;
};

bool RecoverUploads(LIBSSH2_SESSION *session, int socket, const std::function<bool()> &cancelled,
    const UploadOwner &owner, std::vector<PendingUpload> &pending);

enum class RemoteAction { List, MakeDirectory, Rename, RemoveFile, RemoveDirectory };

struct RemoteRequest {
    RemoteAction action;
    std::string path;
    std::string newName;
};

struct RemoteEntry {
    std::string name;
    std::string kind;
    double size = -1;
    double modified = -1;
};

struct RemoteStatus {
    std::string state = "idle";
    std::string message;
    std::string path;
    std::vector<RemoteEntry> entries;
};

bool IsRemoteName(const std::string &name);
TransferOutcome RunSftpRemote(LIBSSH2_SESSION *session, int socket, const RemoteRequest &request,
    const std::function<bool()> &cancelled, RemoteStatus &result);
