"""Run local Native + real simulator SFTP/SSH GUI tests in an isolated directory."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

from config import BUNDLE, DEVICE_PORT, HOST_PORT, ROOT, hdc


GUI_CASES = ('management', 'failures', 'save-picker', 'upload', 'cancel-upload',
             'cancel-download', 'background', 'interrupted', 'empty-large',
             'upload-interrupted', 'upload-background', 'no-sftp')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native-client', type=Path, required=True)
    parser.add_argument('--gui-cases', nargs='+', choices=GUI_CASES, default=GUI_CASES)
    parser.add_argument('--skip-ssh-regression', action='store_true', help='Targeted reruns only')
    args = parser.parse_args()
    if not args.native_client.is_file():
        parser.error('Build the Native test binary first')
    # Refuse to overwrite a mapping, including one created by a prior interrupted run.
    mappings = hdc('fport', 'ls')
    if f'tcp:{DEVICE_PORT}' in mappings:
        raise RuntimeError('Device port already mapped; choose an unused SSH_GUI_DEVICE_PORT')
    data = ROOT / 'build' / ('sftp-suite-' + uuid.uuid4().hex)
    data.mkdir(parents=True)
    environment = dict(os.environ, SSH_GUI_DATA=str(data))
    results = []
    server = None
    mapped = False
    try:
        native = subprocess.run([sys.executable, str(ROOT / 'tests/native/integration.py'),
                                 str(args.native_client.resolve())], env=environment, timeout=180)
        results.append({'case': 'native-integration', 'result': 'PASS' if native.returncode == 0 else 'FAIL'})
        with (data / 'server.log').open('w') as log:
            server = subprocess.Popen([sys.executable, str(Path(__file__).with_name('ssh_server.py'))],
                                      env=environment, stdout=log, stderr=log)
            deadline = time.monotonic() + 15
            while not (data / 'credentials.json').exists():
                if server.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError('Local fixture did not start; inspect sanitized server log')
                time.sleep(.1)
            hdc('rport', f'tcp:{DEVICE_PORT}', f'tcp:{HOST_PORT}')
            mapped = True
            for case in args.gui_cases:
                result = subprocess.run([sys.executable, str(Path(__file__).with_name('run_sftp.py')),
                                         '--case', case], env=environment, timeout=600)
                results.append({'case': case, 'result': 'PASS' if result.returncode == 0 else 'FAIL'})
            if not args.skip_ssh_regression:
                ssh = subprocess.run([sys.executable, str(Path(__file__).with_name('run_scenarios.py'))],
                                     env=environment, timeout=600)
                results.append({'case': 'ssh-gui-regression', 'result': 'PASS' if ssh.returncode == 0 else 'FAIL'})
    except Exception:
        results.append({'case': 'suite', 'result': 'BLOCKED', 'reason': 'Runner or environment error; raw output suppressed'})
    finally:
        if server:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)
            # Windows termination does not run the child's SIGTERM cleanup handler.
            (data / 'credentials.json').unlink(missing_ok=True)
        cleanup = []
        if mapped:
            cleanup.append(('fport', 'rm', f'tcp:{DEVICE_PORT}', f'tcp:{HOST_PORT}'))
        cleanup.extend([('shell', 'aa', 'force-stop', BUNDLE),
                        ('shell', 'aa', 'start', '-a', 'EntryAbility', '-b', BUNDLE)])
        for command in cleanup:
            try:
                hdc(*command)
            except Exception:
                results.append({'case': 'cleanup', 'result': 'FAIL', 'reason': 'HDC cleanup failed'})

        (data / 'summary.json').write_text(json.dumps(results, ensure_ascii=False, indent=2))
        print('Results: ' + str(data / 'summary.json'))
    if any(result['result'] != 'PASS' for result in results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
