"""Actual compact-layout navigation and user flows. Requires an isolated Phone app."""
from gui import *
rows=[]
def case(name,fn):
 start=time.monotonic()
 try:fn();result='PASS';detail=''
 except Exception as e:result='FAIL';detail=str(e) if isinstance(e,AssertionError) else type(e).__name__
 rows.append({'case':name,'result':result,'detail':detail,'seconds':round(time.monotonic()-start,1)});(BASE/'compact-results.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2));print(name,result,detail,flush=True)
def connect():
 shell('aa','force-stop',BUNDLE);shell('aa','start','-a','EntryAbility','-b',BUNDLE);time.sleep(2);login();find('打开终端','Button')
def monitor():
 click('主机监控','Button');find('可用内存');wait('700.0 KiB',15)
def monitor_reopen():
 click('返回终端与文件','Button');click('主机监控','Button');find('可用内存');wait('700.0 KiB',15);click('返回终端与文件','Button')
def files_page():
 if any(n.get('text')=='返回终端与文件' for n in layout()):click('返回终端与文件','Button')
def sftp():
 files_page()
 click('audit.bin','Text');click('下载文件','Button');find('保存下载文件','Button');click('丢弃下载','Button')
def terminal():
 files_page()
 before=status()['pty'];click('打开终端','Button');wait('终端已连接');assert status()['pty']>before;click('返回文件页','Button')
def agent():
 files_page()
 click('问运维助手','Button');click('外部 Agent 调查与恢复','Button');before=status()['agent_created']
 for hint,value in [('https://agent.example.com/v1','http://127.0.0.1:2256/v1'),('Agent 访问令牌，仅本次使用',creds()['agent_token']),('允许恢复的服务，如 nginx.service','demo.service'),('描述故障，请勿填写密码、密钥或令牌','compact-review')]:fill(hint,value)
 click('核对授权范围','Button');find('确认并授权一次','Button');assert status()['agent_created']==before;click('取消授权','Button');wait('已取消，未创建任务。');n=find('Agent 访问令牌，仅本次使用');assert not n.get('text') and not n.get('originalText')
def disconnect():
 click('返回终端与文件','Button');click('断开连接','Button');find('准备连接')
case('compact-login-fingerprint',connect)
case('compact-monitor-first-load',monitor)
case('compact-monitor-reopen',monitor_reopen)
case('compact-sftp-download',sftp)
case('compact-real-pty',terminal)
case('compact-agent-review-cancel',agent)
case('compact-disconnect',disconnect)
