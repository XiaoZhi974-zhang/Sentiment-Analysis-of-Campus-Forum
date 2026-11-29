"""Private role-specific workflow. No consultation text or student details in admin aggregates."""
import base64, binascii, json, time
from datetime import datetime, timedelta
from contextlib import contextmanager
from typing import Literal
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field
from service import auth, ai_proxy
from service.sentiment import crisis_check
router=APIRouter(prefix='/api/workspace')
SCHEMA='''
CREATE TABLE IF NOT EXISTS profiles(username TEXT PRIMARY KEY REFERENCES accounts(username), display_name TEXT NOT NULL DEFAULT '', contact TEXT NOT NULL DEFAULT '', bio TEXT NOT NULL DEFAULT '', avatar TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS slots(id INTEGER PRIMARY KEY AUTOINCREMENT, counselor TEXT NOT NULL REFERENCES accounts(username), slot TEXT NOT NULL, UNIQUE(counselor,slot));
CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY AUTOINCREMENT, student TEXT NOT NULL REFERENCES accounts(username), counselor TEXT NOT NULL REFERENCES accounts(username), slot TEXT NOT NULL, created INTEGER NOT NULL, UNIQUE(counselor,slot), UNIQUE(student,slot));
CREATE TABLE IF NOT EXISTS questions(id INTEGER PRIMARY KEY AUTOINCREMENT, student TEXT NOT NULL REFERENCES accounts(username), counselor TEXT NOT NULL REFERENCES accounts(username), question TEXT NOT NULL, answer TEXT NOT NULL DEFAULT '', created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY AUTOINCREMENT, booking INTEGER UNIQUE NOT NULL REFERENCES bookings(id), counselor TEXT NOT NULL REFERENCES accounts(username), rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5), comment TEXT NOT NULL, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS reflections(username TEXT PRIMARY KEY REFERENCES accounts(username), summary TEXT NOT NULL, encouragement TEXT NOT NULL, source TEXT NOT NULL, updated INTEGER NOT NULL);
'''
@contextmanager
def db():
    with auth.connect() as c:
        c.executescript(SCHEMA)
        yield c

def rows(c,sql,args=()): return [dict(r) for r in c.execute(sql,args)]
def now(): return int(time.time())
def name(user): return user['username']
def profile(c,u):
    r=c.execute('SELECT display_name,contact,bio,avatar FROM profiles WHERE username=?',(u,)).fetchone()
    return dict(r) if r else {'display_name':'','contact':'','bio':'','avatar':''}
def valid_counselor(c,u):
    if not c.execute("SELECT 1 FROM accounts WHERE username=? AND role='counselor' AND status='approved'",(u,)).fetchone(): raise HTTPException(404,'咨询师不存在或尚未通过审核')
def completed(slot):
    return datetime.strptime(slot,'%Y-%m-%dT%H:%M')+timedelta(minutes=50)<=datetime.now()
def valid_slot(s):
    try:
        d=datetime.strptime(s,'%Y-%m-%dT%H:%M')
        if d.strftime('%Y-%m-%dT%H:%M')!=s or d<=datetime.now() or d>datetime.now()+timedelta(days=365): raise ValueError()
    except ValueError: raise HTTPException(400,'请选择未来一年内的有效时间')
    return s
class ProfileIn(BaseModel):
    display_name:str=Field(default='',max_length=40)
    contact:str=Field(default='',max_length=200)
    bio:str=Field(default='',max_length=2000)
    avatar:str=Field(default='',max_length=1500000)
@router.get('/profile')
def get_profile(request:Request):
    u=auth.require(request,'student','counselor')
    with db() as c: return {**u,**profile(c,name(u))}
@router.put('/profile')
def set_profile(data:ProfileIn,request:Request):
    u=auth.require(request,'student','counselor'); a=data.avatar
    if a:
        try:
            header,encoded=a.split(',',1); raw=base64.b64decode(encoded,validate=True)
            ok=(header=='data:image/png;base64' and raw.startswith(b'\x89PNG\r\n\x1a\n')) or (header=='data:image/jpeg;base64' and raw.startswith(b'\xff\xd8\xff')) or (header=='data:image/webp;base64' and raw[:4]==b'RIFF' and raw[8:12]==b'WEBP')
            if not ok or len(raw)>1024*1024: raise ValueError()
        except (ValueError,binascii.Error): raise HTTPException(400,'头像须为不超过1MB的 PNG、JPEG 或 WebP 图片')
    with db() as c: c.execute('INSERT INTO profiles VALUES(?,?,?,?,?) ON CONFLICT(username) DO UPDATE SET display_name=excluded.display_name,contact=excluded.contact,bio=excluded.bio,avatar=excluded.avatar',(name(u),data.display_name.strip(),data.contact.strip(),data.bio.strip(),a))
    return {'ok':True}
