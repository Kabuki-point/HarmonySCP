"""Local-only SSH integration server. Run with a Python env containing paramiko.
Usage: python integration.py /absolute/path/to/ssh_client_test
Test credentials below are synthetic and only accepted on loopback.
"""
import base64
import hashlib
import errno
import logging
import os
import posixpath
from queue import Empty, Queue
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import paramiko

logging.getLogger('paramiko').setLevel(logging.CRITICAL)
key = paramiko.RSAKey.generate(2048)
fingerprint = 'SHA256:' + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')
# One authorised client key per run; the public halves are handed to the client under test
# as OpenSSH files inside a temporary directory that is removed after the run.
client_key = paramiko.RSAKey.generate(2048)
other_key = paramiko.RSAKey.generate(2048)
CLIENT_PASSPHRASE = 'test-passphrase-9f2'
client_pubkey = client_key.get_name() + ' ' + client_key.get_base64()

class Server(paramiko.ServerInterface):
    def __init__(self, sftp_enabled, terminal_enabled, auth_mode, mode=''):
        self.attempts = 0
        self.key_attempts = 0
        self.sftp_enabled = sftp_enabled
        self.terminal_enabled = terminal_enabled
        self.auth_mode = auth_mode
        self.shells = Queue()
        self.pty_requests = []
        self.window_changes = []
        self.mode = mode
        self.execs = Queue()
        self.commands = []
        self.service_active = False
        self.starts = 0

    def check_channel_request(self, kind, chanid):
        if self.sftp_enabled and kind == 'session':
            return paramiko.OPEN_SUCCEEDED
        return paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED
    def get_allowed_auths(self, username):
        return self.auth_mode
    def check_auth_password(self, username, password):
        self.attempts += 1
        if self.auth_mode == 'password' and (username, password) == ('tester', 'secret'):
            return paramiko.AUTH_SUCCESSFUL
        return paramiko.AUTH_FAILED
    def check_auth_publickey(self, username, server_key):
        self.key_attempts += 1
        # Paramiko calls this even when only password is advertised, so enforce the
        # advertised method here; otherwise a key-only client would wrongly succeed.
        if self.auth_mode == 'password':
            return paramiko.AUTH_FAILED
        if username != 'tester':
            return paramiko.AUTH_FAILED
        return paramiko.AUTH_SUCCESSFUL if server_key.asbytes() == client_key.asbytes() else paramiko.AUTH_FAILED

    def check_channel_pty_request(self, channel, term, width, height, pixelwidth, pixelheight, modes):
        self.pty_requests.append((term, width, height))
        return self.terminal_enabled and width != 42

    def check_channel_shell_request(self, channel):
        if not self.terminal_enabled:
            return False
        self.shells.put(channel)
        return True

    def check_channel_window_change_request(self, channel, width, height, pixelwidth, pixelheight):
        self.window_changes.append((width, height))
        return self.terminal_enabled

    def check_channel_exec_request(self, channel, command):
        if not self.mode.startswith('ops') or self.mode == 'ops-denied':
            return False
        self.commands.append(command.decode('utf-8'))
        self.execs.put((channel, command.decode('utf-8')))
        return True


def exec_fixture(server, channel, command):
    """Return bounded deterministic SSH exec data; never run submitted shell text."""
    try:
        channel.settimeout(8)
        if server.mode == 'ops-timeout':
            time.sleep(7)
            return
        if server.mode == 'ops-overflow':
            channel.sendall(b'x' * 70000)
            channel.send_exit_status(0)
            return
        if "systemctl --no-ask-password start" in command:
            if not server.service_active:
                server.starts += 1
                server.service_active = True
                channel.sendall(b'__RECOVERY__\nstart_requested\n')
            else:
                channel.sendall(b'__RECOVERY__\nalready_active\n')
        elif 'head -n 1 /proc/stat' in command:
            channel.sendall(b'__OS__\nLinux\n__CPU__\ncpu  100 0 30 870 0 0 0 0 0 0\n'
                            b'__MEM__\nMemTotal: 1000 kB\nMemAvailable: 700 kB\n'
                            b'__NET__\n eth0: 1000 0 0 0 0 0 0 0 2000 0 0 0 0 0 0 0\n')
        elif 'df -Pk' in command:
            channel.sendall(b'__DISKS__\nFilesystem 1024-blocks Used Available Capacity Mounted on\n'
                            b'/dev/a 10000 2000 8000 20% /\n/dev/b 20000 18000 2000 90% /data\n')
        elif 'journalctl' in command:
            if 'slow.service' in command:
                time.sleep(1)
            channel.send_stderr(b'No journal files were opened due to insufficient permissions.\n')
            channel.send_exit_status(1)
            return
        elif 'curl ' in command:
            channel.sendall(b'200\n')
        elif 'systemctl ' in command:
            if 'unsupported.service' in command:
                channel.sendall(b'HARMONY_UNSUPPORTED_SYSTEMD\n')
                channel.send_exit_status(69)
                return
            active = b'active' if server.service_active else b'inactive'
            channel.sendall(b'LoadState=loaded\nActiveState=' + active + b'\nSubState=dead\nCanStart=yes\n')
        elif 'ps -eo' in command:
            channel.sendall(b'__CPU_PROCESSES__\n123 90.0 1.0 synthetic-worker\n'
                            b'__MEMORY_PROCESSES__\n456 1.0 50.0 synthetic-cache\n')
        else:
            raise AssertionError('Unexpected fixed command')
        channel.send_exit_status(0)
    except (EOFError, OSError):
        pass
    finally:
        channel.close()


