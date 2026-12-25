from gui import *
rows=[]
def case(name,fn):
 start=time.monotonic()
 try:fn();result='PASS';detail=''
 except Exception as e:result='FAIL';detail=str(e) if isinstance(e,AssertionError) else type(e).__name__
 rows.append({'case':name,'result':result,'detail':detail,'seconds':round(time.monotonic()-start,1)});(BASE/'agent-gui-results.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2));print(name,result,detail,flush=True)
def setup():
 shell('aa','force-stop',BUNDLE);shell('aa','start','-a','EntryAbility','-b',BUNDLE);time.sleep(2);login()
 click('运维助手');click('外部 Agent 调查与恢复','Button')
def form():
 for hint,val in [('https://agent.example.com/v1','http://127.0.0.1:2256/v1'),('Agent 访问令牌，仅本次使用',creds()['agent_token']),('允许恢复的服务，如 nginx.service','demo.service'),('可选 · http://127.0.0.1:8080/health','http://127.0.0.1:18080/health'),('描述故障，请勿填写密码、密钥或令牌','bounded-investigation')]:fill(hint,val)
 click('核对授权范围','Button')
def cleared():
 n=find('Agent 访问令牌，仅本次使用');assert not n.get('originalText') and not n.get('text'),'Token retained'
 n=find('核对授权范围','Button');assert n.get('enabled')=='true','Form still locked'
def cancel_running():
 (DATA/'mode').write_text('slow-create');before=status();form();click('确认并授权一次','Button');click('取消任务','Button')
 finished(25);wait('demo.service · unverified',20);cleared();time.sleep(7);assert status()['starts']==before['starts']
 click('运维助手');click('外部 Agent 调查与恢复','Button');wait('demo.service · unverified')
def expired():
 (DATA/'mode').write_text('long-investigation');before=status();form();start=time.monotonic();click('确认并授权一次','Button')
 print('Waiting for actual 115-second GUI authorization deadline',flush=True)
 finished(135);elapsed=time.monotonic()-start
 assert elapsed>=105,'Test ended before actual authorization expiry';assert status()['starts']==before['starts'];assert status()['agent_advanced']>before['agent_advanced'];cleared()
def dropped():
 (DATA/'mode').write_text('slow-create');before=status();form();click('确认并授权一次','Button');(DATA/'mode').write_text('drop')
 time.sleep(8);assert status()['starts']==before['starts'],'Unexpected start after dropped SSH'
 # Force close only this isolated app, then reopen the same host and read persisted task history.
 (DATA/'mode').write_text('normal');shell('aa','force-stop',BUNDLE);shell('aa','start','-a','EntryAbility','-b',BUNDLE);time.sleep(2);login();click('运维助手');click('外部 Agent 调查与恢复','Button');wait('demo.service · unverified');assert status()['starts']==before['starts']

def finished(timeout):
 end=time.monotonic()+timeout
 while time.monotonic()<end:
  ns=layout()
  review=[n for n in ns if n.get('type')=='Button' and n.get('text')=='核对授权范围']
  if review and review[0].get('enabled')=='true':
   tokens=[n for n in ns if n.get('hint')=='Agent 访问令牌，仅本次使用']
   if tokens and not tokens[0].get('text') and not tokens[0].get('originalText'):return
  time.sleep(.7)
 raise AssertionError('Current task did not finish within bounded wait')
(DATA/'mode').write_text('normal')
case('fresh-agent-session',setup)
case('agent-running-cancel-no-start-clears-token',cancel_running)
case('agent-real-authorization-expiry-no-start',expired)
case('agent-ssh-drop-history-no-replay',dropped)
(DATA/'mode').write_text('normal')