@router.get('/counselors')
def counselors(request:Request):
    auth.require(request,'student')
    with db() as c:
        result=[]
        for row in rows(c,"SELECT username FROM accounts WHERE role='counselor' AND status='approved' ORDER BY username"):
            u=row['username']; p=profile(c,u)
            s=rows(c,'SELECT slot FROM slots WHERE counselor=? AND slot>? AND NOT EXISTS(SELECT 1 FROM bookings b WHERE b.counselor=slots.counselor AND b.slot=slots.slot) ORDER BY slot',(u,datetime.now().strftime('%Y-%m-%dT%H:%M')))
            rating=c.execute('SELECT COUNT(*) n,AVG(rating) avg FROM reviews WHERE counselor=?',(u,)).fetchone()
            result.append({'username':u,**p,'slots':[x['slot'] for x in s],'rating':dict(rating)})
        return result
def check_overlap(c,counselor,slot,exclude=-1):
    t=datetime.strptime(slot,'%Y-%m-%dT%H:%M')
    for r in c.execute('SELECT slot FROM slots WHERE counselor=? AND id<>?',(counselor,exclude)):
        if abs((datetime.strptime(r['slot'],'%Y-%m-%dT%H:%M')-t).total_seconds())<3000: raise HTTPException(409,'预约时段不能重叠（每次50分钟）')
class SlotIn(BaseModel): slot:str=Field(max_length=16)
@router.get('/slots')
def slots(request:Request):
    u=auth.require(request,'counselor')
    with db() as c: return rows(c,'SELECT id,slot,EXISTS(SELECT 1 FROM bookings b WHERE b.counselor=slots.counselor AND b.slot=slots.slot) booked FROM slots WHERE counselor=? ORDER BY slot',(name(u),))
@router.post('/slots')
def add_slot(data:SlotIn,request:Request):
    u=auth.require(request,'counselor'); s=valid_slot(data.slot)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        check_overlap(c,name(u),s)
        c.execute('INSERT INTO slots(counselor,slot) VALUES(?,?)',(name(u),s))
    return {'ok':True}
@router.put('/slots/{slot_id}')
def edit_slot(slot_id:int,data:SlotIn,request:Request):
    u=auth.require(request,'counselor'); new=valid_slot(data.slot)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        r=c.execute('SELECT slot FROM slots WHERE id=? AND counselor=?',(slot_id,name(u))).fetchone()
        if not r: raise HTTPException(404,'时段不存在')
        if c.execute('SELECT 1 FROM bookings WHERE counselor=? AND slot=?',(name(u),r['slot'])).fetchone(): raise HTTPException(409,'已预约时段不可修改')
        if c.execute('SELECT 1 FROM slots WHERE counselor=? AND slot=? AND id<>?',(name(u),new,slot_id)).fetchone(): raise HTTPException(409,'该时段已经存在')
        check_overlap(c,name(u),new,slot_id)
        c.execute('UPDATE slots SET slot=? WHERE id=?',(new,slot_id))
    return {'ok':True}
@router.delete('/slots/{slot_id}')
def delete_slot(slot_id:int,request:Request):
    u=auth.require(request,'counselor')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        r=c.execute('SELECT slot FROM slots WHERE id=? AND counselor=?',(slot_id,name(u))).fetchone()
        if not r: raise HTTPException(404,'时段不存在')
        if c.execute('SELECT 1 FROM bookings WHERE counselor=? AND slot=?',(name(u),r['slot'])).fetchone(): raise HTTPException(409,'已预约时段不可删除')
        c.execute('DELETE FROM slots WHERE id=?',(slot_id,))
    return {'ok':True}
