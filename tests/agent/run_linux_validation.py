"""Authorized real Linux validation. Uses existing strict OpenSSH trust and an isolated transient service.

The only SSH writes affect the newly-created test unit/temp directory. No existing service is changed.
This is an OpenSSH test adapter, not device/libssh2 NAPI validation.
"""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ops_agent.engine import AgentService
from ops_agent.model import HttpModel
from ops_agent.server import make_server
from run_cross_process import BudgetModel


def ssh(target, script):
    result = subprocess.run(['/usr/bin/ssh', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
                             '-o', 'HostKeyAlgorithms=ssh-ed25519', '-o', 'ConnectTimeout=8', target, 'python3 -'],
                            input=script, text=True, capture_output=True, timeout=30)
    if result.returncode:
        raise RuntimeError('remote test setup/cleanup failed (remote output withheld)')
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--target', required=True)
    parser.add_argument('--fingerprint', required=True)
    parser.add_argument('--live-key-file', required=True)
    parser.add_argument('--ca-file')
    parser.add_argument('--node', default='/Applications/DevEco-Studio.app/Contents/tools/node/bin/node')
    parser.add_argument('--output', default='build/agent-validation/linux-live.json')
    args = parser.parse_args()
    # Bind the test's displayed fingerprint to the already trusted identity used by OpenSSH.
    known = subprocess.run(['ssh-keygen', '-F', args.target.rsplit('@', 1)[-1]], capture_output=True, text=True, check=True)
    fingerprints = subprocess.run(['ssh-keygen', '-lf', '-'], input=known.stdout, capture_output=True, text=True, check=True)
    ed25519 = {line.split()[1] for line in fingerprints.stdout.splitlines() if '(ED25519)' in line}
    if ed25519 != {args.fingerprint}:
        raise SystemExit('The requested fingerprint must match the unique existing trusted ED25519 host entry.')
    identity = subprocess.run(['/usr/bin/ssh', '-v', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
                               '-o', 'HostKeyAlgorithms=ssh-ed25519', '-o', 'ConnectTimeout=8', args.target, 'true'],
                              capture_output=True, text=True, timeout=15)
    actual = re.findall(r'Server host key: ssh-ed25519 (SHA256:[A-Za-z0-9+/]+)', identity.stderr)
    if identity.returncode or actual != [args.fingerprint]:
        raise SystemExit('Existing SSH trust or the actual negotiated host fingerprint did not match; test stopped.')
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    source = Path('entry/src/main/cpp/ops_exec.cpp').read_text()
    assert source.count('bool RunExec(') == 1
    generated = output.parent / 'ops-command-cli.cpp'
    binary = output.parent / 'ops-command-cli'
    generated.write_text('#include <iostream>\n' + source.split('bool RunExec(', 1)[0] + '''
int main(int argc, char **argv) {
    if (argc != 3) return 2;
    std::string command;
    if (std::string(argv[1]) == "recover") command = BuildRecoveryCommand(argv[2]);
    else if (!BuildReadCommand(argv[1], argv[2], command)) return 3;
    if (command.empty()) return 4;
    std::cout << command;
}
''')
    subprocess.run(['clang++', '-std=c++17', '-Ientry/src/main/cpp', '-Ientry/libs/include', str(generated), '-o', str(binary)], check=True)
    service_name = 'harmony-scp-agent-test-' + secrets.token_hex(6) + '.service'
    remote_script = '''import http.server, pathlib, sys
base=pathlib.Path(__file__).parent
count=base/'starts'
n=int(count.read_text())+1 if count.exists() else 1
count.write_text(str(n))
if n==1:
    print('Isolated acceptance setup: initial failure; next authorized start should serve health.',flush=True)
    sys.exit(1)
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        status=int((base/'health').read_text())
        self.send_response(status)
        self.end_headers()
        self.wfile.write(b'controlled acceptance health')
    def log_message(self,*args): pass
http.server.HTTPServer(('127.0.0.1',int((base/'port').read_text())),Handler).serve_forever()
'''
    setup = f'''import json, pathlib, shutil, socket, subprocess, tempfile, time
assert subprocess.check_output(['id','-u'],text=True).strip()=='0'
name={service_name!r}
base=pathlib.Path(tempfile.mkdtemp(prefix='harmony-scp-agent-test-'))
try:
    base.chmod(0o700)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
    (base/'port').write_text(str(port)); (base/'health').write_text('200')
    (base/'serve.py').write_text({remote_script!r})
    subprocess.run(['systemd-run','--quiet','--unit='+name,'--property=Restart=no','/usr/bin/python3','-u',str(base/'serve.py')],check=True,capture_output=True)
    state=''
    for _ in range(30):
        state=subprocess.run(['systemctl','show','--property=ActiveState','--value',name],capture_output=True,text=True).stdout.strip()
        if state=='failed': break
        time.sleep(0.1)
    assert state=='failed'
    print(json.dumps({{'service':name,'directory':str(base),'port':port,'initialState':state}}))
except BaseException:
    subprocess.run(['systemctl','stop',name],capture_output=True)
    subprocess.run(['systemctl','reset-failed',name],capture_output=True)
    shutil.rmtree(base,ignore_errors=True)
    raise
'''
    info = ssh(args.target, setup)
    results = []
    calls = 0
    try:
        for scenario in ['normal', 'already-active', 'health503']:
            if scenario == 'health503':
                ssh(args.target, f"import json,pathlib\np=pathlib.Path({info['directory']!r})\n(p/'health').write_text('503')\nprint(json.dumps({{'configured':True}}))")
            model = BudgetModel(HttpModel('https://api.deepseek.com/chat/completions','deepseek-flash',
                                          Path(args.live_key_file).read_text().strip(),args.ca_file))
            token = secrets.token_urlsafe(32)
            server = make_server(('127.0.0.1',0), AgentService(model),token)
            thread = threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                environment = {**os.environ,'HARMONY_AGENT_TEST_URL':f'http://127.0.0.1:{server.server_port}/v1',
                    'HARMONY_AGENT_TEST_TOKEN':token,'HARMONY_AGENT_TEST_SCENARIO':scenario,'HARMONY_LINUX_TEST_SERVICE':info['service'],
                    'HARMONY_LINUX_HEALTH_URL':f"http://127.0.0.1:{info['port']}/health",'HARMONY_LINUX_FINGERPRINT':args.fingerprint,
                    'HARMONY_LINUX_SSH_TARGET':args.target,'HARMONY_LINUX_COMMAND_CLI':str(binary.resolve())}
                print('Running real Linux external Agent: '+scenario,flush=True)
                result = subprocess.run([args.node,'tests/ops/external-agent-linux.test.cjs'],env=environment,
                                         capture_output=True,text=True,timeout=130)
                if result.returncode:
                    print(result.stdout,end=''); print(result.stderr,end='',file=sys.stderr)
                    raise RuntimeError('Linux Agent composition did not pass')
                item=json.loads(result.stdout.strip().splitlines()[-1])
                item.update({'modelCalls':model.calls,'modelSelectedTools':model.selected,'model':'deepseek-flash'})
                results.append(item)
                calls+=model.calls
                assert calls<=6
                print(json.dumps(item),flush=True)
            finally:
                server.shutdown();server.server_close();thread.join(2)
        facts=ssh(args.target,f'''import json,pathlib,subprocess
base=pathlib.Path({info['directory']!r})
state=subprocess.check_output(['systemctl','show','--property=ActiveState','--value',{service_name!r}],text=True).strip()
print(json.dumps({{'actualProcessStarts':int((base/'starts').read_text()),'finalState':state}}))
''')
        assert facts['actualProcessStarts']==2 # deliberate initial failure + exactly one authorized recovery
        assert facts['finalState']=='active'
        output.write_text(json.dumps({'scenarios':results,'serverFacts':facts},indent=2)+'\n')
    finally:
        cleanup=ssh(args.target,f'''import json,pathlib,shutil,subprocess,socket
name={service_name!r}; base=pathlib.Path({info['directory']!r})
assert base.name.startswith('harmony-scp-agent-test-') and base.parent==pathlib.Path('/tmp')
subprocess.run(['systemctl','stop',name],capture_output=True)
subprocess.run(['systemctl','reset-failed',name],capture_output=True)
loaded=subprocess.run(['systemctl','show','--property=LoadState','--value',name],capture_output=True,text=True).stdout.strip()
with socket.socket() as sock: listening=sock.connect_ex(('127.0.0.1',{info['port']}))==0
shutil.rmtree(base)
print(json.dumps({{'unitUnloaded':loaded=='not-found','portClosed':not listening,'temporaryDirectoryRemoved':not base.exists()}}))
''')
        print(json.dumps({'cleanup':cleanup}),flush=True)
        assert all(cleanup.values())
        if output.exists():
            saved=json.loads(output.read_text());saved['cleanup']=cleanup;output.write_text(json.dumps(saved,indent=2)+'\n')


if __name__=='__main__':
    main()
