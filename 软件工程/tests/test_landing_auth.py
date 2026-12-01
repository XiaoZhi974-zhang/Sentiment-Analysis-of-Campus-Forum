import os,sys,tempfile
from pathlib import Path
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[2]
stage=root/'软件工程/frontend'
os.environ['PROBE_AUTOSTART']='0'
with tempfile.TemporaryDirectory() as tmp:
 os.environ['CM_DB_PATH']=str(Path(tmp)/'app.db')
 sys.path.insert(0,str(root/'软件工程/backend'))
 from service import auth
 auth.DB=Path(tmp)/'accounts.sqlite3'
 from main import app
 from fastapi.testclient import TestClient
 from fastapi.staticfiles import StaticFiles
 app.routes[-1].app=StaticFiles(directory=str(stage),html=True)
 client=TestClient(app)
 for route in ['/', '/landing.html','/app.js','/assets/landing-cherry.jpg']:
  r=client.get(route);assert r.status_code==200,(route,r.status_code)
 assert 'landingFrame' in client.get('/').text
 assert client.get('/api/auth/me').status_code==401
 account={'username':'landing-test','password':'demo123456','role':'student'}
 r=client.post('/api/auth/register',json=account);assert r.status_code==201,r.text
 assert 'httponly' in r.headers['set-cookie'].lower()
 assert client.get('/api/auth/me').json()['username']==account['username']
 assert client.get('/api/workspace/profile').status_code==200
 assert client.get('/api/posts').status_code==403
 assert client.post('/api/auth/logout',json={}).status_code==200
 assert client.get('/api/auth/me').status_code==401
 assert client.get('/api/workspace/profile').status_code==401
 assert client.post('/api/auth/login',json={**account,'password':'wrong'}).status_code==401
 assert client.post('/api/auth/login',json=account).status_code==200
 assert client.get('/api/auth/me').json()['role']=='student'
 print('PASS: hosted landing/assets, registration, HttpOnly cookie, session restore, workspace access, role isolation, logout, wrong/right password')