class BookingIn(SlotIn): counselor:str=Field(max_length=40)
@router.post('/bookings')
def book(data:BookingIn,request:Request):
    u=auth.require(request,'student'); s=valid_slot(data.slot)
    with db() as c:
        c.execute('BEGIN IMMEDIATE'); valid_counselor(c,data.counselor)
        if not c.execute('SELECT 1 FROM slots WHERE counselor=? AND slot=?',(data.counselor,s)).fetchone(): raise HTTPException(400,'时段不可预约')
        if c.execute('SELECT 1 FROM bookings WHERE (counselor=? OR student=?) AND slot=?',(data.counselor,name(u),s)).fetchone(): raise HTTPException(409,'该时段已被预约或与您的预约冲突')
        for row in c.execute('SELECT slot FROM bookings WHERE student=?',(name(u),)):
            if abs((datetime.strptime(row['slot'],'%Y-%m-%dT%H:%M')-datetime.strptime(s,'%Y-%m-%dT%H:%M')).total_seconds())<3000: raise HTTPException(409,'与您的预约时间重叠')
        c.execute('INSERT INTO bookings(student,counselor,slot,created) VALUES(?,?,?,?)',(name(u),data.counselor,s,now()))
    return {'ok':True}
@router.get('/bookings')
def bookings(request:Request):
    u=auth.require(request,'student','counselor'); col=u['role']
    with db() as c:
        data=rows(c,f'SELECT b.id,b.student,b.counselor,b.slot,b.created, EXISTS(SELECT 1 FROM reviews r WHERE r.booking=b.id) reviewed FROM bookings b WHERE b.{col}=? ORDER BY slot DESC',(name(u),))
        other='counselor' if col=='student' else 'student'
        for r in data:
            p=profile(c,r[other]); r['other_name']=p['display_name'] or r[other]; r['other_contact']=p['contact']; r['can_review']=col=='student' and not r['reviewed'] and completed(r['slot'])
        return data
class QuestionIn(BaseModel):
    counselor:str=Field(max_length=40); question:str=Field(min_length=1,max_length=3000)
@router.post('/questions')
def ask(data:QuestionIn,request:Request):
    u=auth.require(request,'student')
    if not data.question.strip(): raise HTTPException(400,'请输入问题')
    with db() as c:
        valid_counselor(c,data.counselor); c.execute('INSERT INTO questions(student,counselor,question,created) VALUES(?,?,?,?)',(name(u),data.counselor,data.question.strip(),now()))
    return {'ok':True}
@router.get('/questions')
def questions(request:Request):
    u=auth.require(request,'student','counselor')
    with db() as c: return rows(c,f"SELECT id,student,counselor,question,answer,created FROM questions WHERE {u['role']}=? ORDER BY id DESC",(name(u),))
class AnswerIn(BaseModel): answer:str=Field(min_length=1,max_length=4000)
@router.put('/questions/{qid}')
def answer(qid:int,data:AnswerIn,request:Request):
    u=auth.require(request,'counselor')
    if not data.answer.strip(): raise HTTPException(400,'请输入答复')
    with db() as c:
        if not c.execute('UPDATE questions SET answer=? WHERE id=? AND counselor=?',(data.answer.strip(),qid,name(u))).rowcount: raise HTTPException(404,'问题不存在')
    return {'ok':True}
class ReviewIn(BaseModel):
    rating:int=Field(ge=1,le=5); comment:str=Field(default='',max_length=1000)
@router.post('/reviews/{booking_id}')
def review(booking_id:int,data:ReviewIn,request:Request):
    u=auth.require(request,'student')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        b=c.execute('SELECT counselor,slot FROM bookings WHERE id=? AND student=?',(booking_id,name(u))).fetchone()
        if not b: raise HTTPException(404,'预约不存在')
        if not completed(b['slot']): raise HTTPException(400,'预约时间结束后方可评价')
        if c.execute('SELECT 1 FROM reviews WHERE booking=?',(booking_id,)).fetchone(): raise HTTPException(409,'该预约已评价')
        c.execute('INSERT INTO reviews(booking,counselor,rating,comment,created) VALUES(?,?,?,?,?)',(booking_id,b['counselor'],data.rating,data.comment.strip(),now()))
    return {'ok':True}
@router.get('/reviews')
def reviews(request:Request):
    u=auth.require(request,'counselor')
    with db() as c: return rows(c,'SELECT rating,comment FROM reviews WHERE counselor=? ORDER BY id DESC',(name(u),))
