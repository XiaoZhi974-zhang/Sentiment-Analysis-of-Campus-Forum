import os,sys,tempfile,types
from pathlib import Path
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[2]
backend=root/'软件工程/backend'
staged=backend/'main.py'
os.environ['PROBE_AUTOSTART']='0'
os.environ['ADMIN_REGISTRATION_CODE']='network-test-invite'
with tempfile.TemporaryDirectory() as tmp:
 os.environ['CM_DB_PATH']=str(Path(tmp)/'app.db')
 sys.path.insert(0,str(backend))
 from service import auth
 auth.DB=Path(tmp)/'accounts.sqlite3'
 module=types.ModuleType('network_test_main');module.__file__=str(backend/'main.py');sys.modules[module.__name__]=module
 exec(compile(staged.read_text(encoding='utf-8-sig'),str(staged),'exec'),module.__dict__)
 from fastapi.testclient import TestClient
 client=TestClient(module.app)
 assert client.get('/api/network/ping').status_code==401
 student=TestClient(module.app)
 assert student.post('/api/auth/register',json={'username':'network-student','password':'pw123456','role':'student'}).status_code==201
 assert student.get('/api/network/ping').status_code==403
 admin=TestClient(module.app)
 assert admin.post('/api/auth/register',json={'username':'network-admin','password':'pw123456','role':'admin','invite':'network-test-invite'}).status_code==201
 response=admin.get('/api/network/ping');assert response.status_code==200,response.text
 assert response.json()=={'ok':True}
 assert response.headers.get('cache-control')=='no-store'
 assert admin.get('/api/probe/status').status_code==200
 assert admin.post('/api/auth/logout',json={}).status_code==200
 assert admin.get('/api/network/ping').status_code==401
 print('PASS: anonymous/student rejected; admin ping and probe access; no-store; logout revokes access')
