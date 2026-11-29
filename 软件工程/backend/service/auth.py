"""Session authentication with server-assigned roles and counselor approval."""
import hashlib, hmac, secrets, sqlite3, time, os
from pathlib import Path
from contextlib import contextmanager
from typing import Literal
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
router = APIRouter(prefix='/api/auth')
DB = Path(__file__).resolve().parents[1] / 'data' / 'accounts.sqlite3'
COOKIE = 'heartisland_session'
TTL = 8 * 3600
@contextmanager
def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    try:
        conn.executescript('CREATE TABLE IF NOT EXISTS accounts(username TEXT PRIMARY KEY, salt TEXT NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT \'student\', status TEXT NOT NULL DEFAULT \'approved\'); CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, username TEXT NOT NULL, expires INTEGER NOT NULL);')
        cols={r['name'] for r in conn.execute('PRAGMA table_info(accounts)')}
        for col,default in [('role','student'),('status','approved')]:
            if col not in cols: conn.execute(f"ALTER TABLE accounts ADD COLUMN {col} TEXT NOT NULL DEFAULT '{default}'")
        conn.commit()
        with conn: yield conn
    finally: conn.close()
def digest(pw,salt): return hashlib.pbkdf2_hmac('sha256',pw.encode(),bytes.fromhex(salt),310000).hex()
def token_hash(token): return hashlib.sha256(token.encode()).hexdigest()
def identity(token):
    if not token or len(token)>150: return None
    with connect() as conn:
        row=conn.execute('SELECT a.username,a.role FROM sessions s JOIN accounts a ON a.username=s.username WHERE s.token_hash=? AND s.expires>? AND a.status=\'approved\'',(token_hash(token),int(time.time()))).fetchone()
    return dict(row) if row else None
def current(token):
    user=identity(token); return user['username'] if user else None
def require(request,*roles):
    user=identity(request.cookies.get(COOKIE))
    if not user: raise HTTPException(401,'请先登录')
    if roles and user['role'] not in roles: raise HTTPException(403,'无权访问此功能')
    return user
class Credentials(BaseModel):
    username: str = Field(min_length=1,max_length=40)
    password: str = Field(min_length=1,max_length=128)
    role: Literal['student','counselor','admin']='student'
    invite: str = Field(default='',max_length=200)
def start_session(username,role,request,response):
    token=secrets.token_urlsafe(32)
    with connect() as conn:
        conn.execute('DELETE FROM sessions WHERE expires<=?',(int(time.time()),))
        old=request.cookies.get(COOKIE)
        if old: conn.execute('DELETE FROM sessions WHERE token_hash=?',(token_hash(old),))
        conn.execute('INSERT INTO sessions VALUES(?,?,?)',(token_hash(token),username,int(time.time())+TTL))
    response.set_cookie(COOKIE,token,max_age=TTL,httponly=True,samesite='strict',secure=request.url.scheme=='https',path='/')
    return {'username':username,'role':role,'status':'approved'}
def status_message(status):
    return {'pending':'等待管理员审核','rejected':'审核未通过','approved':'账号已经注册过，请直接登录'}.get(status,'账号不可用')
@router.post('/register',status_code=201)
def register(data:Credentials,request:Request,response:Response):
    name=data.username.strip()
    if not name or len(data.password)<6: raise HTTPException(400,'用户名不能为空，密码至少 6 位')
    if data.role=='admin':
        invite=os.getenv('ADMIN_REGISTRATION_CODE','')
        if not invite or not hmac.compare_digest(invite,data.invite): raise HTTPException(403,'管理员注册需要部署者配置的有效邀请码')
    salt=secrets.token_hex(16); status='pending' if data.role=='counselor' else 'approved'
    with connect() as conn:
        row=conn.execute('SELECT role,status FROM accounts WHERE username=?',(name,)).fetchone()
        if row: raise HTTPException(409,status_message(row['status']) if row['role']==data.role else '账号已经注册过，请使用原角色登录')
        try: conn.execute('INSERT INTO accounts(username,salt,password_hash,role,status) VALUES(?,?,?,?,?)',(name,salt,digest(data.password,salt),data.role,status))
        except sqlite3.IntegrityError: raise HTTPException(409,'账号已经注册过')
    if status=='pending': return {'status':'pending','message':'申请已提交，等待管理员审核'}
    return start_session(name,data.role,request,response)
@router.post('/login')
def login(data:Credentials,request:Request,response:Response):
    name=data.username.strip()
    with connect() as conn: row=conn.execute('SELECT salt,password_hash,role,status FROM accounts WHERE username=?',(name,)).fetchone()
    if not row or not hmac.compare_digest(digest(data.password,row['salt']),row['password_hash']) or row['role']!=data.role: raise HTTPException(401,'用户名、密码或角色错误')
    if row['status']!='approved': raise HTTPException(403,status_message(row['status']))
    return start_session(name,row['role'],request,response)
@router.get('/me')
def me(request:Request): return require(request)
@router.post('/logout')
def logout(request:Request,response:Response):
    token=request.cookies.get(COOKIE)
    if token:
        with connect() as conn: conn.execute('DELETE FROM sessions WHERE token_hash=?',(token_hash(token),))
    response.delete_cookie(COOKIE,path='/')
    return {'ok':True}
