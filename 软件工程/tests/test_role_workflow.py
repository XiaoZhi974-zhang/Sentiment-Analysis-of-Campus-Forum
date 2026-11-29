import os,tempfile,sys
from pathlib import Path
from datetime import datetime,timedelta
os.environ['ADMIN_REGISTRATION_CODE']='test-secret-local'; os.environ['PROBE_AUTOSTART']='0'; os.environ.pop('AI_API_KEY',None)
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from service import auth,roles
from main import app
from fastapi.testclient import TestClient
with tempfile.TemporaryDirectory() as t:
 auth.DB=Path(t)/'test.sqlite3'
 a,s,c,z=map(lambda _: TestClient(app),range(4))
 def req(client,method,path,status=200,body=None):
  r=client.request(method,path,**({'json':body} if body is not None else {}),follow_redirects=False); assert r.status_code==status,(method,path,r.status_code,r.text[:500]); return r.json() if 'application/json' in r.headers.get('content-type','') else r
 def reg(client,n,role,status=201,invite=''):
  return req(client,'POST','/api/auth/register',status,dict(username=n,password='pw123456',role=role,invite=invite))
 def login(client,n,role,status=200):return req(client,'POST','/api/auth/login',status,dict(username=n,password='pw123456',role=role))
 def w(client,m,p,status=200,body=None):return req(client,m,'/api/workspace/'+p,status,body)
 reg(a,'adm','admin',403);reg(a,'adm','admin',invite='test-secret-local');reg(s,'stu','student');reg(z,'stu2','student');reg(c,'doctor','counselor');reg(c,'doctor','counselor',409);login(c,'doctor','counselor',403);reg(c,'bad','counselor');w(a,'PUT','applications/bad',body={'status':'rejected'});login(c,'bad','counselor',403);assert '审核未通过' in reg(c,'bad','counselor',409)['detail'];w(a,'PUT','applications/doctor',body={'status':'approved'});assert '账号已经注册过' in reg(c,'doctor','counselor',409)['detail'];login(c,'doctor','counselor');login(z,'stu','admin',401)
 assert w(s,'GET','reflection')['summary']=='无';w(s,'GET','applications',403);w(c,'GET','counselor-stats',403);w(a,'GET','bookings',403);w(a,'GET','questions',403);w(a,'GET','reflection',403);w(s,'GET','slots',403);req(s,'GET','/api/posts',403);req(c,'GET','/api/analysis',403);req(s,'GET','/dashboard/feed.html',303);req(a,'GET','/dashboard/feed.html');req(a,'GET','/api/appointments',410);req(c,'GET','/api/probe/status',403)
 try:
  with s.websocket_connect('/ws/feed') as ws: raise AssertionError('student websocket allowed')
 except Exception as exc:
  from starlette.websockets import WebSocketDisconnect
  assert isinstance(exc,WebSocketDisconnect) and exc.code==1008,repr(exc)
 w(c,'PUT','profile',body={'display_name':'李老师','contact':'demo','bio':'介绍','avatar':''});assert w(s,'GET','counselors')[0]['display_name']=='李老师'
 future=(datetime.now()+timedelta(days=1)).strftime('%Y-%m-%dT%H:%M'); future2=(datetime.now()+timedelta(days=2)).strftime('%Y-%m-%dT%H:%M');w(c,'POST','slots',body={'slot':future});slotid=w(c,'GET','slots')[0]['id'];w(c,'PUT','slots/'+str(slotid),body={'slot':future2});w(s,'POST','bookings',body={'counselor':'doctor','slot':future2});w(z,'POST','bookings',409,{'counselor':'doctor','slot':future2});w(c,'DELETE','slots/'+str(slotid),409); assert not w(z,'GET','bookings'); b=w(s,'GET','bookings')[0];w(s,'POST','reviews/'+str(b['id']),400,{'rating':5});w(z,'POST','reviews/'+str(b['id']),404,{'rating':5})
 w(s,'POST','questions',body={'counselor':'doctor','question':'私人问题'});q=w(c,'GET','questions')[0];assert not w(z,'GET','questions');w(c,'PUT','questions/'+str(q['id']),body={'answer':'答复'});assert w(s,'GET','questions')[0]['answer']=='答复'
 with roles.db() as db:db.execute('UPDATE bookings SET slot=? WHERE id=?',((datetime.now()-timedelta(days=1)).strftime('%Y-%m-%dT%H:%M'),b['id']))
 w(s,'POST','reviews/'+str(b['id']),body={'rating':5,'comment':'谢谢老师'});w(s,'POST','reviews/'+str(b['id']),409,{'rating':5});assert w(c,'GET','reviews')==[{'rating':5,'comment':'谢谢老师'}]; stats=w(a,'GET','counselor-stats');assert stats[0]['bookings']==1 and 'stu' not in str(stats)
 w(s,'POST','chat',400,{'messages':[{'role':'user','content':'今天心情很好'}]});res=w(s,'POST','chat',body={'messages':[{'role':'user','content':'今天心情很好'}],'consent':True});assert res['reply'] and res['source']=='local';assert w(s,'GET','reflection')['source']=='local';assert w(z,'GET','reflection')['summary']=='无';req(s,'POST','/api/auth/logout',body={});req(s,'GET','/api/workspace/profile',401)
 print('PASS: registration / approvals / roles / websocket / privacy / profile / slot edit / booking conflicts / Q&A / anonymous reviews / AI fallback / logout')
