"""Run the existing full SFTP cases against current GUI using isolated bundle paths."""
import argparse,importlib.util,json,os,sys,time
from pathlib import Path
HERE=Path(__file__).parent
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--tests-root',type=Path,required=True);p.add_argument('--data',type=Path,required=True);p.add_argument('--bundle',default=os.environ.get('HARMONY_TEST_BUNDLE','com.example.har_scp.test750'));p.add_argument('--port',type=int,default=2265);p.add_argument('--cases',nargs='+',default=['management','failures','save-picker','upload','cancel-upload','cancel-download','background','interrupted','empty-large','upload-interrupted','upload-background','no-sftp']);a=p.parse_args()
if not a.bundle.startswith('com.example.har_scp.'):p.error('Production bundle refused')
os.environ['SSH_GUI_DATA']=str(a.data);os.environ['SSH_GUI_DEVICE_PORT']=str(a.port)
sys.path.insert(0,str(a.tests_root/'tests/ssh-gui'))
import config,ui_driver as ui,sftp_driver as gui,run_sftp as cases
from export_diagnostics import ExportDiagnostics
from ui_text import enter_verified_text
spec=importlib.util.spec_from_file_location('current_gui',HERE/'gui.py');current=importlib.util.module_from_spec(spec);spec.loader.exec_module(current)
current.BUNDLE=a.bundle;current.DATA=a.data;config.BUNDLE=a.bundle;cases.BUNDLE=a.bundle
original_shell=current.shell
# Old regression cases used the default bundle in private cache paths.
def shell(*args):return original_shell(*(str(arg).replace('com.example.har_scp/',a.bundle+'/') for arg in args))
ui.shell=shell;ui.layout=current.layout;ui.swipe=current.swipe;ui.center=lambda n:((current.bounds(n)[0]+current.bounds(n)[2])//2,(current.bounds(n)[1]+current.bounds(n)[3])//2)
ui.state=current.texts
diagnostics=ExportDiagnostics(shell,a.bundle,a.data) if os.environ.get('HARMONY_EXPORT_DIAGNOSTICS')=='1' else None

def find(value,kind=None,timeout=20):
 aliases={'Download':('Download','下载'),'我的手机':('我的手机','我的平板','本机')}
 values=aliases.get(value,(value,)) if isinstance(value,str) else value;end=time.monotonic()+timeout;turn=0
 while time.monotonic()<end:
  nodes=current.layout();sheets=[n for n in nodes if n.get('type')=='SheetPage']
  if sheets:nodes=[n for n in nodes if n.get('hierarchy','').startswith(sheets[-1].get('hierarchy','')+',')]
  for n in nodes:
   if current.visible(n) and (kind is None or n.get('type')==kind) and any(v in (n.get('text'),n.get('hint'),n.get('originalText')) for v in values):return n
  current.swipe(turn%8>=5);turn+=1
 raise AssertionError('GUI control unavailable: '+str(value))

def click(value,kind=None):
 n=find(value,kind)
 assert n.get('enabled')!='false','GUI control disabled: '+str(value)
 shell('uitest','uiInput','click',*ui.center(n));time.sleep(.3)
 if value=='Download':
  nodes=current.layout();sheets=[v for v in nodes if v.get('type')=='SheetPage']
  opens=[v for v in nodes if sheets and v.get('hierarchy','').startswith(sheets[-1].get('hierarchy','')+',') and current.visible(v) and v.get('text')=='打开']
  if opens:shell('uitest','uiInput','click',*ui.center(opens[-1]));time.sleep(.4)

def fill(hint,value):
 ns=current.layout();sheets=[n for n in ns if n.get('type')=='SheetPage'];inputs=[n for n in ns if current.visible(n) and n.get('type')=='TextInput' and sheets and n.get('hierarchy','').startswith(sheets[0].get('hierarchy','')+',')]
 exact=[n for n in inputs if hint in (n.get('text'),n.get('hint'),n.get('originalText'))]
 n=exact[0] if exact else inputs[0] if len(inputs)==1 else find(hint,'TextInput')
 if inputs and n in inputs and n.get('text')==Path(hint).stem and n.get('text')!=hint:value=Path(value).stem
 is_filename=bool(inputs and n in inputs) or n.get('hint') in ['上传文件名','输入名称']
 def reset():
  node=find(hint,'TextInput') if not inputs else max([v for v in current.layout() if current.visible(v) and v.get('type')=='TextInput' and v.get('hierarchy','').startswith(sheets[0].get('hierarchy','')+',')],key=lambda v:current.bounds(v)[1])
  shell('uitest','uiInput','click',*ui.center(node));shell('uitest','uiInput','keyEvent',2072,2017);shell('uitest','uiInput','keyEvent',2055)
 def write(text):shell('uitest','uiInput','text',text)
 def settle():
  if inputs:
   left,top,right,bottom=current.bounds(sheets[0]);shell('uitest','uiInput','click',(left+right)//2,top+20)
  else:shell('uitest','uiInput','keyEvent','Back')
 def read_values():
  values=[]
  for v in current.layout():
   if v.get('type')=='TextInput' and current.visible(v) and ((inputs and v.get('hierarchy','').startswith(sheets[0].get('hierarchy','')+',')) or (not inputs and v.get('hierarchy')==n.get('hierarchy'))):
    values.extend([v.get('text'),v.get('originalText')])
  return values
 if is_filename:
  attempts=enter_verified_text(value,reset,write,settle,read_values)
  if diagnostics and diagnostics.records and inputs:
   diagnostics.records[-1]['filename_input_verified']=True;diagnostics.records[-1]['filename_input_attempts']=attempts;diagnostics.save()
 else:
  reset();write(value);settle()

def connect(expect_directory=True):
 creds=json.loads((a.data/'credentials.json').read_text())
 for hint,val in [('例如 192.168.1.10 或 ::1','127.0.0.1'),('22',str(a.port)),('输入 SSH 用户名',creds['username']),('密码仅用于本次连接',creds['password'])]:fill(hint,val)
 click('连接服务器','Button');find('核对服务器身份');find(json.loads((a.data/'status.json').read_text())['fingerprint']);click('指纹一致，确认并登录','Button');find('已安全连接')
 # Wide GUI lands on monitor, unlike the historical compact GUI.
 click('SFTP 文件','Text')
 if expect_directory:find('/work','Text')

gui.find=find;gui.click=click;gui.input_text=fill;gui.connect=connect
original_picker_icon=gui.picker_icon
def picker_icon(confirm):
 if not confirm:
  for _ in range(5):
   if not any(n.get('type')=='SheetPage' for n in current.layout()):return
   shell('uitest','uiInput','keyEvent','Back');time.sleep(.4)
  raise AssertionError('System picker did not cancel')
 ns=current.layout()
 save=[n for n in ns if current.visible(n) and n.get('text') in ['保存','Save']]
 if save:
  shell('uitest','uiInput','click',*ui.center(save[-1]));time.sleep(.4)
 else:original_picker_icon(True)
gui.picker_icon=picker_icon
def choose_upload(name=None):
 click(('重新选择上传文件','选择上传文件'),'Button');time.sleep(.5)
 shell('uitest','uiInput','keyEvent','Back')
 click(('重新选择上传文件','选择上传文件'),'Button');time.sleep(.5)
 ns=current.layout()
 if any(n.get('text')=='浏览' and current.visible(n) for n in ns):
  click('浏览','Text');click('我的手机','Text')
 click('Download','Text')
 name=name or json.loads((a.data/'export.json').read_text())['name']
 click(name,'Text');time.sleep(.3)
 ns=current.layout();sheets=[n for n in ns if n.get('type')=='SheetPage'];opens=[n for n in ns if sheets and current.visible(n) and n.get('text')=='打开' and n.get('hierarchy','').startswith(sheets[-1].get('hierarchy','')+',')]
 if opens:shell('uitest','uiInput','click',*ui.center(opens[-1]))
 find('已选择上传文件');return name
cases.choose_upload=choose_upload
def save_picker(remote_name="中文 空格.bin",source=None,record_upload=True):
 import hashlib,shlex
 diagnostic=diagnostics.before(source or cases.ROOT/'work/中文 空格.bin',remote_name) if diagnostics else None
 click('保存下载文件','Button');find('Download','Text');picker_icon(False);find('保存下载文件','Button')
 click('保存下载文件','Button');find('Download','Text')
 name='hscp-'+a.data.name+'-'+remote_name;click('Download','Text');fill(remote_name,name);picker_icon(True)
 ns=current.layout()
 if any(name in n.get('text','') and '文件已存在' in n.get('text','') for n in ns):
  replace=[n for n in ns if current.visible(n) and n.get('text')=='替换']
  assert len(replace)==1,'Ambiguous test-file replacement dialog'
  shell('uitest','uiInput','click',*ui.center(replace[0]))
 if diagnostics:
  diagnostics.after(diagnostic,name)
  find('文件已保存到设备')
  if record_upload:(a.data/'export.json').write_text(json.dumps({'name':name,'sha256':diagnostic['expected']['sha256']}))
  return
 expected=hashlib.sha256((source or cases.ROOT/'work/中文 空格.bin').read_bytes()).hexdigest()
 device_path='/storage/media/100/local/files/Docs/Download/'+name
 deadline=time.monotonic()+20;matched=False
 while time.monotonic()<deadline:
  raw=shell('sha256sum '+shlex.quote(device_path)).split()
  if raw and raw[0]==expected:matched=True;break
  time.sleep(.4)
 assert matched,'Current export SHA256 did not match within 20 seconds'
 find('文件已保存到设备')
 if record_upload:(a.data/'export.json').write_text(json.dumps({'name':name,'sha256':expected}))
cases.save_picker=save_picker

def large_roundtrip():
 import hashlib
 gui.navigate('/');gui.selected('large.bin');click('下载文件','Button');find('保存下载文件','Button',timeout=120)
 save_picker('large.bin',cases.ROOT/'large.bin',False)
 name='hscp-'+a.data.name+'-large.bin';choose_upload(name);fill(name,'returned-large.bin');click('上传到当前目录','Button')
 target=cases.ROOT/'returned-large.bin';cases.wait_file(target.exists,'Large upload missing',120)
 assert hashlib.sha256(target.read_bytes()).digest()==hashlib.sha256((cases.ROOT/'large.bin').read_bytes()).digest(),'Large upload SHA256 differs'
 find('文件已上传',timeout=30);target.unlink()

rows=[]
for name in a.cases:
 start=time.monotonic();detail=''
 if name in ['upload','cancel-upload','upload-interrupted','upload-background'] and not (a.data/'export.json').exists():
  rows.append({'case':name,'result':'BLOCKED','detail':'Picker export prerequisite unavailable'});(a.data/'current-gui-results.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2));print(name,'BLOCKED',flush=True);continue
 try:
  shell('aa','force-stop',a.bundle);shell('aa','start','-a','EntryAbility','-b',a.bundle);time.sleep(.8)
  (a.data/'mode').write_text('no-sftp' if name=='no-sftp' else 'normal');connect(name!='no-sftp')
  if name=='save-picker':cases.download()
  {'large-only':large_roundtrip,'management':cases.management,'failures':cases.failures,'save-picker':cases.save_picker,'upload':cases.upload,'cancel-upload':cases.cancel_upload,'cancel-download':cases.cancel_download,'background':cases.background,'interrupted':cases.interrupted,'empty-large':cases.empty_large,'upload-interrupted':cases.upload_fault,'upload-background':lambda:cases.upload_fault(True),'no-sftp':cases.no_sftp}[name]()
  result='PASS'
 except Exception as e:result='FAIL';detail=str(e) if isinstance(e,AssertionError) else type(e).__name__
 rows.append({'case':name,'result':result,'detail':detail,'seconds':round(time.monotonic()-start,1)});(a.data/'current-gui-results.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2));print(name,result,detail,flush=True)
raise SystemExit(int(any(r['result']!='PASS' for r in rows)))
