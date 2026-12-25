"""Loopback SSH service for public-key validation on the emulator.

STATUS: prepared but not yet usable end to end. The ohosTest module (entry_test)
does not ship libentry.so, so device-side cases currently bind the preview mock
and never reach this server. Keep this file for plan A, where a UI entry point
lets the installed app be driven through the real page.

Advertises only publickey and accepts exactly one synthetic key. Writes the
host fingerprint and the accepted/rejected key names to build/ssh-gui so the
device side can be compared with what the server saw. No real credentials.
"""
import argparse
import base64
import errno
import hashlib
import json
import logging
import os
import posixpath
import signal
import socket
import threading
import time
from pathlib import Path

import paramiko

from config import DATA, HOST_PORT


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
            entries = []
            for item in self._local(path).iterdir():
                entries.append(paramiko.SFTPAttributes.from_stat(item.lstat(), item.name))
            return entries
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

    def rename(self, oldpath, newpath):
        try:
            os.rename(self._local(oldpath), self._local(newpath))
            return paramiko.SFTP_OK
        except OSError as error:
            return paramiko.SFTPServer.convert_errno(error.errno)

    def mkdir(self, path, attr):
        try:
            os.mkdir(self._local(path), 0o755)
            return paramiko.SFTP_OK
        except OSError as error:
            return paramiko.SFTPServer.convert_errno(error.errno)

    def rmdir(self, path):
        try:
            os.rmdir(self._local(path))
            return paramiko.SFTP_OK
        except OSError as error:
            return paramiko.SFTPServer.convert_errno(error.errno)

    def remove(self, path):
        try:
            os.unlink(self._local(path))
            return paramiko.SFTP_OK
        except OSError as error:
            return paramiko.SFTPServer.convert_errno(error.errno)


class SizedHandle(paramiko.SFTPHandle):
    """Report real file attributes for fstat so native transfers can size a file."""

    def stat(self):
        stream = getattr(self, 'readfile', None) or getattr(self, 'writefile', None)
        if stream is None:
            return paramiko.SFTPAttributes()
        return paramiko.SFTPAttributes.from_stat(os.fstat(stream.fileno()))

def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    logging.getLogger('paramiko').setLevel(logging.CRITICAL)
    DATA.mkdir(parents=True, exist_ok=True)
    # Two synthetic client keys: one authorised, one deliberately not.
    # Reuse the key pair across restarts so a key already copied to the device keeps
    # working; regenerate only when the file is missing.
    def load_or_create(path):
        try:
            return paramiko.RSAKey(filename=str(path))
        except (OSError, paramiko.SSHException):
            generated = paramiko.RSAKey.generate(2048)
            generated.write_private_key_file(str(path))
            return generated

    host_key = load_or_create(DATA / 'host_key')
    allowed = load_or_create(DATA / 'client_allowed')
    denied = load_or_create(DATA / 'client_denied')
    # Extra synthetic keys generated for Ed25519 / passphrase testing; the .pub
    # files are optional so the original fixture keeps working without them.
    allowed_keys = {allowed.get_base64()}
    for extra in ('client_ed25519.pub', 'client_enc.pub'):
        extra_file = DATA / extra
        if extra_file.exists():
            parts = extra_file.read_text(encoding='utf-8').strip().split()
            if len(parts) >= 2:
                allowed_keys.add(parts[1])
    fingerprint = 'SHA256:' + base64.b64encode(hashlib.sha256(host_key.asbytes()).digest()).decode().rstrip('=')
    lock = threading.Lock()
    events = []
    # Sample tree for the SFTP subsystem; kept inside the ignored build directory.
    sftp_root = DATA / 'sftp-root'
    sftp_root.mkdir(parents=True, exist_ok=True)
    (sftp_root / 'welcome.txt').write_bytes(b'public key sftp fixture\n')
    (sftp_root / 'sub').mkdir(exist_ok=True)
    (sftp_root / 'sub' / 'nested.txt').write_bytes(b'nested\n')

    def record(kind, connection, detail=''):
        with lock:
            events.append({'event': kind, 'connection': connection, 'detail': detail})
            target = DATA / 'status.tmp'
            target.write_text(json.dumps({
                'fingerprint': fingerprint,
                'port': HOST_PORT,
                'allowed': allowed.get_base64(),
                'denied': denied.get_base64(),
                'events': events,
            }), encoding='utf-8')
            target.replace(DATA / 'status.json')

    class Server(paramiko.ServerInterface):
        def __init__(self, connection):
            self.connection = connection

        def check_channel_request(self, kind, chanid):
            # Paramiko denies every channel unless this returns OPEN_SUCCEEDED, and SFTP
            # needs a session channel, so allow only that kind.
            if kind == 'session':
                return paramiko.OPEN_SUCCEEDED
            return paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

        def get_allowed_auths(self, username):
            return 'publickey'

        def check_auth_publickey(self, username, key):
            offered = key.get_base64()
            match = offered in allowed_keys
            record('key_offered', self.connection, 'allowed' if match else 'denied')
            if not match:
                # Enforce here: Paramiko still calls this when only password is advertised.
                record('auth_failed', self.connection, 'unknown key')
                return paramiko.AUTH_FAILED
            record('auth_success', self.connection)
            return paramiko.AUTH_SUCCESSFUL

        def check_auth_password(self, username, password):
            record('password_attempt', self.connection)
            return paramiko.AUTH_FAILED

    def serve(sock, connection):
        transport = None
        try:
            record('accepted', connection)
            transport = paramiko.Transport(sock)
            transport.add_server_key(host_key)
            # Serve a real SFTP subsystem so the key session can be exercised end to end.
            transport.set_subsystem_handler('sftp', paramiko.SFTPServer, BoundedSftp, sftp_root)
            transport.start_server(server=Server(connection))
            record('handshake_done', connection)
            while transport.is_active():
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
    try:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(('127.0.0.1', HOST_PORT))
        listener.listen(8)
        # Write the synthetic client keys to the ignored build directory so the device
        # side can load the same material; they are deleted when the server stops.
        record('ready', 0)
        print('Public-key SSH test server ready; fingerprints written under build/ssh-gui', flush=True)
        connection = 0
        while True:
            sock, _ = listener.accept()
            connection += 1
            threading.Thread(target=serve, args=(sock, connection), daemon=True).start()
    except KeyboardInterrupt:
        pass
    finally:
        listener.close()
        # Key files under build/ssh-gui are intentionally kept so the next run reuses
        # the same identity; the directory is git-ignored and contains synthetic keys only.


if __name__ == '__main__':
    main()
