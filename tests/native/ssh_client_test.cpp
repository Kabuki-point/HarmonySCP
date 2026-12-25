#include "ssh_client.h"
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <thread>
#include <unistd.h>

void Require(bool ok, const char *message) { if (!ok) throw std::runtime_error(message); }

std::string ReadFile(const std::string &path) {
    std::ifstream input(path, std::ios::binary);
    Require(input.good(), "Cannot open test key file");
    return std::string(std::istreambuf_iterator<char>(input), std::istreambuf_iterator<char>());
}
void Wait(SshClient &client, const std::string &state, int timeout = 5000) {
    auto end = std::chrono::steady_clock::now() + std::chrono::milliseconds(timeout);
    while (std::chrono::steady_clock::now() < end) {
        if (client.Status().state == state) return;
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    throw std::runtime_error("Expected " + state + ", got " + client.Status().state + ": " + client.Status().message);
}

TransferStatus WaitTransfer(SshClient &client, bool waitForProgress = false) {
    const auto end = std::chrono::steady_clock::now() + std::chrono::seconds(8);
    while (std::chrono::steady_clock::now() < end) {
        const auto status = client.GetTransferStatus();
        if (status.state != "running" || (waitForProgress && status.bytes > 0)) return status;
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    throw std::runtime_error("Timed out waiting for SFTP");
}

RemoteStatus RunRemote(SshClient &client, RemoteAction action, const std::string &path,
    const std::string &newName = "", const std::string &expected = "succeeded") {
    const auto connectionId = client.Status().connectionId;
    Require(!client.StartRemote({action, path, newName}, connectionId - 1), "Stale request accepted");
    Require(client.StartRemote({action, path, newName}, connectionId), "Remote request rejected");
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(5);
    while (std::chrono::steady_clock::now() < deadline) {
        auto result = client.GetRemoteStatus();
        if (result.state != "running") {
            if (result.state != expected) throw std::runtime_error("Unexpected remote result: " + result.message);
            Require(client.Status().state == "connected", "Remote request unexpectedly closed SSH");
            return result;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    throw std::runtime_error("Timed out waiting for remote operation");
}

void TestRemoteBrowser(SshClient &client) {
    const auto connectionId = client.Status().connectionId;
    auto home = RunRemote(client, RemoteAction::List, ".");
    Require(home.path == "/work" && home.entries.size() == 2, "Initial remote directory differs");
    Require(home.entries[0].name == "keep.txt" && home.entries[0].kind == "file" &&
        home.entries[0].size == 4 && home.entries[0].modified > 0, "File metadata differs");
    Require(home.entries[1].kind == "link", "Symbolic link was followed");
    Require(RunRemote(client, RemoteAction::List, "/").path == "/", "Root navigation failed");
    Require(RunRemote(client, RemoteAction::List, "/work/..").path == "/", "Parent navigation failed");
    RunRemote(client, RemoteAction::List, "/missing", "", "failed");
    RunRemote(client, RemoteAction::List, "/denied", "", "failed");
    Require(!client.StartRemote({RemoteAction::MakeDirectory, "/work/..", ""}, connectionId), "Parent mutation accepted");
    Require(!client.StartRemote({RemoteAction::Rename, "/work/keep.txt", "nested/name"}, connectionId),
        "Rename accepted multiple components");
    RunRemote(client, RemoteAction::MakeDirectory, "/work/目录 space");
    RunRemote(client, RemoteAction::MakeDirectory, "/work/目录 space", "", "failed");
    Require(RunRemote(client, RemoteAction::List, "/work/目录 space").entries.empty(), "New directory is not empty");
    RunRemote(client, RemoteAction::Rename, "/work/目录 space", "renamed");
    RunRemote(client, RemoteAction::RemoveFile, "/work/renamed", "", "failed");
    RunRemote(client, RemoteAction::RemoveDirectory, "/work/renamed");
    RunRemote(client, RemoteAction::RemoveDirectory, "/work", "", "failed");
    RunRemote(client, RemoteAction::RemoveFile, "/work/link", "", "failed");
    RunRemote(client, RemoteAction::List, "/too-many", "", "failed");
    Require(RunRemote(client, RemoteAction::List, "/boundary").entries.size() == 5000,
        "5000-entry boundary rejected");
}

void TestSftp(SshClient &client) {
    std::string payload(180000, '\0');
    for (size_t i = 0; i < payload.size(); ++i) payload[i] = static_cast<char>(i % 251);
    const auto connectionId = client.Status().connectionId;
    auto transfer = [&](bool upload, const std::string &path, const std::string &data, const std::string &expected,
                        bool cancel = false) {
        char localPath[] = "/tmp/harmonyscp-test-XXXXXX";
        const int fd = mkstemp(localPath);
        Require(fd >= 0, "Cannot create local test file");
        unlink(localPath);
        FILE *local = fdopen(fd, "r+b");
        Require(local != nullptr, "Cannot open local test stream");
        std::unique_ptr<FILE, decltype(&fclose)> file(local, fclose);
        Require(fwrite(data.data(), 1, data.size(), local) == data.size(), "Cannot prepare upload data");
        Require(fflush(local) == 0 && lseek(fd, 0, SEEK_SET) == 0, "Cannot reset local test file");
        Require(!client.StartTransfer(upload, fd, path, connectionId - 1), "Stale connection accepted");
        Require(!client.StartTransfer(upload, fd, "relative/path", connectionId), "Relative path accepted");
        Require(client.StartTransfer(upload, fd, path, connectionId), "Transfer rejected");
        if (cancel) {
            const auto active = WaitTransfer(client, true);
            Require(active.state == "running" && active.bytes > 0, "Transfer finished before cancellation");
            Require(!client.StartTransfer(upload, fd, path, connectionId), "Concurrent transfer accepted");
            client.CancelTransfer();
        }
        if (upload) file.reset();
        const auto status = WaitTransfer(client);
        if (status.state != expected) throw std::runtime_error("Expected " + expected + ", got " + status.state + ": " + status.message);
        Require(client.Status().state == "connected", "Transfer result unexpectedly closed SSH session");
        std::string result;
        if (!upload && expected == "succeeded") {
            Require(status.bytes == status.total, "Successful progress is incomplete");
            Require(lseek(fd, 0, SEEK_SET) == 0, "Cannot read downloaded file");
            result.resize(status.total);
            Require(read(fd, result.data(), result.size()) == static_cast<ssize_t>(result.size()), "Incomplete downloaded file");
        }
        return result;
    };

    transfer(true, "/文件 with spaces.bin", payload, "succeeded");
    transfer(true, "/文件 with spaces.bin", "replacement", "failed");
    Require(transfer(false, "/文件 with spaces.bin", "", "succeeded") == payload, "Downloaded bytes differ");
    transfer(true, "/empty", "", "succeeded");
    Require(transfer(false, "/empty", "", "succeeded").empty(), "Empty file changed");
    transfer(false, "/missing", "", "failed");
    transfer(true, "/denied/upload", payload, "failed");
    transfer(true, "/cancelled", std::string(2 * 1024 * 1024, 'x'), "cancelled", true);
    transfer(false, "/large.bin", "", "cancelled", true);
    transfer(true, "/after-cancel", payload, "succeeded");
    TestRemoteBrowser(client);
    transfer(true, "/work/临时 file", payload, "succeeded");
    const auto entries = RunRemote(client, RemoteAction::List, "/work", "", "succeeded").entries;
    Require(std::any_of(entries.begin(), entries.end(), [](const RemoteEntry &entry) {
        return entry.name == "临时 file" && entry.kind == "file";
    }), "Uploaded file missing from listing");
    RunRemote(client, RemoteAction::Rename, "/work/临时 file", "keep.txt", "failed");
    RunRemote(client, RemoteAction::Rename, "/work/临时 file", "已重命名.bin", "succeeded");
    Require(transfer(false, "/work/已重命名.bin", "", "succeeded") == payload, "Renamed download differs");
    RunRemote(client, RemoteAction::RemoveFile, "/work/已重命名.bin", "", "succeeded");
    RunRemote(client, RemoteAction::RemoveFile, "/work/已重命名.bin", "", "failed");
}

void TestInterruptedUpload(SshClient &client, int port, const char *fingerprint) {
    FILE *source = tmpfile();
    Require(source && ftruncate(fileno(source), 2 * 1024 * 1024) == 0, "Create source failed");
    Require(client.StartTransfer(true, fileno(source), "/retry.bin", client.Status().connectionId),
        "Upload rejected");
    fclose(source);
    Wait(client, "error", 20000);
    auto reconnect = [&](const char *user) {
        const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(3);
        while (!client.Connect("127.0.0.1", port)) {
            Require(std::chrono::steady_clock::now() < deadline, "Reconnect rejected");
            std::this_thread::sleep_for(std::chrono::milliseconds(10));
        }
        Wait(client, "verify");
        Require(client.Authenticate(user, "secret", fingerprint), "Reauthentication rejected");
        Wait(client, "connected");
    };
    reconnect("other");
    const auto before = RunRemote(client, RemoteAction::List, "/").entries;
    Require(before.size() == 2 && std::all_of(before.begin(), before.end(), [](const RemoteEntry &entry) {
        return entry.name.find(".harmonyscp-") == 0 && entry.size > 0;
    }), "Wrong account cleaned the upload or final target was published");
    client.Disconnect();
    Wait(client, "idle");
    reconnect("tester");
    const auto entries = RunRemote(client, RemoteAction::List, "/").entries;
    Require(entries.size() == 1 && entries.front().name == ".harmonyscp-foreign.part",
        "Reconnect left a partial file or removed another upload");
    source = tmpfile();
    Require(source && fwrite("retry", 1, 5, source) == 5, "Write retry failed");
    rewind(source);
    Require(client.StartTransfer(true, fileno(source), "/retry.bin", client.Status().connectionId),
        "Retry rejected");
    fclose(source);
    Require(WaitTransfer(client).state == "succeeded", "Retry failed");
TerminalSnapshot WaitTerminal(SshClient &client, uint32_t connectionId, const std::string &state,
    std::string &output, const std::string &expected = "") {
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(5);
    while (std::chrono::steady_clock::now() < deadline) {
        auto snapshot = client.ReadTerminal(connectionId);
        output += snapshot.output;
        if (snapshot.state == state && output.find(expected) != std::string::npos) return snapshot;
        if (snapshot.state == "closed") throw std::runtime_error("PTY closed early: " + snapshot.message);
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    throw std::runtime_error("Timed out waiting for PTY state " + state);
}

void TestTerminal(SshClient &client) {
    const auto id = client.Status().connectionId;
    std::string output;
    Require(!client.TerminalCommand("open", "", 80, 24, id - 1), "Stale PTY request accepted");
    Require(!client.TerminalCommand("open", "", 1, 24, id), "Invalid PTY dimensions accepted");
    Require(client.TerminalCommand("open", "", 42, 24, id), "PTY rejection scenario did not start");
    Require(!WaitTerminal(client, id, "closed", output).message.empty(), "Missing PTY refusal message");
    Wait(client, "connected");

    Require(client.TerminalCommand("open", "", 80, 24, id), "PTY open rejected");
    WaitTerminal(client, id, "open", output, "fixture-ready\r\n");
    Require(!client.TerminalCommand("open", "", 80, 24, id), "Duplicate PTY accepted");
    Require(!client.StartRemote({RemoteAction::List, ".", ""}, id), "SFTP accepted during PTY");
    Require(!client.TerminalCommand("resize", "", 120, 301, id), "Invalid PTY resize accepted");
    Require(client.TerminalCommand("resize", "", 120, 36, id), "PTY resize rejected");
    const std::string input = u8"终端-echo\r";
    Require(client.TerminalCommand("write", input, 0, 0, id), "PTY input rejected");
    WaitTerminal(client, id, "open", output, input);
    Require(client.TerminalCommand("write", "fixture-exit\r", 0, 0, id), "PTY EOF scenario rejected");
    const std::string tail(40000, 'x');
    Require(WaitTerminal(client, id, "closed", output, tail + "fixture-end").message.empty(),
        "Unexpected PTY EOF error");
    RunRemote(client, RemoteAction::List, ".");

    output.clear();
    Require(client.TerminalCommand("open", "", 80, 24, id), "PTY reopen rejected");
    WaitTerminal(client, id, "open", output, "fixture-ready\r\n");
    Require(client.TerminalCommand("close", "", 0, 0, id), "PTY close rejected");
    WaitTerminal(client, id, "closed", output);
    Require(!client.TerminalCommand("write", input, 0, 0, id), "Write accepted after PTY close");
    RunRemote(client, RemoteAction::List, ".");

    output.clear();
    Require(client.TerminalCommand("open", "", 80, 24, id), "PTY disconnect scenario rejected");
    WaitTerminal(client, id, "open", output, "fixture-ready\r\n");
    client.Disconnect();
    Wait(client, "idle", 1000);
    WaitTerminal(client, id, "closed", output);
}

ExecStatus WaitExec(SshClient &client) {
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(8);
    while (std::chrono::steady_clock::now() < deadline) {
        const auto result = client.GetExecStatus();
        if (result.state != "running") return result;
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    throw std::runtime_error("Timed out waiting for exec");
}

void TestOps(SshClient &client, const std::string &mode) {
    const auto connection = client.Status();
    const auto id = connection.connectionId;
    Require(!client.StartExec("shell", "id", 1, id), "Arbitrary command accepted");
    Require(!client.StartExec("monitor", "", 1, id - 1), "Stale exec accepted");
    Require(!client.StartExec("monitor", "", 0, id), "Zero request id accepted");
    Require(!client.StartExec("service", "fixture.service;id", 1, id), "Service shell injection accepted");
    Require(!client.StartExec("logs", "../fixture.service", 1, id), "Service path accepted");
    Require(!client.StartExec("health", "http://example.com:80/", 1, id), "External health URL accepted");
    Require(!client.StartExec("health", "http://127.0.0.1:65536/", 1, id), "Invalid health port accepted");
    Require(!client.StartExec("health", "http://127.0.0.1:80/';id", 1, id), "Health shell injection accepted");
    Require(client.StartExec("monitor", "", 1, id), "Monitor exec rejected");
    Require(!client.StartExec("disks", "", 2, id), "Concurrent exec accepted");
    Require(!client.StartRemote({RemoteAction::List, ".", ""}, id), "SFTP accepted during exec");
    Require(!client.TerminalCommand("open", "", 80, 24, id), "PTY accepted during exec");
    auto result = WaitExec(client);
    Require(result.requestId == 1 && result.connectionId == id && result.sampledAt > 0, "Exec identity/time missing");
    if (mode != "ops") {
        Require(result.state == "failed" && result.output.empty(), "Failed exec returned sample data");
        if (mode == "ops-denied") Require(result.message.find("SFTP") != std::string::npos, "Exec denial unclear");
        if (mode == "ops-timeout") Require(result.message.find("超时") != std::string::npos, "Timeout unclear");
        if (mode == "ops-overflow") Require(result.message.find("64 KiB") != std::string::npos, "Output limit unclear");
        return;
    }
    Require(result.state == "done" && result.exitCode == 0 && result.output.find("__CPU__") != std::string::npos,
        "Monitor sections missing");
    auto run = [&](const std::string &kind, const std::string &argument, uint32_t requestId) {
        Require(client.StartExec(kind, argument, requestId, id), "Read-only tool rejected");
        return WaitExec(client);
    };
    Require(run("disks", "", 2).output.find("/data") != std::string::npos, "Second mount missing");
    result = run("processes", "", 3);
    Require(result.output.find("__CPU_PROCESSES__") != std::string::npos &&
        result.output.find("__MEMORY_PROCESSES__") != std::string::npos, "Process rankings missing");
    result = run("service", "fixture.service", 4);
    Require(result.state == "done" && result.output.find("ActiveState=inactive") != std::string::npos,
        "Stopped service evidence missing");
    Require(!client.ConfigureRecovery("bad;id.service", id), "Unsafe recovery service accepted");
    Require(!client.ConfigureRecovery("fixture.service", id - 1), "Stale allowlist accepted");
    Require(client.PrepareRecovery("fixture.service", connection.fingerprint, id).empty(), "Unconfigured recovery accepted");
    Require(client.ConfigureRecovery("fixture.service", id), "Recovery allowlist rejected");
    Require(client.PrepareRecovery("other.service", connection.fingerprint, id).empty(), "Unlisted service accepted");
    Require(client.PrepareRecovery("fixture.service", "SHA256:wrong", id).empty(), "Wrong fingerprint accepted");
    const auto token = client.PrepareRecovery("fixture.service", connection.fingerprint, id);
    Require(!token.empty(), "Confirmation token missing");
    Require(!client.StartRecovery(token, 5, id - 1), "Stale confirmation accepted");
    Require(client.StartRecovery(token, 5, id), "Confirmed recovery rejected");
    Require(!client.StartRecovery(token, 5, id), "Duplicate confirmation replayed");
    result = WaitExec(client);
    Require(result.state == "done" && result.output.find("start_requested") != std::string::npos,
        "Recovery did not start fixture");
    result = run("service", "fixture.service", 6);
    Require(result.output.find("ActiveState=active") != std::string::npos, "Post-recovery state missing");
    const auto activeToken = client.PrepareRecovery("fixture.service", connection.fingerprint, id);
    Require(client.StartRecovery(activeToken, 7, id), "Active precheck rejected");
    Require(WaitExec(client).output.find("already_active") != std::string::npos, "Active service was not skipped");
    const auto revokedToken = client.PrepareRecovery("fixture.service", connection.fingerprint, id);
    Require(client.ConfigureRecovery("", id), "Allowlist revoke failed");
    Require(!client.StartRecovery(revokedToken, 8, id), "Revoked confirmation accepted");
    Require(run("health", "http://127.0.0.1:8080/health", 9).output == "200\n", "Health code differs");
    result = run("logs", "fixture.service", 10);
    Require(result.state == "failed" && result.output.find("insufficient permissions") != std::string::npos,
        "Journal permission evidence missing");
    result = run("service", "unsupported.service", 11);
    Require(result.state == "failed" && result.message.find("systemd") != std::string::npos,
        "Unsupported systemd evidence missing");

    // Sampling must release the same session for file management and interactive terminal.
    Require(RunRemote(client, RemoteAction::List, ".").path == "/work", "SFTP failed after sampling");
    std::string output;
    Require(client.TerminalCommand("open", "", 80, 24, id), "PTY rejected after sampling");
    WaitTerminal(client, id, "open", output, "fixture-ready\r\n");
    Require(!client.StartExec("monitor", "", 12, id), "Sampling accepted during PTY");
    Require(client.TerminalCommand("write", "still-usable\r", 0, 0, id), "Terminal input failed after sampling");
    WaitTerminal(client, id, "open", output, "still-usable\r");
    Require(client.TerminalCommand("close", "", 0, 0, id), "PTY close rejected after sampling");
    WaitTerminal(client, id, "closed", output);

    Require(client.StartExec("logs", "slow.service", 13, id), "Cancel fixture rejected");
    std::this_thread::sleep_for(std::chrono::milliseconds(200));
    client.CancelExec(12, id); // Cancellation is scoped to both request and connection.
    Require(client.GetExecStatus().state == "running", "Stale cancellation affected another request");
    client.CancelExec(13, id);
    result = WaitExec(client);
    Require(result.state == "cancelled" && result.output.empty(), "Cancellation exposed partial evidence");
}

int main(int argc, char **argv) {
    try {
        Require(argc >= 4, "port mode fingerprint required");
        int port = std::atoi(argv[1]); std::string mode = argv[2];
        const bool keyMode = mode.rfind("pubkey", 0) == 0;
        // The harness passes the key directory and passphrase for key scenarios only.
        std::string keyDir = keyMode && argc >= 6 ? argv[4] : "";
        std::string passphrase = keyMode && argc >= 6 ? argv[5] : "";
        SshClient client;
        Require(!client.Connect("example.com", port), "MVP must reject DNS names");
        Require(!client.Connect("127.0.0.1", 65536), "Invalid port accepted");
        Require(!client.Authenticate("tester", "secret", "fake"), "Auth before handshake accepted");
        Require(!client.AuthenticateWithKey("tester", "key", "", "SHA256:fake"), "Key auth before handshake accepted");
        Require(!client.AuthenticateWithKey("", "key", "", "SHA256:fake"), "Empty user accepted");
        Require(!client.TerminalCommand("open", "", 80, 24, client.Status().connectionId),
            "PTY opened before authentication");
        Require(!client.StartExec("monitor", "", 1, client.Status().connectionId), "Exec before authentication accepted");
        Require(client.Connect("127.0.0.1", port), "Connect rejected");
        Require(!client.Connect("127.0.0.1", port), "Duplicate connection accepted");
        if (mode == "stall") {
            Wait(client, "handshaking"); client.Disconnect(); Wait(client, "idle", 1000);
        } else if (mode == "refused") {
            Wait(client, "error");
        } else {
            Wait(client, "verify");
            Require(client.Status().fingerprint == argv[3], "Fingerprint does not match server");
            if (keyMode) {
                Require(!client.AuthenticateWithKey("tester", "key", "", "SHA256:wrong"), "Wrong fingerprint accepted for key");
                Require(client.Status().state == "verify", "Wrong fingerprint changed state for key");
                Require(!client.AuthenticateWithKey("tester", std::string(64 * 1024 + 1, 'k'), "", argv[3]),
                    "Oversized key accepted");
            } else {
                Require(!client.Authenticate("tester", "secret", "SHA256:wrong"), "Wrong fingerprint accepted");
                Require(client.Status().state == "verify", "Wrong fingerprint changed state");
            }
            if (mode == "reject") {
                client.Disconnect(); Wait(client, "idle", 1000);
            } else if (keyMode) {
                std::string keyPath = keyDir + "/id_rsa";
                std::string keyPassphrase = "";
                if (mode == "pubkey-wrong") keyPath = keyDir + "/id_other";
                if (mode == "pubkey-encrypted") { keyPath = keyDir + "/id_encrypted"; keyPassphrase = passphrase; }
                std::string material = ReadFile(keyPath);
                Require(client.AuthenticateWithKey("tester", material, keyPassphrase, argv[3]), "Key auth rejected");
                if (mode == "pubkey-wrong" || mode == "pubkey-password-only") {
                    Wait(client, "error");
                } else {
                    Wait(client, "connected");
                    if (mode == "pubkey-terminal") TestTerminal(client);
                    client.Disconnect();
                    Wait(client, "idle", 1000);
                }
            } else {
                Require(client.Authenticate("tester", mode == "bad" ? "wrong" : "secret", argv[3]), "Auth rejected");
                if (mode == "bad") Wait(client, "error");
                else {
                    Wait(client, "connected");
                    if (mode == "remote-close") Wait(client, "error", 30000);
                    else {
                        if (mode == "sftp") TestSftp(client);
                        if (mode == "reconnect") TestInterruptedUpload(client, port, argv[3]);
                        if (mode == "no-sftp") RunRemote(client, RemoteAction::List, ".", "", "failed");
                    // Detection latency depends on the host socket layer; allow more than the default
                    // window while still failing if the close is never noticed.
                    if (mode == "remote-close") Wait(client, "error", 30000);
                    else {
                        if (mode == "sftp") TestSftp(client);
                        if (mode == "terminal") TestTerminal(client);
                        if (mode.rfind("ops", 0) == 0) TestOps(client, mode);
                        client.Disconnect();
                        Wait(client, "idle", 1000);
                    }
                }
            }
        }
        // A cancelled/failed connection must release resources and permit a retry.
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
        Require(client.Connect("127.0.0.1", port), "Reconnect rejected after cleanup");
        client.Disconnect(); Wait(client, "idle", 1000);
        std::cout << "PASS " << mode << '\n';
    } catch (const std::exception &error) { std::cerr << error.what() << '\n'; return 1; }
}
