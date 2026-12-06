# -*- coding: utf-8 -*-
"""心屿 CampusMind 后端入口。

运行（在 backend 目录）：
    pip install -r requirements.txt
    uvicorn main:app --host 127.0.0.1 --port 8000

环境变量：
    PROBE_AUTOSTART=1  启动时自动拉起探针（默认 1）
    PROBE_SOURCE=campus_wall  探针数据源 campus_wall（校园墙=狐友中财圈子+中财树洞）/ huyou / shudong_ui
    PROBE_INTERVAL=20  探针轮询间隔（秒）
    AI_API_KEY=...     配置后启用真实大模型，否则使用本地规则回复
    AI_BASE_URL=...    默认 https://api.deepseek.com/v1
    AI_MODEL=...       默认 deepseek-chat
"""

from __future__ import annotations

import json
import os
import posixpath
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse, RedirectResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import db  # noqa: E402
from service import auth, roles
from service import ai_proxy  # noqa: E402
from service.analysis_engine import AnalysisEngine  # noqa: E402
from service.doctors import get_doctor, list_doctors  # noqa: E402
from service.probe_manager import ProbeManager, SOURCE_SCRIPTS  # noqa: E402
from service.seed import seed_if_empty  # noqa: E402
from service.sentiment import analyze, crisis_check  # noqa: E402
from service.ws import FeedHub  # noqa: E402

FRONTEND_DIR = BASE_DIR.parent / "frontend"
# 树洞帖子卡片截图目录（爬虫裁剪保存，前端「查看原帖」展示）
CARD_SHOTS_DIR = BASE_DIR / "data" / "card_shots"


def card_filename(external_id: str) -> str:
    """external_id → 卡片文件名（冒号换下划线，避免 Windows 文件名非法）。"""
    return (external_id or "").replace(":", "_") + ".png"

hub = FeedHub()
manager = ProbeManager(hub.broadcast)
analysis_engine = AnalysisEngine()


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    interrupted = db.mark_interrupted_analysis_reports()
    if interrupted:
        print(f"[analysis] 已标记 {interrupted} 个中断的分析任务", flush=True)
    inserted = seed_if_empty()
    if inserted:
        print(f"[seed] 已写入 {inserted} 条演示帖子", flush=True)
    if os.getenv("PROBE_AUTOSTART", "1") != "0":
        source = os.getenv("PROBE_SOURCE", "campus_wall")
        interval = float(os.getenv("PROBE_INTERVAL", "20"))
        await manager.start(source, interval)
    yield
    await analysis_engine.shutdown()
    await manager.stop()