@router.get('/applications')
def applications(request:Request):
    auth.require(request,'admin')
    with db() as c: return rows(c,"SELECT username,status FROM accounts WHERE role='counselor' ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END,username")
class Decision(BaseModel): status:Literal['approved','rejected']
@router.put('/applications/{username}')
def decide(username:str,data:Decision,request:Request):
    auth.require(request,'admin')
    with db() as c:
        if not c.execute("UPDATE accounts SET status=? WHERE username=? AND role='counselor' AND status='pending'",(data.status,username)).rowcount: raise HTTPException(409,'申请不存在或已处理')
    return {'ok':True}
@router.get('/counselor-stats')
def stats(request:Request):
    auth.require(request,'admin'); cutoff=now()-30*86400
    with db() as c:
        out=[]
        for r in rows(c,"SELECT username FROM accounts WHERE role='counselor' AND status='approved' ORDER BY username"):
            u=r['username']; count=c.execute('SELECT COUNT(*) FROM bookings WHERE counselor=? AND created>=?',(u,cutoff)).fetchone()[0]
            rv=rows(c,'SELECT rating,comment FROM reviews WHERE counselor=? AND created>=? ORDER BY id DESC',(u,cutoff))
            out.append({'username':u,'display_name':profile(c,u)['display_name'] or u,'bookings':count,'review_count':len(rv),'average':round(sum(x['rating'] for x in rv)/len(rv),1) if rv else None,'reviews':rv})
        return out
DEFAULT_WORDS='近期没有 AI 交流记录。欢迎在愿意的时候与 AI 聊聊；每一次照顾自己，都是值得肯定的进步。'
@router.get('/reflection')
def reflection(request:Request):
    u=auth.require(request,'student')
    with db() as c:
        r=c.execute('SELECT summary,encouragement,source,updated FROM reflections WHERE username=? AND updated>=?',(name(u),now()-7*86400)).fetchone()
    return {**(dict(r) if r else {'summary':'无','encouragement':DEFAULT_WORDS,'source':'none'}),'ai_enabled':ai_proxy.enabled()}
class Msg(BaseModel): role:Literal['user','assistant']; content:str=Field(min_length=1,max_length=4000)
class ChatIn(BaseModel):
    messages:list[Msg]=Field(min_length=1,max_length=20)
    consent:bool=False
@router.post('/chat')
async def chat(data:ChatIn,request:Request):
    u=auth.require(request,'student')
    if data.messages[-1].role!='user': raise HTTPException(400,'最后一条必须为用户消息')
    if not data.consent: raise HTTPException(400,'请先确认交流及近期摘要的处理说明')
    messages=[{'role':m.role,'content':m.content} for m in data.messages]
    source='local'; summary='本次交流已记录；当前未获得 AI 生成的近期感受回顾。'; encouragement='愿意表达自己的感受，就是值得肯定的一步。'
    text=messages[-1]['content']; crisis=crisis_check(text)['crisis']
    if crisis:
        reply=ai_proxy._fallback_reply(messages); summary='交流中出现需要关注的安全信号，建议尽快联系可信赖的人或专业支持。'; encouragement='你的安全很重要，寻求帮助是值得肯定的行动。'
    else:
        try:
            reply=await ai_proxy.complete(messages,temperature=.5,max_tokens=600)
            raw=await ai_proxy.complete(messages+[{'role':'assistant','content':reply}],system_prompt='仅根据当前对话生成非诊断性心理感受回顾和积极鼓励。不得诊断、评分或断言心理疾病，不引用姓名等身份信息。仅输出 JSON 对象，键 summary 和 encouragement，均为简洁中文字符串。',max_tokens=350)
            obj=json.loads(raw.strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip())
            summary=str(obj['summary'])[:600]; encouragement=str(obj['encouragement'])[:600]; source='ai'
        except Exception:
            reply=ai_proxy._fallback_reply(messages)
    with db() as c: c.execute('INSERT INTO reflections VALUES(?,?,?,?,?) ON CONFLICT(username) DO UPDATE SET summary=excluded.summary,encouragement=excluded.encouragement,source=excluded.source,updated=excluded.updated',(name(u),summary,encouragement,source,now()))
    return {'reply':reply,'source':source,'crisis':crisis}
