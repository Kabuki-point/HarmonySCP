"""Run product Native code against an authorized OpenSSH host; default is plan-only.

Strict trust precedes all test setup. Connectivity failures are SKIP, assertions FAIL.
Only a mkdtemp-owned remote directory is mutated; private material stays local.
"""
import argparse,base64,hashlib,json,os,re,secrets,subprocess,sys,time
from pathlib import Path

SETUP = '''import base64,glob,hashlib,json,os,pathlib,secrets,tempfile
fingerprints=[]
for name in glob.glob('/etc/ssh/ssh_host_*_key.pub'):
 try:
  raw=pathlib.Path(name).read_text().split()[1]
  fingerprints.append('SHA256:'+base64.b64encode(hashlib.sha256(base64.b64decode(raw)).digest()).decode().rstrip('='))
 except (OSError,IndexError,ValueError): pass
root=pathlib.Path(tempfile.mkdtemp(prefix='harmonyscp-acceptance-'))
root.chmod(0o700)
(root/'.owner').write_text(OWNER)
print(json.dumps({'root':str(root),'fingerprints':fingerprints}))
'''
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--host',required=True);p.add_argument('--user',required=True);p.add_argument('--port',type=int,default=22)
 p.add_argument('--identity',type=Path,required=True);p.add_argument('--known-hosts',type=Path,default=Path.home()/'.ssh/known_hosts')
 p.add_argument('--client',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
 p.add_argument('--large',action='store_true',help='Include optional 64 MiB remote transfer; bounded by per-transfer timeout')
 p.add_argument('--execute',action='store_true');args=p.parse_args()
 if not 0<args.port<65536 or not re.fullmatch(r'[A-Za-z0-9_.:-]+',args.host) or not re.fullmatch(r'[A-Za-z0-9_.-]+',args.user):p.error('Invalid endpoint')
 rows=[]
 def save():
  args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(rows,ensure_ascii=False,indent=2))
 if not args.execute:
  rows.append({'case':'openssh-application','result':'NOT_RUN','reason':'plan_only','planned':['strict-host-trust','fingerprint-rejection','public-key-authentication','sftp-empty-1MiB-64MiB-roundtrip','exclusive-create','directory-management','monitor-disks-processes','pty','disconnect']});save();return 0
 for path in [args.identity,args.known_hosts,args.client]:
  if not path.is_file():p.error('A required local test input does not exist')
 ssh=['ssh','-i',str(args.identity),'-p',str(args.port),'-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','UserKnownHostsFile='+str(args.known_hosts),'-o','ConnectTimeout=5','-o','ConnectionAttempts=1',args.user+'@'+args.host]
 def remote(script,timeout=20):return subprocess.run(ssh+['python3 -'],input=script,text=True,capture_output=True,timeout=timeout)
 try:probe=remote("print('HARMONYSCP_READY')")
 except (OSError,subprocess.TimeoutExpired):probe=None
 if probe is None or probe.returncode or probe.stdout.strip()!='HARMONYSCP_READY':
  rows.append({'case':'openssh-application','result':'SKIP','reason':'strict_ssh_connection_unavailable'});save();return 0
 owner=secrets.token_hex(24);root=None
 environment=dict(os.environ)
 environment.pop('HARMONY_REMOTE_LARGE',None)
 if args.large:environment['HARMONY_REMOTE_LARGE']='1'
 try:
  setup=remote('OWNER='+repr(owner)+'\n'+SETUP)
  if setup.returncode:raise RuntimeError('setup_failed')
  data=json.loads(setup.stdout);root=data['root'];fingerprints=data['fingerprints']
  if not re.fullmatch(r'/tmp/harmonyscp-acceptance-[A-Za-z0-9_-]+',root) or not fingerprints:raise RuntimeError('setup_validation_failed')
  for mode in ['reject','normal']:
   result=subprocess.run([str(args.client.resolve()),args.host,str(args.port),args.user,str(args.identity.resolve()),','.join(fingerprints),root,mode],capture_output=True,text=True,timeout=660,env=environment)
   for line in result.stdout.splitlines():
    row=json.loads(line)
    if set(row)!={'case','result'} or row['result'] not in ['PASS','FAIL']:raise RuntimeError('invalid_client_output')
    rows.append(row)
   if result.returncode:raise RuntimeError('native_application_assertion_failed')
  # Independently check actual remote effects rather than trusting client return codes.
  verify=remote('import pathlib,json\np=pathlib.Path('+repr(root)+')\nprint(json.dumps({"only_marker":sorted(x.name for x in p.iterdir())==[".owner"]}))')
  if verify.returncode or not json.loads(verify.stdout)['only_marker']:raise RuntimeError('remote_directory_not_clean')
  rows.append({'case':'independent-remote-effects','result':'PASS'})
 except Exception as exc:
  rows.append({'case':'openssh-application','result':'FAIL','reason':str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__})
 finally:
  if root:
   # Never recursively remove anything without validating exact ownership first.
   try:
    cleanup=remote('import pathlib,shutil\np=pathlib.Path('+repr(root)+')\nassert p.parent==pathlib.Path("/tmp") and p.name.startswith("harmonyscp-acceptance-")\nassert (p/".owner").read_text()=='+repr(owner)+'\nshutil.rmtree(p)')
    rows.append({'case':'owned-remote-cleanup','result':'PASS' if cleanup.returncode==0 else 'FAIL'})
   except Exception:
    rows.append({'case':'owned-remote-cleanup','result':'FAIL','reason':'connection_unavailable_cleanup_pending'})
  save()
 return int(any(row['result']=='FAIL' for row in rows))
if __name__=='__main__':raise SystemExit(main())
