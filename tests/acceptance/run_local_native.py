"""Product Native SFTP 0/1/64 MiB against local fixtures only; never connects to a board."""
import argparse,ast,base64,hashlib,json,logging,os,socket,subprocess,tempfile,threading
from pathlib import Path
import paramiko
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--client',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
logging.getLogger('paramiko').setLevel(logging.CRITICAL)
ns={};tree=ast.parse((a.source/'tests/native/integration.py').read_text());names={'Server','SlowFile','SftpFixture'}
nodes=[n for n in tree.body if isinstance(n,(ast.Import,ast.ImportFrom)) or isinstance(n,ast.ClassDef) and n.name in names]
exec(compile(ast.Module(body=nodes,type_ignores=[]),'committed-local-fixtures','exec'),ns)
hostkey=paramiko.RSAKey.generate(2048);clientkey=paramiko.RSAKey.generate(2048);ns['client_key']=clientkey
fingerprint='SHA256:'+base64.b64encode(hashlib.sha256(hostkey.asbytes()).digest()).decode().rstrip('=')
rows=[];listener=socket.socket();listener.bind(('127.0.0.1',0));listener.listen(1);listener.settimeout(1);stop=threading.Event()
with tempfile.TemporaryDirectory(prefix='harmonyscp-local-large-') as temporary:
 base=Path(temporary);root=base/'root';(root/'test').mkdir(parents=True);(root/'test/.owner').write_text('synthetic-local-owner')
 keyfile=base/'synthetic-key';clientkey.write_private_key_file(str(keyfile));keyfile.chmod(0o600)
 def serve():
  transport=None;connection=None
  try:
   while not stop.is_set():
    try:connection,_=listener.accept();break
    except socket.timeout:continue
   if connection is None:return
   transport=paramiko.Transport(connection);transport.add_server_key(hostkey);transport.set_subsystem_handler('sftp',paramiko.SFTPServer,ns['SftpFixture'],root);transport.start_server(server=ns['Server'](True,False,'publickey'))
   while not stop.wait(.05) and transport.is_active():pass
  except (OSError,EOFError,paramiko.SSHException):pass
  finally:
   if transport:transport.close()
   if connection:connection.close()
 thread=threading.Thread(target=serve,daemon=True);thread.start()
 try:
  environment=dict(os.environ,HARMONY_REMOTE_LARGE='1')
  run=subprocess.run([str(a.client.resolve()),'127.0.0.1',str(listener.getsockname()[1]),'tester',str(keyfile),fingerprint,'/test','sftp-only'],capture_output=True,text=True,timeout=450,env=environment)
  rows.extend(dict(json.loads(line),layer='local-native-fixture') for line in run.stdout.splitlines())
  assert run.returncode==0,'Native local SFTP assertion failed'
  assert sorted(f.name for f in (root/'test').iterdir())==['.owner'],'Unexpected remote effects'
  rows.append({'case':'independent-local-effects','result':'PASS'})
 except Exception as exc:rows.append({'case':'local-large-sftp','result':'FAIL','reason':str(exc) if isinstance(exc,AssertionError) else type(exc).__name__})
 finally:stop.set();listener.close();thread.join(timeout=3)
a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(rows,indent=2));print('Local Native large SFTP completed; private material deleted')
raise SystemExit(int(any(row['result']=='FAIL' for row in rows)))
