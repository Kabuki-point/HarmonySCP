from gui import *
rows=[]
def save(name,fn):
 try:fn();result='PASS';detail=''
 except Exception as e:result='FAIL';detail=str(e) if isinstance(e,AssertionError) else type(e).__name__
 rows.append({'case':name,'result':result,'detail':detail});(BASE/'trusted-results.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2));print(name,result,detail,flush=True)
def enter():
 c=creds()
 for hint,val in [('例如 192.168.1.10 或 ::1','127.0.0.1'),('22','2255'),('输入 SSH 用户名',c['username']),('密码仅用于本次连接',c['password'])]:fill(hint,val)
 click('连接服务器','Button');wait('核对服务器身份')
def register():
 shell('aa','force-stop',BUNDLE);shell('aa','start','-a','EntryAbility','-b',BUNDLE);time.sleep(2)
 enter();find(status()['fingerprint']);before=status()['auth_attempts'];fill('可信别名（可选），如实验室服务器','acceptance-local')
 click('加入可信服务器列表','Button');wait('已加入可信服务器列表');assert status()['auth_attempts']==before
 click('拒绝并断开','Button');wait('准备连接')
def match():
 enter();wait('已匹配可信服务器');before=status()['auth_attempts'];click('拒绝并断开','Button');wait('准备连接');assert status()['auth_attempts']==before

def mismatch():
 (DATA/'mode').write_text('alternate-key');enter();wait('警告：当前指纹与可信记录不一致。');find(status()['alternate_fingerprint'])
 before=status()['auth_attempts'];click('指纹已核对，更新可信记录','Button');assert status()['auth_attempts']==before;click('拒绝并断开','Button');wait('准备连接')
def updated():
 enter();wait('已匹配可信服务器');find(status()['alternate_fingerprint']);click('拒绝并断开','Button');wait('准备连接')
def remove():
 click('管理','Button');click('移除','Button');wait('已从可信服务器列表移除');wait('可信服务器（0）');(DATA/'mode').write_text('normal')
save('trusted-register-before-auth',register)
save('trusted-match-requires-confirmation',match)
save('trusted-mismatch-explicit-update',mismatch)
save('trusted-updated-match',updated)
save('trusted-remove',remove)
