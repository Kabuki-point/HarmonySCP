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