def echo_shell(channel):
    """Deterministic byte echo. No commands are executed by the fixture."""
    pending = bytearray()
    try:
        channel.settimeout(8)
        channel.sendall(b'fixture-ready\r\n')
        while data := channel.recv(4096):
            pending.extend(data)
            while b'\r' in pending:
                end = pending.index(b'\r') + 1
                line = bytes(pending[:end])
                del pending[:end]
                if line == b'fixture-exit\r':
                    channel.sendall(b'x' * 40000 + b'fixture-end')
                    channel.shutdown_write()
                    return
                channel.sendall(line)
    except (EOFError, OSError):
        pass
    finally:
        channel.close()


class SlowFile(paramiko.SFTPHandle):
    def stat(self):
        stream = getattr(self, 'readfile', None) or self.writefile
        return paramiko.SFTPAttributes.from_stat(os.fstat(stream.fileno()))

    def read(self, offset, length):
        time.sleep(0.02)
        return super().read(offset, length)

    def write(self, offset, data):
        time.sleep(0.02)
        return super().write(offset, data)


class SftpFixture(paramiko.SFTPServerInterface):
    def __init__(self, server, root):
        super().__init__(server)
        self.root = root.resolve()

    def canonicalize(self, path):
        return posixpath.normpath(path if path.startswith('/') else '/work/' + path)

    def local(self, path):
        if '..' in path.split('/') or path.startswith('/denied'):
            raise PermissionError(errno.EACCES, 'Path is outside the test fixture')
        local = self.root / path.lstrip('/')
        if not local.parent.resolve().is_relative_to(self.root) and local != self.root:
            raise PermissionError(errno.EACCES, 'Path is outside the test fixture')
        return local

    def list_folder(self, path):
        try:
            result = []
            for item in self.local(path).iterdir():
                entry = paramiko.SFTPAttributes.from_stat(item.lstat(), item.name)
                result.append(entry)
            return result
        except OSError as error:
            return paramiko.SFTPServer.convert_errno(error.errno)

    def lstat(self, path):
        try:
            return paramiko.SFTPAttributes.from_stat(self.local(path).lstat())
        except OSError as error:
            return paramiko.SFTPServer.convert_errno(error.errno)

    def mkdir(self, path, attr):
        try:
            self.local(path).mkdir(mode=attr.st_mode)
            return paramiko.SFTP_OK
        except OSError as error:
            return paramiko.SFTPServer.convert_errno(error.errno)

    def rmdir(self, path):
        try:
            self.local(path).rmdir()
            return paramiko.SFTP_OK
        except OSError as error:
            return paramiko.SFTPServer.convert_errno(error.errno)

    def open(self, path, flags, attr):
        try:
            fd = os.open(self.local(path), flags, 0o600)
            writing = bool(flags & os.O_WRONLY)
            stream = os.fdopen(fd, 'wb' if writing else 'rb')
            handle = SlowFile(flags)
            if writing:
                handle.writefile = stream
            else:
                handle.readfile = stream
            return handle
        except OSError as error:
            return paramiko.SFTPServer.convert_errno(error.errno)

    def stat(self, path):
        try:
            return paramiko.SFTPAttributes.from_stat(self.local(path).stat())
        except OSError as error:
            return paramiko.SFTPServer.convert_errno(error.errno)

    def rename(self, oldpath, newpath):
        try:
            old = self.local(oldpath)
            new = self.local(newpath)
            if old.is_dir():
                if os.path.lexists(new):
                    raise FileExistsError(errno.EEXIST, 'Destination already exists')
                old.rename(new)
            else:
                os.link(old, new)
                old.unlink()
            return paramiko.SFTP_OK
        except OSError as error:
            return paramiko.SFTPServer.convert_errno(error.errno)

    def remove(self, path):
        try:
            self.local(path).unlink()
            return paramiko.SFTP_OK
        except OSError as error:
            return paramiko.SFTPServer.convert_errno(error.errno)


