import json,re,subprocess,time,uuid,os
from pathlib import Path
BASE=Path(os.environ.get('HARMONY_ACCEPTANCE_DIR',str(Path(__file__).resolve().parents[2]/'build/acceptance')));DATA=BASE/'services'
HDC=os.environ.get('HDC','/mnt/c/Program Files/Huawei/DevEco Studio/sdk/default/openharmony/toolchains/hdc.exe')
BUNDLE=os.environ.get('HARMONY_TEST_BUNDLE','com.example.har_scp.test750')
if not BUNDLE.startswith('com.example.har_scp.'):
 raise ValueError('An isolated test bundle is required; production bundle refused')
def hdc(*args):
 p=subprocess.run([HDC,'-t',os.environ.get('HDC_TARGET','127.0.0.1:5555'),*map(str,args)],capture_output=True,text=True,timeout=35)
 if p.returncode:raise RuntimeError('HDC command failed (arguments omitted)')
 return p.stdout

def shell(*args):return hdc('shell',*args)
def walk(n):
 yield n.get('attributes',{})
 for c in n.get('children',[]):yield from walk(c)
def layout():
 p='/data/local/tmp/pr750-'+uuid.uuid4().hex+'.json'
 try:
  shell('uitest','dumpLayout','-p',p)
  return list(walk(json.loads(shell('cat',p))))
 finally:shell('rm','-f',p)
def bounds(n):return list(map(int,re.findall(r'-?\d+',n.get('bounds',''))))
def visible(n):
 b=bounds(n)
 return n.get('visible')=='true' and len(b)==4 and b[2]-b[0]>10 and b[3]-b[1]>25

def swipe(down):
 ns=layout();ss=[n for n in ns if n.get('type')=='Scroll' and visible(n)]
 if not ss:ss=[n for n in ns if visible(n)]
 b=bounds(max(ss,key=lambda n:(bounds(n)[2]-bounds(n)[0])*(bounds(n)[3]-bounds(n)[1])))
 x=int(b[0]+(b[2]-b[0])*.90);lo=int(b[1]+(b[3]-b[1])*.8);hi=int(b[1]+(b[3]-b[1])*.3)
 shell('uitest','uiInput','swipe',x,hi if down else lo,x,lo if down else hi,700)
def find(value,kind=None,scroll=True):
 for i in range(9 if scroll else 1):
  for n in layout():
   if visible(n) and (kind is None or n.get('type')==kind) and value in (n.get('text'),n.get('hint'),n.get('originalText')):return n
  if scroll:swipe(i<3)
 raise AssertionError('Control absent: '+value)
def click(value,kind=None):
 n=find(value,kind)
 if n.get('enabled')=='false':raise AssertionError('Control disabled: '+value)
 b=bounds(n);shell('uitest','uiInput','click',(b[0]+b[2])//2,(b[1]+b[3])//2);time.sleep(.35)
def fill(hint,value):
 n=find(hint);b=bounds(n)
 shell('uitest','uiInput','click',(b[0]+b[2])//2,(b[1]+b[3])//2)
 shell('uitest','uiInput','keyEvent',2072,2017);shell('uitest','uiInput','keyEvent',2055)
 shell('uitest','uiInput','text',value);shell('uitest','uiInput','keyEvent','Back');time.sleep(.1)
def texts():return [n.get('text') for n in layout() if n.get('type') in ('Text','Button') and visible(n) and n.get('text')]
def wait(value,timeout=20):
 end=time.monotonic()+timeout
 while time.monotonic()<end:
  if any(value in t for t in texts()):return
  time.sleep(.5)
 raise AssertionError('State absent: '+value)
def status():return json.loads((DATA/'status.json').read_text())
def creds():return json.loads((DATA/'credentials.json').read_text())
def login():
 c=creds();before=status()['auth_attempts']
 for hint,val in [('例如 192.168.1.10 或 ::1','127.0.0.1'),('22','2255'),('输入 SSH 用户名',c['username']),('密码仅用于本次连接',c['password'])]:fill(hint,val)
 click('连接服务器','Button');wait('核对服务器身份')
 assert status()['auth_attempts']==before,'Credentials sent before host verification'
 find(status()['fingerprint']);click('指纹一致，确认并登录','Button');find('已安全连接')
def inspect():
 print(json.dumps([{'type':n.get('type'),'text':n.get('text') if n.get('type') not in ('TextInput','TextArea') else '[input omitted]','hint':n.get('hint'),'bounds':n.get('bounds')} for n in layout() if visible(n) and n.get('type') in ('Button','Text','TextInput','TextArea')],ensure_ascii=False),flush=True)
if __name__=='__main__':
 import sys
 if sys.argv[1]=='start':
  shell('aa','force-stop',BUNDLE);shell('aa','start','-a','EntryAbility','-b',BUNDLE);time.sleep(2);inspect()
 elif sys.argv[1]=='login':login();print('Actual SSH login passed; fingerprint verified before credentials',flush=True);inspect()
 elif sys.argv[1]=='inspect':inspect()
 elif sys.argv[1]=='click':click(sys.argv[2]);inspect()
