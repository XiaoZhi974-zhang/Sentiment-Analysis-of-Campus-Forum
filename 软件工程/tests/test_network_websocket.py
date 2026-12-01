import os,sys,tempfile,types
from pathlib import Path
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[2]
backend=root/'软件工程/backend'
staged=backend/'main.py'
os.environ['PROBE_AUTOSTART']='0';os.environ['ADMIN_REGISTRATION_CODE']='network-ws-test'
with tempfile.TemporaryDirectory() as tmp:
 os.environ['CM_DB_PATH']=str(Path(tmp)/'app.db');sys.path.insert(0,str(backend))
 from service import auth
 import db
 auth.DB=Path(tmp)/'auth.sqlite3';db.init_db()
 module=types.ModuleType('links_test_main');module.__file__=str(backend/'main.py');sys.modules[module.__name__]=module
 exec(compile(staged.read_text(encoding='utf-8-sig'),str(staged),'exec'),module.__dict__)
 from fastapi.testclient import TestClient
 from starlette.websockets import WebSocketDisconnect
 admin=TestClient(module.app)
 r=admin.post('/api/auth/register',json={'username':'network-ws-admin','password':'pw123456','role':'admin','invite':'network-ws-test'});assert r.status_code==201,r.text
 with admin.websocket_connect('/ws/feed') as ws:
  assert ws.receive_json()['type']=='hello'
  ws.send_text('ping')
  ws.send_json({'type':'ping','id':'heartbeat-test'})
  assert ws.receive_json()=={'type':'pong','id':'heartbeat-test'}
  ws.send_json({'type':'ping','id':'x'*81})
  ws.send_json({'type':'ping','id':'next-valid'})
  assert ws.receive_json()=={'type':'pong','id':'next-valid'}
 assert module.hub.count==0
 student=TestClient(module.app);student.post('/api/auth/register',json={'username':'network-ws-student','password':'pw123456','role':'student'})
 for client in [student,TestClient(module.app)]:
  try:
   with client.websocket_connect('/ws/feed') as ws:raise AssertionError('Unauthorized connection')
  except WebSocketDisconnect as exc:assert exc.code==1008
 print('PASS: authenticated heartbeat pong, legacy ping compatibility, bounded IDs, socket cleanup, student/anonymous rejected')