for mode in ('ok', 'bad', 'reject', 'remote-close', 'stall', 'refused', 'sftp', 'terminal',
             'pubkey-ok', 'pubkey-wrong', 'pubkey-encrypted', 'pubkey-password-only', 'pubkey-terminal',
             'ops', 'ops-denied', 'ops-timeout', 'ops-overflow'):
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
    key_mode = mode.startswith('pubkey')
    terminal_enabled = mode in ('terminal', 'pubkey-terminal', 'ops')
    sftp_enabled = mode == 'sftp' or terminal_enabled or mode.startswith('ops')
    auth_mode = 'publickey' if key_mode and mode != 'pubkey-password-only' else 'password'
    server = Server(sftp_enabled, terminal_enabled, auth_mode, mode)
    stop = threading.Event()
    temporary = tempfile.TemporaryDirectory() if sftp_enabled else None
    keyring = None
    if temporary:
        root = Path(temporary.name)
        work = root / 'work'
        work.mkdir()
        (work / 'keep.txt').write_bytes(b'keep')
        (root / 'large.bin').write_bytes(b'x' * (2 * 1024 * 1024))
        # Creating a symlink needs SeCreateSymbolicLinkPrivilege or Developer Mode on Windows;
        # skip this mode with a clear message instead of failing the whole run.
        if mode == 'sftp':
            try:
                (work / 'link').symlink_to('keep.txt')
            except (OSError, NotImplementedError):
                temporary.cleanup()
                listener.close()
                print('SKIP sftp: symlink creation is not permitted on this host')
                continue
    if key_mode:
        keyring = tempfile.TemporaryDirectory()
        directory = Path(keyring.name)
        client_key.write_private_key_file(str(directory / 'id_rsa'))
        (directory / 'id_rsa.pub').write_text(client_pubkey + '\n', encoding='utf-8')
        other_key.write_private_key_file(str(directory / 'id_other'))
        # The encrypted variant must be the same authorised key, so the passphrase path is what
        # is under test rather than the authorisation list.
        client_key.write_private_key_file(str(directory / 'id_encrypted'), password=CLIENT_PASSPHRASE)
    def serve():
        transport = None
        connection = None
        try:
            connection, _ = listener.accept()
            if mode == 'stall':
                stop.wait(5)
            else:
                transport = paramiko.Transport(connection)
                transport.add_server_key(key)
                if temporary:
                    transport.set_subsystem_handler('sftp', paramiko.SFTPServer, SftpFixture, root)
                transport.start_server(server=server)
                while not stop.wait(0.02) and transport.is_active():
                    try:
                        shell = server.shells.get_nowait()
                    except Empty:
                        pass
                    else:
                        threading.Thread(target=echo_shell, args=(shell,), daemon=True).start()
                    try:
                        exec_channel, command = server.execs.get_nowait()
                    except Empty:
                        pass
                    else:
                        threading.Thread(target=exec_fixture, args=(server, exec_channel, command), daemon=True).start()
                    if mode == 'remote-close' and transport.is_authenticated():
                        time.sleep(0.2)
                        transport.close()
        except (EOFError, OSError, paramiko.SSHException):
            pass
        finally:
            if transport: transport.close()
            if connection: connection.close()
    if mode == 'refused':
        listener.close()
        thread = None
    else:
        listener.listen(2)
        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
    try:
        argument = [sys.argv[1], str(port), mode, fingerprint]
        if keyring:
            argument += [keyring.name, CLIENT_PASSPHRASE]
        subprocess.run(argument, check=True, timeout=30)
        if mode in ('reject', 'stall', 'refused'):
            assert server.attempts == 0 and server.key_attempts == 0, 'Credentials sent before trust approval'
        elif mode in ('ok', 'bad', 'remote-close', 'sftp', 'terminal'):
            assert server.attempts == 1, 'Unexpected authentication attempt count'
        elif mode in ('pubkey-ok', 'pubkey-encrypted', 'pubkey-terminal'):
            assert server.key_attempts >= 1 and server.attempts == 0, 'Key authentication did not reach the server'
        elif mode == 'pubkey-wrong':
            assert server.key_attempts == 1, 'Unexpected key attempt count'
        elif mode == 'pubkey-password-only':
            # The server advertises password only; the key attempt is refused and no
            # password is offered by a key-only client.
            assert server.key_attempts >= 1 and server.attempts == 0, 'Unexpected attempt on password-only server'
        if terminal_enabled and mode != 'ops':
            assert server.pty_requests == [(b'xterm-256color', 42, 24)] + [(b'xterm-256color', 80, 24)] * 3
            assert server.window_changes == [(120, 36)]
        if mode == 'ops':
            assert server.starts == 1, 'Recovery action replayed or was not executed'
            assert not any('secret' in item for item in server.commands)
            assert server.pty_requests == [(b'xterm-256color', 80, 24)]
        if mode == 'sftp':
            expected = bytes(i % 251 for i in range(180000))
            assert (root / '文件 with spaces.bin').read_bytes() == expected
            assert (root / 'after-cancel').read_bytes() == expected
            assert (root / 'empty').stat().st_size == 0
            assert not (root / 'cancelled').exists()
            assert sorted(item.name for item in work.iterdir()) == ['keep.txt', 'link']
            assert (work / 'keep.txt').read_bytes() == b'keep'
            assert (work / 'link').is_symlink()
            assert not list(root.glob('.harmonyscp-*.part'))
    finally:
        stop.set()
        listener.close()
        if thread: thread.join(timeout=2)
        if temporary: temporary.cleanup()
        if keyring: keyring.cleanup()
print('SSH password/public key, SFTP, PTY, bounded exec and recovery fixture checks completed')
