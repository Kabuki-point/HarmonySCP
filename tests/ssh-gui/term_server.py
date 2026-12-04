"""Loopback-only SSH service with synthetic credentials; stop with Ctrl+C."""
import argparse
import base64
import hashlib
import json
import logging
import errno
import os
import posixpath
import secrets
import signal
import socket
import threading
import time
from pathlib import Path

import paramiko

from config import DATA, HOST_PORT


class SizedHandle(paramiko.SFTPHandle):
    """Report the real file attributes for fstat; the base handle returns none."""

    def stat(self):
        stream = getattr(self, 'readfile', None) or getattr(self, 'writefile', None)
        if stream is None:
            return paramiko.SFTPAttributes()
        return paramiko.SFTPAttributes.from_stat(os.fstat(stream.fileno()))


class BoundedSftp(paramiko.SFTPServerInterface):
    """Expose only the prepared sample directory; never the host filesystem."""

    def __init__(self, server, root):
        super().__init__(server)
        self.root = Path(root).resolve()

    def _local(self, path):
        target = (self.root / posixpath.normpath(path).lstrip('/')).resolve()
        if target != self.root and not target.is_relative_to(self.root):
            raise PermissionError(errno.EACCES, 'outside test root')
        return target

    def list_folder(self, path):
        try:
            return [paramiko.SFTPAttributes.from_stat(item.lstat(), item.name)
                    for item in self._local(path).iterdir()]
        except OSError as error:
            return paramiko.SFTPServer.convert_errno(error.errno)

    def stat(self, path):
        try:
            return paramiko.SFTPAttributes.from_stat(self._local(path).stat())
        except OSError as error:
            return paramiko.SFTPServer.convert_errno(error.errno)

    def lstat(self, path):
        try:
            return paramiko.SFTPAttributes.from_stat(self._local(path).lstat())
        except OSError as error:
            return paramiko.SFTPServer.convert_errno(error.errno)

    def open(self, path, flags, attr):
        try:
            descriptor = os.open(self._local(path), flags, 0o600)
            stream = os.fdopen(descriptor, 'wb' if flags & os.O_WRONLY else 'rb')
            handle = SizedHandle(flags)
            handle.writefile = stream if flags & os.O_WRONLY else None
            handle.readfile = None if flags & os.O_WRONLY else stream
            return handle
        except OSError as error:
            return paramiko.SFTPServer.convert_errno(error.errno)


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    logging.getLogger('paramiko').setLevel(logging.CRITICAL)
    DATA.mkdir(parents=True, exist_ok=True)
    credential_file = DATA / 'credentials.json'
    if credential_file.exists():
        raise RuntimeError('Test credentials already exist; stop any previous test server before removing them')
    key = paramiko.RSAKey.generate(2048)
    fingerprint = 'SHA256:' + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')
    credentials = {'username': 'emulator_tester', 'password': secrets.token_hex(12)}
    lock = threading.Lock()
    events = []
    # Sample tree for the SFTP subsystem, kept inside the ignored build directory.
    sftp_root = DATA / 'sftp-root'
    sftp_root.mkdir(parents=True, exist_ok=True)
    (sftp_root / 'welcome.txt').write_bytes(b'terminal handover fixture\n')
    (sftp_root / 'sub').mkdir(exist_ok=True)

    def record(kind, connection, detail=''):
        with lock:
            events.append({'event': kind, 'connection': connection, 'detail': detail})
            temporary = DATA / 'status.tmp'
            temporary.write_text(json.dumps({'fingerprint': fingerprint, 'port': HOST_PORT, 'events': events}), encoding='utf-8')
            temporary.replace(DATA / 'status.json')

    class Server(paramiko.ServerInterface):
        def __init__(self, connection):
            self.connection = connection

        def check_channel_request(self, kind, chanid):
            return paramiko.OPEN_SUCCEEDED if kind == 'session' else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

        def check_channel_pty_request(self, channel, term, width, height, pixelwidth, pixelheight, modes):
            record('pty_request', self.connection)
            return True

        def check_channel_window_change_request(self, channel, width, height, pixelwidth, pixelheight):
            # Record every resize so the device report can be compared with what arrived.
            record('resize', self.connection, f'{width}x{height}')
            return True

        def check_channel_shell_request(self, channel):
            record('shell_request', self.connection)
            # Spawn the reader only after Paramiko finishes dispatching this request.
            # Starting it inside the handler races the channel state machine and the
            # channel is torn down on the next window-change message.
            self.pending_shell = channel
            threading.Timer(0.05, self._start_shell, args=(channel,)).start()
            return True

        def _start_shell(self, channel):
            prompt = b'\x1b[32mterm-test\x1b[0m$ '
            buffer = bytearray()

            def run():
                try:
                    channel.sendall(prompt)
                    while True:
                        data = channel.recv(1024)
                        if not data:
                            break
                        for byte in data:
                            if byte in (0x0d, 0x0a):
                                channel.sendall(b'\r\n')
                                if buffer.strip():
                                    channel.sendall(b'ran: ' + bytes(buffer) + b'\r\n')
                                buffer.clear()
                                record('input', self.connection)
                                channel.sendall(prompt)
                            elif byte in (0x7f, 0x08):
                                if buffer:
                                    buffer.pop()
                                    channel.sendall(b'\b \b')
                            elif byte == 0x03:
                                channel.sendall(b'^C\r\n')
                                buffer.clear()
                                channel.sendall(prompt)
                            else:
                                buffer.append(byte)
                                channel.sendall(bytes([byte]))
                except Exception:
                    pass
                finally:
                    try:
                        channel.close()
                    except Exception:
                        pass

            threading.Thread(target=run, daemon=True).start()

        def get_allowed_auths(self, username):
            return 'password'

        def check_auth_password(self, username, password):
            record('password_attempt', self.connection)
            valid = username == credentials['username'] and secrets.compare_digest(password, credentials['password'])
            record('auth_success' if valid else 'auth_failed', self.connection)
            return paramiko.AUTH_SUCCESSFUL if valid else paramiko.AUTH_FAILED

    def serve(sock, connection):
        transport = None
        try:
            mode = (DATA / 'mode').read_text(encoding='utf-8').strip()
            record('accepted', connection)
            if mode == 'stall':
                sock.settimeout(20)
                while sock.recv(4096):
                    pass
                return
            transport = paramiko.Transport(sock)
            transport.add_server_key(key)
            transport.set_subsystem_handler('sftp', paramiko.SFTPServer, BoundedSftp, sftp_root)
            transport.start_server(server=Server(connection))
            record('handshake_done', connection)
            while transport.is_active():
                if mode == 'remote-close' and transport.is_authenticated():
                    time.sleep(1)
                    record('server_close', connection)
                    break
                time.sleep(0.05)
        except (EOFError, OSError, paramiko.SSHException):
            record('transport_ended', connection)
        finally:
            if transport:
                transport.close()
            sock.close()
            record('closed', connection)

    def stop(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    listener = socket.socket()
    created_credentials = False
    try:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(('127.0.0.1', HOST_PORT))
        listener.listen(8)
        # Create with restrictive permissions before writing the random test password.
        fd = os.open(credential_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        created_credentials = True
        with os.fdopen(fd, 'w', encoding='utf-8') as output:
            json.dump(credentials, output)
        (DATA / 'mode').write_text('normal', encoding='utf-8')
        record('ready', 0)
        print('Loopback SSH test server ready; credentials are not logged', flush=True)
        connection = 0
        while True:
            sock, _ = listener.accept()
            connection += 1
            threading.Thread(target=serve, args=(sock, connection), daemon=True).start()
    except KeyboardInterrupt:
        pass
    finally:
        listener.close()
        if created_credentials:
            credential_file.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
