"""Install only matching isolated bundles; HDC exit code alone is insufficient."""
import argparse,json,os,subprocess,zipfile,sys
from pathlib import Path

def install_succeeded(returncode,output):
 lowered=output.lower()
 return returncode==0 and 'install bundle successfully' in lowered and 'failed' not in lowered and '[fail]' not in lowered

def bundle_of(path):
 with zipfile.ZipFile(path) as archive:
  metadata=json.loads(archive.read('pack.info'))
 return metadata['summary']['app']['bundleName']

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--hdc',default=os.environ.get('HDC','hdc'));p.add_argument('--target',required=True);p.add_argument('--main-hap',type=Path,required=True);p.add_argument('--test-hap',type=Path,required=True);p.add_argument('--bundle',required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--execute',action='store_true');a=p.parse_args()
 if not a.bundle.startswith('com.example.har_scp.'):p.error('Production bundle refused')
 for path in [a.main_hap,a.test_hap]:
  if bundle_of(path)!=a.bundle:p.error('HAP metadata does not match the isolated bundle')
 rows=[]
 if not a.execute:rows.append({'case':'isolated-device-install','result':'NOT_RUN','reason':'plan_only'})
 else:
  for name,path in [('main',a.main_hap),('test',a.test_hap)]:
   try:
    hdc_path=str(path)
    if sys.platform=='linux' and a.hdc.lower().endswith('.exe'):
     hdc_path=subprocess.check_output(['wslpath','-w',str(path.resolve())],text=True).strip()
    result=subprocess.run([a.hdc,'-t',a.target,'install','-r',hdc_path],capture_output=True,text=True,timeout=120)
    ok=install_succeeded(result.returncode,result.stdout+result.stderr)
   except (OSError,subprocess.TimeoutExpired):ok=False
   rows.append({'case':'install-'+name,'result':'PASS' if ok else 'BLOCKED'})
   if not ok:break
 a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(rows,indent=2))
 return 2 if any(r['result']=='BLOCKED' for r in rows) else 0
if __name__=='__main__':raise SystemExit(main())