app = FastAPI(title="心屿 CampusMind API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(roles.router)

@app.middleware("http")
async def require_login(request: Request, call_next):
    path = posixpath.normpath(request.url.path.replace("\\", "/"))
    # All legacy analytics APIs and pages are administrator-only. Legacy booking
    # endpoints expose unscoped records and are retired in favor of workspace APIs.
    protected_api = path.startswith("/api/") and not path.startswith("/api/auth/")
    protected_page = path == "/dashboard" or path.startswith("/dashboard/") and path.endswith(".html")
    user = auth.identity(request.cookies.get(auth.COOKIE)) if protected_api or protected_page else None
    if (protected_api or protected_page) and not user:
        if protected_api: return JSONResponse({"detail":"请先登录"}, status_code=401)
        return RedirectResponse("/", status_code=303)
    if path.rstrip("/") in {"/api/appointments", "/api/doctors", "/api/ai/chat", "/api/ai/check"}:
        return JSONResponse({"detail":"请使用角色工作台"}, status_code=410)
    if protected_page:
        if user["role"] != "admin" or path.rsplit("/",1)[-1] in {"appointment.html","counsel.html"}:
            return RedirectResponse("/?home=1",status_code=303)
    if protected_api and not path.startswith("/api/workspace/"):
        allowed = "student" if path.startswith("/api/ai/") else "admin"
        if user["role"] != allowed: return JSONResponse({"detail":"无权访问此功能"},status_code=403)
    response = await call_next(request)
    if protected_api or protected_page or path.startswith("/api/auth/"):
        response.headers["Cache-Control"] = "no-store"
    elif path == "/" or path.endswith((".html", ".js", ".css")):
        # Revalidate local UI assets so fixes do not remain hidden by browser cache.
        response.headers["Cache-Control"] = "no-cache"
    return response


class AppointmentIn(BaseModel):
    doctor_id: str
    student_name: str = Field(min_length=1, max_length=40)
    contact: str = ""
    slot: str
    reason: str = ""


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatIn(BaseModel):
    messages: list[ChatMessage]


class CheckIn(BaseModel):
    text: str


class ProbeIn(BaseModel):
    source: str = "campus_wall"
    interval: float = 20.0


class RiskIn(BaseModel):
    risk_level: str


class AnalysisIn(BaseModel):
    hours: int = Field(default=24, ge=1, le=72)


@app.get("/api/network/ping")
async def network_ping() -> dict:
    """Authenticated application RTT target; no business queries or external I/O."""
    return {"ok": True}


@app.get("/api/health")
def health() -> dict:
    return {
        "ok": True,
        "posts": db.count_posts(),
        "ws_clients": hub.count,
        "ai_enabled": ai_proxy.enabled(),
        "probe": manager.status(),
        "analysis": analysis_engine.status(),
    }


@app.get("/api/probe/status")
def probe_status() -> dict:
    return manager.status()


@app.post("/api/probe/start")
async def probe_start(payload: ProbeIn) -> dict:
    if payload.source not in SOURCE_SCRIPTS:
        raise HTTPException(
            status_code=400,
            detail=f"source 仅支持 {' / '.join(sorted(SOURCE_SCRIPTS))}",
        )
    ok = await manager.start(payload.source, max(3.0, min(payload.interval, 600.0)))
    if not ok:
        raise HTTPException(status_code=500, detail="探针启动失败")
    return manager.status()


@app.post("/api/probe/stop")
async def probe_stop() -> dict:
    await manager.stop()
    return manager.status()


@app.get("/api/posts")
def api_posts(
    limit: int = 50,
    sentiment: str | None = None,
    risk: str | None = None,
    source: str | None = None,
) -> dict:
    items = db.list_posts(limit=limit, sentiment=sentiment, risk=risk, source=source)
    for item in items:
        # 树洞帖卡片截图（「查看原帖」弹窗用）；狐友帖走 url 链接，无需卡片
        item["has_card"] = bool(
            item.get("external_id")
            and (CARD_SHOTS_DIR / card_filename(item["external_id"])).is_file()
        )
    return {"items": items, "count": len(items)}


@app.get("/api/posts/{post_id}/card")
def api_post_card(post_id: int) -> FileResponse:
    """树洞帖子卡片截图：界面「查看原帖」展示（和树洞里看到的一致）。"""
    post = db.get_post(post_id)
    if not post or not post.get("external_id"):
        raise HTTPException(status_code=404, detail="帖子不存在")
    card = CARD_SHOTS_DIR / card_filename(post["external_id"])
    if not card.is_file():
        raise HTTPException(status_code=404, detail="该帖子暂无原帖截图（仅新抓取的树洞帖有）")
    return FileResponse(card, media_type="image/png")


@app.get("/api/posts/{post_id}/detail")
def api_post_detail(post_id: int) -> dict:
    """狐友帖详情：正文取库内全文，评论实时拉取狐友公开接口。

    狐友 Web 端没有帖子级深链（?feedId= 参数不被前端消费，只会打开
    圈子总页），所以界面内弹窗展示该帖详情（正文 + 评论 + 圈子链接）。
    """
    post = db.get_post(post_id)
    if not post:
        raise HTTPException(status_code=404, detail="帖子不存在")
    xid = post.get("external_id") or ""
    if not xid.startswith("huyou:"):
        raise HTTPException(status_code=404, detail="该接口仅支持狐友（中财论坛）帖子")
    feed_id = xid[len("huyou:"):]
    comments = None
    try:
        from crawlers.huyou_circle_crawler.huyou_client import (
            HuyouClient,
            fetch_comments,
        )
        comments = fetch_comments(HuyouClient(timeout=10), feed_id, limit=50)
    except Exception:  # noqa: BLE001 - 评论拉取失败不阻塞详情展示
        comments = None
    return {
        "post": post,
        "comments": comments,
        "circle_url": f"https://w.sohu.com/circle/1144391077613218304?feedId={feed_id}",
    }


@app.post("/api/posts/{post_id}/risk")
def api_set_risk(post_id: int, payload: RiskIn) -> dict:
    if payload.risk_level not in {"low", "medium", "high"}:
        raise HTTPException(status_code=400, detail="risk_level 仅支持 low / medium / high")
    if not db.set_risk_status(post_id, payload.risk_level):
        raise HTTPException(status_code=404, detail="帖子不存在")
    return {"ok": True, "post": db.get_post(post_id)}


@app.get("/api/stats/sentiment")
def api_stats(hours: int = 12) -> dict:
    result = db.stats_sentiment(hours)
    with roles.db() as c:
        result["appointments"] = c.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]
    return result


