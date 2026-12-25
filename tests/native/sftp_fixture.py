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

class Server(paramiko.ServerInterface):
    def __init__(self, sftp_enabled):
        self.attempts = 0
        self.sftp_enabled = sftp_enabled
    def check_channel_request(self, kind, chanid):
        if self.sftp_enabled and kind == 'session':
            return paramiko.OPEN_SUCCEEDED
        return paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED
    def get_allowed_auths(self, username):
        return 'password'
    def check_auth_password(self, username, password):
        self.attempts += 1
        return paramiko.AUTH_SUCCESSFUL if (username, password) == ('tester', 'secret') else paramiko.AUTH_FAILED

class SlowFile(paramiko.SFTPHandle):
    def stat(self):
        stream = getattr(self, 'readfile', None) or self.writefile
        return paramiko.SFTPAttributes.from_stat(os.fstat(stream.fileno()))

    def read(self, offset, length):
        time.sleep(0.02)
        return super().read(offset, length)

    def write(self, offset, data):
        delay_file = getattr(self, 'delay_file', None)
        delay = .8 if delay_file and delay_file.read_text().strip() == 'slow' else .02
        time.sleep(delay)
        return super().write(offset, data)


class SftpFixture(paramiko.SFTPServerInterface):
    def __init__(self, server, root, delay_file=None):
        super().__init__(server)
        self.root = root.resolve()
        self.delay_file = delay_file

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
            handle.delay_file = self.delay_file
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
