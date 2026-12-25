"""Real Linux health and user-systemd checks without elevation or account changes.

User-systemd lifecycle is explicitly an environment check, not product system-service recovery.
"""
import argparse,json,re,secrets,subprocess,sys
from pathlib import Path

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--host',required=True);p.add_argument('--user',required=True);p.add_argument('--identity',type=Path,required=True);p.add_argument('--client',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--execute',action='store_true');a=p.parse_args();rows=[]
 def save():a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(rows,indent=2))
 if not a.execute:rows.append({'case':'linux-user-unit-and-native-health','result':'NOT_RUN','reason':'plan_only'});save();return 0
 if not re.fullmatch(r'[A-Za-z0-9_.:-]+',a.host) or not re.fullmatch(r'[A-Za-z0-9_.-]+',a.user):p.error('Invalid endpoint')
 ssh=['ssh','-i',str(a.identity),'-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5',a.user+'@'+a.host]
 def remote(code):
  r=subprocess.run(ssh+['python3 -'],input=code,text=True,capture_output=True,timeout=25)
  if r.returncode:raise RuntimeError('remote_operation_failed')
  return json.loads(r.stdout)
 try:capabilities=remote('import json,shutil;print(json.dumps({"ready":True,"curl":shutil.which("curl") is not None}))')
 except Exception:rows.append({'case':'linux-user-unit','result':'SKIP','reason':'strict_ssh_unavailable'});save();return 0
 owner=secrets.token_hex(24);unit='harmony-scp-agent-test-'+secrets.token_hex(6)+'.service';root=None
 server='''import http.server,pathlib,sys
root=pathlib.Path(__file__).parent
count=root/'starts';count.write_text(str(int(count.read_text())+1 if count.exists() else 1))
class Handler(http.server.BaseHTTPRequestHandler):
 def do_GET(self):
  self.send_response(int((root/'health').read_text()));self.end_headers();self.wfile.write(b'controlled health')
 def log_message(self,*args):pass
http.server.HTTPServer(('127.0.0.1',int(sys.argv[1])),Handler).serve_forever()
'''
 try:
  from run_openssh import SETUP
  data=remote('OWNER='+repr(owner)+'\n'+SETUP);root=data['root'];fps=','.join(data['fingerprints'])
  setup='''import json,pathlib,socket,subprocess,time
root=pathlib.Path(ROOT)
(root/'serve.py').write_text(SERVER);(root/'health').write_text('200')
with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
r=subprocess.run(['systemd-run','--user','--quiet','--unit='+UNIT,'--property=Restart=no','/usr/bin/python3',str(root/'serve.py'),str(port)],capture_output=True)
assert r.returncode==0
for _ in range(50):
 try:
  with socket.create_connection(('127.0.0.1',port),timeout=.2):break
 except OSError:time.sleep(.1)
else:raise RuntimeError('health_server_not_ready')
print(json.dumps({'port':port,'starts':int((root/'starts').read_text())}))
'''
  result=remote('ROOT='+repr(root)+'\nSERVER='+repr(server)+'\nUNIT='+repr(unit)+'\n'+setup);assert result['starts']==1
  rows.append({'case':'isolated-user-systemd-start-once','result':'PASS','layer':'environment-not-product-recovery'})
  modes=['system-namespace-denial']
  if capabilities['curl']:modes=['health200','health503']+modes
  else:rows.append({'case':'product-native-health-200-and-503','result':'BLOCKED','reason':'remote_curl_not_installed_no_system_changes'})
  for mode in modes:
   if mode=='health503':remote('import json,pathlib\n(pathlib.Path('+repr(root)+')/"health").write_text("503")\nprint(json.dumps({"changed":True}))')
   target=unit if mode=='system-namespace-denial' else 'http://127.0.0.1:'+str(result['port'])+'/health'
   run=subprocess.run([str(a.client.resolve()),a.host,'22',a.user,str(a.identity.resolve()),fps,target,mode],capture_output=True,text=True,timeout=65)
   rows.extend(json.loads(line) for line in run.stdout.splitlines());assert run.returncode==0,'native_linux_assertion_failed'
  rows.append({'case':'positive-system-service-recovery','result':'BLOCKED','reason':'account_has_user_systemd_only_no_system_service_authority'})
 except Exception as exc:rows.append({'case':'linux-user-unit','result':'FAIL','reason':str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__})
 finally:
  if root:
   try:
    remote('import json,pathlib,shutil,subprocess\np=pathlib.Path('+repr(root)+')\nassert p.parent==pathlib.Path("/tmp") and p.name.startswith("harmonyscp-acceptance-")\nassert (p/".owner").read_text()=='+repr(owner)+'\nsubprocess.run(["systemctl","--user","stop",'+repr(unit)+'],capture_output=True,check=True)\nsubprocess.run(["systemctl","--user","reset-failed",'+repr(unit)+'],capture_output=True)\nshutil.rmtree(p)\nprint(json.dumps({"cleaned":True}))')
    rows.append({'case':'user-unit-and-directory-cleanup','result':'PASS'})
   except Exception:rows.append({'case':'user-unit-and-directory-cleanup','result':'FAIL'})
  save()
 return int(any(r['result']=='FAIL' for r in rows))
if __name__=='__main__':raise SystemExit(main())