@app.get("/api/doctors")
def api_doctors() -> dict:
    return {"items": list_doctors()}


@app.get("/api/appointments")
def api_appointments(student_name: str | None = None, limit: int = 50) -> dict:
    items = db.list_appointments(student_name=student_name, limit=limit)
    return {"items": items, "count": len(items)}


@app.post("/api/appointments")
def api_create_appointment(payload: AppointmentIn) -> dict:
    doctor = get_doctor(payload.doctor_id)
    if not doctor:
        raise HTTPException(status_code=404, detail="心理老师不存在")
    if payload.slot not in doctor["slots"]:
        raise HTTPException(status_code=400, detail="时段不可预约")
    taken = db.list_appointments(limit=200)
    for item in taken:
        if item["doctor_id"] == payload.doctor_id and item["slot"] == payload.slot:
            raise HTTPException(status_code=409, detail="该时段已被预约")
    record = db.insert_appointment(
        {
            "doctor_id": doctor["id"],
            "doctor_name": doctor["name"],
            "student_name": payload.student_name.strip(),
            "contact": payload.contact.strip(),
            "slot": payload.slot,
            "reason": payload.reason.strip(),
        }
    )
    return record


@app.post("/api/ai/check")
def api_ai_check(payload: CheckIn) -> dict:
    text = payload.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="text 不能为空")
    return {"analysis": analyze(text), "crisis": crisis_check(text)}


@app.post("/api/ai/chat")
async def api_ai_chat(payload: ChatIn) -> StreamingResponse:
    messages = [
        {"role": m.role, "content": m.content}
        for m in payload.messages
        if m.role in {"user", "assistant"} and m.content.strip()
    ]
    if not messages:
        raise HTTPException(status_code=400, detail="messages 不能为空")

    async def event_stream():
        try:
            async for chunk in ai_proxy.stream_chat(messages):
                data = json.dumps({"delta": chunk}, ensure_ascii=False)
                yield f"data: {data}\n\n"
        except Exception as exc:  # noqa: BLE001 - 保证前端收到结束标记
            error = json.dumps({"error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False)
            yield f"data: {error}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/analysis", status_code=201)
async def api_analysis_start(payload: AnalysisIn) -> dict:
    hours = max(1, min(payload.hours, 72))
    try:
        run = await analysis_engine.start(hours)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"id": run.id, "status": run.status, "hours": hours}


@app.get("/api/analysis")
def api_analysis_list(limit: int = 20) -> dict:
    return {"items": db.list_analysis_reports(limit=limit)}


@app.get("/api/analysis/{report_id}")
def api_analysis_detail(report_id: int) -> dict:
    record = db.get_analysis_report(report_id)
    if not record:
        raise HTTPException(status_code=404, detail="分析报告不存在")
    return record


@app.get("/api/analysis/{report_id}/stream")
async def api_analysis_stream(
    report_id: int, request: Request, after: int = 0
) -> StreamingResponse:
    run = analysis_engine.get_run(report_id)
    if not run:
        raise HTTPException(status_code=404, detail="任务不存在或服务已重启，请查看历史报告")
    last_event = request.headers.get("last-event-id")
    if last_event and last_event.strip().isdigit():
        after = int(last_event.strip())
    return StreamingResponse(
        analysis_engine.stream(run, after),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/analysis/{report_id}/cancel")
async def api_analysis_cancel(report_id: int) -> dict:
    if not await analysis_engine.cancel(report_id):
        raise HTTPException(status_code=409, detail="任务不在运行中")
    return {"ok": True}


@app.websocket("/ws/feed")
async def ws_feed(websocket: WebSocket) -> None:
    if (auth.identity(websocket.cookies.get(auth.COOKIE)) or {}).get("role") != "admin":
        await websocket.close(code=1008)
        return
    await hub.connect(websocket)
    try:
        await websocket.send_json({"type": "hello", "posts": db.count_posts()})
        while True:
            message = await websocket.receive_text()
            # Preserve legacy text keepalives; diagnostics use bounded JSON pings.
            if len(message) <= 200:
                try:
                    payload = json.loads(message)
                except (ValueError, TypeError):
                    continue
                if isinstance(payload, dict) and payload.get("type") == "ping":
                    ping_id = payload.get("id")
                    if isinstance(ping_id, str) and len(ping_id) <= 80:
                        await websocket.send_json({"type": "pong", "id": ping_id})
    except WebSocketDisconnect:
        await hub.disconnect(websocket)
    except Exception:  # noqa: BLE001
        await hub.disconnect(websocket)


if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="site")
