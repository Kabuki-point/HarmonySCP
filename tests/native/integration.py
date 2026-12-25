"""Local Native SSH/SFTP integration runner."""
from sftp_fixture import *

class ReconnectServer(Server):
    def check_auth_password(self, username, password):
        if username == 'other' and self.attempts == 1:
            username = 'tester'
        return super().check_auth_password(username, password)


for mode in ('reconnect', 'ok', 'bad', 'reject', 'remote-close', 'stall', 'refused', 'sftp', 'no-sftp'):
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
    server = ReconnectServer(True) if mode == 'reconnect' else Server(mode in ('sftp', 'no-sftp'))
    stop = threading.Event()
    temporary = tempfile.TemporaryDirectory() if mode in ('sftp', 'reconnect') else None

for mode in ('ok', 'bad', 'reject', 'remote-close', 'stall', 'refused', 'sftp', 'terminal',
             'pubkey-ok', 'pubkey-wrong', 'pubkey-encrypted', 'pubkey-password-only', 'pubkey-terminal'):
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
    key_mode = mode.startswith('pubkey')
    terminal_enabled = mode in ('terminal', 'pubkey-terminal')
    sftp_enabled = mode == 'sftp' or terminal_enabled
    auth_mode = 'publickey' if key_mode and mode != 'pubkey-password-only' else 'password'
    server = Server(sftp_enabled, terminal_enabled, auth_mode)
    stop = threading.Event()
    temporary = tempfile.TemporaryDirectory() if sftp_enabled else None
    keyring = None
    if temporary:
        root = Path(temporary.name)
    if mode == 'reconnect':
        foreign = root / '.harmonyscp-foreign.part'
        foreign.write_bytes(b'keep')
    if mode == 'sftp':
        work = root / 'work'
        work.mkdir()
        (work / 'keep.txt').write_bytes(b'keep')
        (work / 'link').symlink_to('keep.txt')
        for folder, count in [('boundary', 5000), ('too-many', 5001)]:
            (root / folder).mkdir()
            for index in range(count):
                (root / folder / str(index)).touch()
        (root / 'large.bin').write_bytes(b'x' * (2 * 1024 * 1024))
    def serve_once(attempt):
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
                if mode in ('sftp', 'reconnect'):
                    transport.set_subsystem_handler('sftp', paramiko.SFTPServer, SftpFixture, root)
                transport.start_server(server=server)
                while not stop.wait(0.02) and transport.is_active():
                    if mode == 'reconnect' and attempt == 0:
                        if any(p != foreign and p.stat().st_size > 0 for p in root.glob('*.part')):
                            transport.close()
                            break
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
                    if mode == 'remote-close' and transport.is_authenticated():
                        time.sleep(0.2)
                        transport.close()
        except (EOFError, OSError, paramiko.SSHException):
            pass
        finally:
            if transport: transport.close()
            if connection: connection.close()
    def serve():
        for attempt in range(3 if mode == 'reconnect' else 1):
            if stop.is_set():
                break
            serve_once(attempt)
    if mode == 'refused':
        listener.close()
        thread = None
    else:
        listener.listen(2)
        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
    try:
        subprocess.run([sys.argv[1], str(port), mode, fingerprint], check=True, timeout=60)
        if mode in ('reject', 'stall', 'refused'):
            assert server.attempts == 0, 'Password sent before trust approval'
        elif mode in ('ok', 'bad', 'remote-close', 'sftp', 'no-sftp'):
            assert server.attempts == 1, 'Unexpected authentication attempt count'
        if mode == 'reconnect':
            assert server.attempts == 3
            assert foreign.read_bytes() == b'keep'
            assert (root / 'retry.bin').read_bytes() == b'retry'
            assert list(root.glob('*.part')) == [foreign]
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
        if terminal_enabled:
            assert server.pty_requests == [(b'xterm-256color', 42, 24)] + [(b'xterm-256color', 80, 24)] * 3
            assert server.window_changes == [(120, 36)]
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
print('Reconnect cleanup, 6 SSH scenarios, SFTP transfer/management/boundary/cancellation checks and missing-subsystem check passed')
        if keyring: keyring.cleanup()
print('SSH password and public key authentication, SFTP and PTY checks completed')
