"""Local-only fixtures: actual SSH + actual Agent HTTP, no real shell/model calls."""
import ast,base64,hashlib,json,logging,os,secrets,signal,socket,sys,threading,time
from pathlib import Path
import paramiko
BASE=Path(os.environ.get('HARMONY_ACCEPTANCE_DIR',str(Path(__file__).resolve().parents[2]/'build/acceptance')));SOURCE=Path(os.environ.get('HARMONY_SOURCE',str(Path(__file__).resolve().parents[2])));DATA=BASE/'services';DATA.mkdir(parents=True,exist_ok=True)
sys.path.insert(0,str(SOURCE));sys.path.insert(0,str(SOURCE/'tests/agent'))
from run_cross_process import TestModel
from ops_agent.engine import AgentService
from ops_agent.server import make_server
namespace={};tree=ast.parse((SOURCE/'tests/native/integration.py').read_text());names={'Server','SlowFile','SftpFixture','exec_fixture','echo_shell'}
nodes=[n for n in tree.body if isinstance(n,(ast.Import,ast.ImportFrom)) or isinstance(n,(ast.ClassDef,ast.FunctionDef)) and n.name in names]
exec(compile(ast.Module(body=nodes,type_ignores=[]),'committed-fixtures','exec'),namespace)
logging.getLogger('paramiko').setLevel(logging.CRITICAL)
key=paramiko.RSAKey.generate(2048);alternate=paramiko.RSAKey.generate(2048)
credentials={'username':'pr_tester','password':secrets.token_hex(16),'agent_token':secrets.token_urlsafe(32)}
credential_file=DATA/'credentials.json';fd=os.open(credential_file,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
with os.fdopen(fd,'w') as stream:json.dump(credentials,stream)
alternate_fp='SHA256:'+base64.b64encode(hashlib.sha256(alternate.asbytes()).digest()).decode().rstrip('=')
fp='SHA256:'+base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')
state={'fingerprint':fp,'alternate_fingerprint':alternate_fp,'accepted':0,'auth_attempts':0,'auth_success':0,'pty':0,'exec':0,'starts':0,'agent_created':0,'agent_advanced':0,'agent_cancelled':0}
lock=threading.Lock()
def record(kind,amount=1):
    with lock:
        state[kind]=state.get(kind,0)+amount
        target=DATA/'status.tmp';target.write_text(json.dumps(state));target.replace(DATA/'status.json')
class ScenarioModel(TestModel):
    def complete(self,messages,service,remaining):
        if (DATA/'mode').exists() and (DATA/'mode').read_text().strip()=='long-investigation':
            return {'content':'Synthetic bounded investigation','tool_calls':[{'id':'synthetic','type':'function','function':{'name':'recent_logs','arguments':json.dumps({'service':service})}}]}
        return super().complete(messages,service,remaining)

class Service(AgentService):
    def create(self,payload):
        record('agent_created')
        if (DATA/'mode').exists() and (DATA/'mode').read_text().strip()=='slow-create':time.sleep(6)
        return super().create(payload)
    def advance(self,run_id,payload):
        record('agent_advanced')
        if (DATA/'mode').exists() and (DATA/'mode').read_text().strip()=='long-investigation':time.sleep(17)
        return super().advance(run_id,payload)
    def cancel(self,run_id):record('agent_cancelled');return super().cancel(run_id)
http=make_server(('127.0.0.1',25280),Service(ScenarioModel()),credentials['agent_token'])
threading.Thread(target=http.serve_forever,daemon=True).start()
root=DATA/'sftp-root';(root/'work').mkdir(parents=True,exist_ok=True);(root/'work/audit.bin').write_bytes(bytes(range(256))*4096)
class Server(namespace['Server']):
    def __init__(self):super().__init__(True,True,'password','ops');self.tick=0
    def check_auth_password(self,user,password):
        record('auth_attempts');valid=user==credentials['username'] and secrets.compare_digest(password,credentials['password'])
        if valid:record('auth_success')
        return paramiko.AUTH_SUCCESSFUL if valid else paramiko.AUTH_FAILED

def execute(server,channel,command):
    record('exec')
    if 'head -n 1 /proc/stat' in command:
        server.tick+=100;t=server.tick
        payload=f'__OS__\nLinux\n__CPU__\ncpu {100+t} 0 100 {800+t} 0 0 0 0 0 0\n__MEM__\nMemTotal: 1000 kB\nMemAvailable: 700 kB\n__NET__\n eth0: {1000+t} 0 0 0 0 0 0 0 {2000+t} 0 0 0 0 0 0 0\n'
        try:channel.sendall(payload.encode());channel.send_exit_status(0)
        finally:channel.close()
    elif 'journalctl' in command:
        try:channel.sendall(b'demo.service stopped in synthetic fixture\n');channel.send_exit_status(0)
        finally:channel.close()
    else:
        before=server.starts;namespace['exec_fixture'](server,channel,command)
        if server.starts>before:record('starts',server.starts-before)

def serve(connection):
    transport=paramiko.Transport(connection);server=Server();channels=[]
    try:
        selected=alternate if (DATA/'mode').exists() and (DATA/'mode').read_text().strip()=='alternate-key' else key
        transport.add_server_key(selected);transport.set_subsystem_handler('sftp',paramiko.SFTPServer,namespace['SftpFixture'],root);transport.start_server(server=server)
        while transport.is_active():
            if (DATA/'mode').exists() and (DATA/'mode').read_text().strip()=='drop':break
            channel=transport.accept(.03)
            if channel:channels.append(channel)
            try:
                ch,command=server.execs.get_nowait();threading.Thread(target=execute,args=(server,ch,command),daemon=True).start()
            except namespace['Empty']:pass
            try:
                ch=server.shells.get_nowait();record('pty');threading.Thread(target=namespace['echo_shell'],args=(ch,),daemon=True).start()
            except namespace['Empty']:pass
    except (EOFError,OSError,paramiko.SSHException):pass
    finally:transport.close();connection.close()

def stop(*args):raise KeyboardInterrupt
signal.signal(signal.SIGTERM,stop);listener=socket.socket();listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
try:
    listener.bind(('127.0.0.1',25222));listener.listen(8);record('ready');print('Local SSH and synthetic-model Agent fixtures ready',flush=True)
    while True:
        connection,_=listener.accept();record('accepted');threading.Thread(target=serve,args=(connection,),daemon=True).start()
except KeyboardInterrupt:pass
finally:listener.close();http.shutdown();http.server_close();credential_file.unlink(missing_ok=True)
