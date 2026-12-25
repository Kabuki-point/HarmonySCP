// Functional interoperability with an explicitly owned OpenSSH test directory.
// Never logs private keys, remote command output, account names or host paths.
#include "ssh_client.h"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <thread>
#include <vector>
#include <unistd.h>
using Clock = std::chrono::steady_clock;
static void Check(bool ok) { if (!ok) throw std::runtime_error("assertion_failed"); }
template<class F> static void Until(F ready, int seconds = 20) {
    const auto end = Clock::now() + std::chrono::seconds(seconds);
    while (Clock::now() < end) { if (ready()) return; std::this_thread::sleep_for(std::chrono::milliseconds(20)); }
    throw std::runtime_error("bounded_wait_expired");
}
static std::string Read(const char *path) {
    std::ifstream file(path, std::ios::binary); Check(file.good());
    return {std::istreambuf_iterator<char>(file), std::istreambuf_iterator<char>()};
}
static void Passed(const char *name) { std::cout << "{\"case\":\"" << name << "\",\"result\":\"PASS\"}" << std::endl; }
int main(int argc, char **argv) {
    if (argc != 8) return 2;
    const std::string host = argv[1], user = argv[3], root = argv[6], mode = argv[7];
    const int port = std::stoi(argv[2]);
    SshClient client; std::string stage = "handshake";
    try {
        Check(client.Connect(host, port)); Until([&] { return client.Status().state == "verify"; });
        const auto fingerprint = client.Status().fingerprint;
        std::istringstream fingerprints(argv[5]); std::string trusted; bool matched = false;
        while (std::getline(fingerprints, trusted, ',')) if (trusted == fingerprint) matched = true;
        Check(matched); Passed("trusted-host-fingerprint");
        if (mode == "reject") { client.Disconnect(); Until([&] { return client.Status().state == "idle"; }); Passed("reject-before-authentication"); return 0; }
        stage = "key-authentication";
        std::string key = Read(argv[4]);
        Check(!client.AuthenticateWithKey(user, key, "", "SHA256:wrong-test-fingerprint"));
        Check(client.AuthenticateWithKey(user, key, "", fingerprint));
        volatile char *bytes = key.empty() ? nullptr : &key[0];
        for (size_t i = 0; i < key.size(); ++i) bytes[i] = 0;
        Until([&] { return client.Status().state == "connected" || client.Status().state == "error"; });
        Check(client.Status().state == "connected"); Passed("public-key-authentication");
        const auto id = client.Status().connectionId;
        if (mode == "health200" || mode == "health503") {
            stage = "actual-linux-health";
            Check(client.StartExec("health", root, 101, id));
            Until([&] { return client.GetExecStatus().state != "running"; });
            auto result = client.GetExecStatus();
            Check(result.state == "done" && result.exitCode == 0);
            Check(result.output.find(mode == "health200" ? "200" : "503") != std::string::npos);
            Passed(mode == "health200" ? "actual-linux-health-200" : "actual-linux-health-503");
            client.Disconnect(); Until([&] { return client.Status().state == "idle"; }); return 0;
        }
        if (mode == "system-namespace-denial") {
            stage = "user-service-not-system-recovery";
            Check(client.ConfigureRecovery(root, id));
            Check(client.PrepareRecovery(root, "SHA256:wrong-test-fingerprint", id).empty());
            const auto token = client.PrepareRecovery(root, fingerprint, id); Check(!token.empty());
            Check(client.StartRecovery(token, 102, id));
            Until([&] { return client.GetExecStatus().state != "running"; });
            const auto result = client.GetExecStatus();
            Check(result.state == "done" && result.exitCode != 0);
            Check(!client.StartRecovery(token, 103, id));
            Passed("system-recovery-user-unit-rejected-token-not-replayed");
            client.Disconnect(); Until([&] { return client.Status().state == "idle"; }); return 0;
        }
        auto remote = [&](RemoteAction action, const std::string &path, const std::string &name = "", bool success = true) {
            Check(!client.StartRemote({action, path, name}, id - 1));
            Check(client.StartRemote({action, path, name}, id));
            Until([&] { return client.GetRemoteStatus().state != "running"; });
            const auto result = client.GetRemoteStatus(); Check(result.state == (success ? "succeeded" : "failed")); return result;
        };
        stage = "sftp-directory-management";
        Check(remote(RemoteAction::List, root).entries.size() == 1); // ownership marker
        remote(RemoteAction::MakeDirectory, root + "/目录 space");
        remote(RemoteAction::MakeDirectory, root + "/目录 space", "", false);
        remote(RemoteAction::Rename, root + "/目录 space", "renamed");
        Check(remote(RemoteAction::List, root + "/renamed").entries.empty());
        remote(RemoteAction::RemoveDirectory, root + "/renamed");
        remote(RemoteAction::List, root + "/missing", "", false); Passed("sftp-directory-management");
        stage = "sftp-roundtrip-integrity";
        std::vector<size_t> sizes{0, 1048576};
        if (std::getenv("HARMONY_REMOTE_LARGE")) sizes.push_back(67108864);
        for (const size_t size : sizes) {
            stage = "sftp-roundtrip-" + std::to_string(size);
            FILE *upload = tmpfile(), *download = tmpfile(); Check(upload && download);
            std::vector<unsigned char> block(65536); for (size_t i = 0; i < block.size(); ++i) block[i] = i % 251;
            for (size_t done = 0; done < size; done += block.size()) Check(fwrite(block.data(), 1, block.size(), upload) == block.size());
            fflush(upload); rewind(upload);
            const auto path = root + "/中文 space-" + std::to_string(size) + ".bin";
            auto transfer = [&](bool up, FILE *file, bool success) {
                Check(client.StartTransfer(up, fileno(file), path, id));
                Until([&] { return client.GetTransferStatus().state != "running"; }, 180);
                Check(client.GetTransferStatus().state == (success ? "succeeded" : "failed"));
            };
            transfer(true, upload, true); rewind(upload); transfer(true, upload, false); transfer(false, download, true);
            Check(static_cast<size_t>(ftell(download)) == size); rewind(download);
            for (size_t done = 0; done < size; done += block.size()) {
                std::vector<unsigned char> actual(block.size()); Check(fread(actual.data(), 1, actual.size(), download) == actual.size()); Check(actual == block);
            }
            fclose(upload); fclose(download);
            remote(RemoteAction::Rename, path, "renamed-file"); remote(RemoteAction::RemoveFile, root + "/renamed-file");
            const auto name = "sftp-roundtrip-" + std::to_string(size); Passed(name.c_str());
        }
        Passed("sftp-roundtrip-and-no-overwrite");
        if (mode == "sftp-only") {
            client.Disconnect(); Until([&] { return client.Status().state == "idle"; }); Passed("disconnect-resource-release"); return 0;
        }
        stage = "bounded-exec";
        unsigned request = 100;
        for (const std::string kind : {"monitor", "disks", "processes"}) {
            Check(client.StartExec(kind, "", ++request, id));
            Until([&] { return client.GetExecStatus().state != "running"; });
            const auto status = client.GetExecStatus(); Check(status.state == "done" && status.exitCode == 0 && !status.output.empty());
        }
        Check(!client.StartExec("shell", "id", ++request, id)); Passed("actual-linux-monitor-disks-processes-and-shell-rejection");
        stage = "pty"; Check(client.TerminalCommand("open", "", 80, 24, id));
        Until([&] { return client.ReadTerminal(id).state == "open"; });
        Check(client.TerminalCommand("write", "printf 'HARMONY_%s\\n' 'PTY_OK'\n", 0, 0, id));
        std::string output; Until([&] { output += client.ReadTerminal(id).output; return output.find("HARMONY_PTY_OK") != std::string::npos; });
        Check(client.TerminalCommand("close", "", 0, 0, id)); Passed("actual-openssh-pty");
        client.Disconnect(); Until([&] { return client.Status().state == "idle"; }); Passed("disconnect-resource-release");
        return 0;
    } catch (...) {
        client.Disconnect(); std::cout << "{\"case\":\"" << stage << "\",\"result\":\"FAIL\"}" << std::endl; return 1;
    }
}
