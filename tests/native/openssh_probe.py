"""Cross-machine OpenSSH fixture probe, not an application acceptance test."""
import argparse
import base64
import getpass
import hashlib
import json
import logging
import secrets
import socket
import paramiko


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('host', 'user', 'fingerprint', 'root'):
        p.add_argument('--' + name, required=True)
    p.add_argument('--port', type=int, default=22)
    a = p.parse_args()
    if not a.root.startswith('/') or '..' in a.root.split('/') or not 0 < a.port < 65536:
        p.error('An absolute dedicated root and valid port are required')
    logging.getLogger('paramiko').setLevel(logging.CRITICAL)
    transport = paramiko.Transport(socket.create_connection((a.host, a.port), timeout=15))
    sftp = None
    run = a.root.rstrip('/') + '/harmonyscp-' + secrets.token_hex(12)
    owned = False
    try:
        transport.start_client(timeout=15)
        actual = 'SHA256:' + base64.b64encode(hashlib.sha256(transport.get_remote_server_key().asbytes()).digest()).decode().rstrip('=')
        if not secrets.compare_digest(actual, a.fingerprint):
            raise RuntimeError('Fingerprint mismatch; authentication refused')
        transport.auth_timeout = 15
        transport.auth_password(a.user, getpass.getpass('Test password: '))
        sftp = paramiko.SFTPClient.from_transport(transport)
        sftp.get_channel().settimeout(20)
        sftp.mkdir(run)
        owned = True
        for name, data in [('empty', b''), ('中文 空格.bin', bytes(range(256)) * 4096)]:
            path = run + '/' + name
            with sftp.open(path, 'wx') as stream:
                stream.write(data)
            with sftp.open(path, 'rb') as stream:
                assert hashlib.sha256(stream.read()).digest() == hashlib.sha256(data).digest()
            try:
                with sftp.open(path, 'wx'):
                    pass
            except OSError:
                pass
            else:
                raise AssertionError('Exclusive creation did not protect existing file')
            sftp.rename(path, path + '.renamed')
            sftp.remove(path + '.renamed')
        sftp.mkdir(run + '/目录')
        assert sftp.listdir(run + '/目录') == []
        sftp.rmdir(run + '/目录')
        print(json.dumps({'fixture_probe': 'PASS', 'application_acceptance': 'NOT_RUN'}))
    except Exception:
        print(json.dumps({'fixture_probe': 'FAIL', 'reason': 'Connection or fixture check failed; sensitive details suppressed'}))
        raise SystemExit(1) from None
    finally:
        try:
            if owned:
                sftp.rmdir(run)  # Never recursively delete unexpected server files.
        finally:
            if sftp:
                sftp.close()
            transport.close()


if __name__ == '__main__':
    main()
