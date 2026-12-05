# -*- coding: utf-8 -*-
"""SQLite 存取层：帖子、预约、统计。"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

DB_PATH = Path(
    os.getenv("CM_DB_PATH") or (Path(__file__).resolve().parent / "data" / "app.db")
)
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

# 进程内写锁：多线程（探针突发入库 / API 写操作）并发写 SQLite 时，
# 逐条建连并切 WAL 模式会偶发 "attempt to write a readonly database"，
# 用锁串行化写入即可根治；写操作另带一次自动重试兜底。
_write_lock = threading.Lock()


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=10000")
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _with_write_retry(fn):
    """写操作装饰器：串行化 + 偶发 readonly/locked 自动重试。"""
    def wrapper(*args, **kwargs):
        with _write_lock:
            last: Exception | None = None
            for attempt in range(3):
                try:
                    return fn(*args, **kwargs)
                except sqlite3.OperationalError as exc:  # WAL 瞬时竞争
                    last = exc
                    time.sleep(0.15 * (attempt + 1))
            raise last  # type: ignore[misc]
    return wrapper


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT NOT NULL,
                external_id TEXT NOT NULL,
                author TEXT,
                title TEXT NOT NULL,
                content TEXT,
                url TEXT,
                published_at TEXT,
                sentiment TEXT NOT NULL,
                score REAL NOT NULL DEFAULT 0,
                keywords TEXT NOT NULL DEFAULT '[]',
                risk_level TEXT NOT NULL DEFAULT 'low',
                reason TEXT,
                created_at TEXT NOT NULL,
                UNIQUE(source, external_id)
            );
            CREATE INDEX IF NOT EXISTS idx_posts_created ON posts(created_at);
            CREATE INDEX IF NOT EXISTS idx_posts_sentiment ON posts(sentiment);
            CREATE INDEX IF NOT EXISTS idx_posts_risk ON posts(risk_level);

            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                doctor_id TEXT NOT NULL,
                doctor_name TEXT NOT NULL,
                student_name TEXT NOT NULL,
                contact TEXT,
                slot TEXT NOT NULL,
                reason TEXT,
                status TEXT NOT NULL DEFAULT '已预约',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS analysis_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                window_hours INTEGER NOT NULL,
                title TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued',
                phase TEXT NOT NULL DEFAULT '',
                progress INTEGER NOT NULL DEFAULT 0,
                mode TEXT NOT NULL DEFAULT 'rule',
                degraded INTEGER NOT NULL DEFAULT 1,
                ir_json TEXT,
                error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_analysis_status ON analysis_reports(status);
            CREATE INDEX IF NOT EXISTS idx_analysis_created ON analysis_reports(created_at);
            """
        )


def _row_to_post(row: sqlite3.Row) -> dict:
    post = dict(row)
    try:
        post["keywords"] = json.loads(post.get("keywords") or "[]")
    except ValueError:
        post["keywords"] = []
    return post


@_with_write_retry
def insert_post(post: dict) -> dict | None:
    """插入帖子，重复（source + external_id）时返回 None。"""
    payload = {
        "source": post.get("source") or "unknown",
        "external_id": str(post.get("external_id") or ""),
        "author": post.get("author") or "匿名",
        "title": (post.get("title") or "").strip() or "（无标题）",
        "content": post.get("content") or "",
        "url": post.get("url") or "",
        "published_at": post.get("published_at") or None,
        "sentiment": post.get("sentiment") or "neutral",
        "score": float(post.get("score") or 0),
        "keywords": json.dumps(post.get("keywords") or [], ensure_ascii=False),
        "risk_level": post.get("risk_level") or "low",
        "reason": post.get("reason") or "",
        "created_at": post.get("created_at") or now_iso(),
    }
    with get_conn() as conn:
        cursor = conn.execute(
            """
            INSERT OR IGNORE INTO posts
                (source, external_id, author, title, content, url, published_at,
                 sentiment, score, keywords, risk_level, reason, created_at)
            VALUES
                (:source, :external_id, :author, :title, :content, :url, :published_at,
                 :sentiment, :score, :keywords, :risk_level, :reason, :created_at)
            """,
            payload,
        )
        if cursor.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM posts WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return _row_to_post(row) if row else None


def update_post_by_external_id(external_id: str, fields: dict) -> dict | None:
    """按 external_id 更新帖子字段（爬虫点进详情页补全正文用）。

    仅允许白名单字段，避免误改 sentiment/risk 等分析结果。
    """
    allowed = {"title", "content", "published_at", "author"}
    sets: list[str] = []
    params: dict = {"external_id": external_id}
    for key, value in (fields or {}).items():
        if key not in allowed or value is None:
            continue
        sets.append(f"{key} = :{key}")
        params[key] = value
    if not sets:
        return None
    with get_conn() as conn:
        cursor = conn.execute(
            f"UPDATE posts SET {', '.join(sets)} WHERE external_id = :external_id",
            params,
        )
        if cursor.rowcount == 0:
            return None
        row = conn.execute(
            "SELECT * FROM posts WHERE external_id = ?", (external_id,)
        ).fetchone()
    return _row_to_post(row) if row else None


def count_posts() -> int:
    with get_conn() as conn:
        return int(conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0])


def list_posts(
    limit: int = 50,
    sentiment: str | None = None,
    risk: str | None = None,
    source: str | None = None,
) -> list[dict]:
    clauses = []
    params: list = []
    if sentiment in {"positive", "neutral", "negative"}:
        clauses.append("sentiment = ?")
        params.append(sentiment)
    if risk in {"low", "medium", "high"}:
        clauses.append("risk_level = ?")
        params.append(risk)
    if source:
        clauses.append("source = ?")
        params.append(source)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(max(1, min(limit, 200)))
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM posts {where} ORDER BY datetime(created_at) DESC, id DESC LIMIT ?",
            params,
        ).fetchall()
    return [_row_to_post(row) for row in rows]


def get_post(post_id: int) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    return _row_to_post(row) if row else None


@_with_write_retry
def set_risk_status(post_id: int, risk_level: str) -> bool:
    if risk_level not in {"low", "medium", "high"}:
        return False
    with get_conn() as conn:
        cursor = conn.execute("UPDATE posts SET risk_level = ? WHERE id = ?", (risk_level, post_id))
        return cursor.rowcount > 0


def stats_sentiment(hours: int = 12) -> dict:
    hours = max(1, min(hours, 72))
    cutoff = (datetime.now().astimezone() - timedelta(hours=hours - 1)).replace(
        minute=0, second=0, microsecond=0
    )
    with get_conn() as conn:
        total = int(conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0])
        counts = {
            row["sentiment"]: int(row["n"])
            for row in conn.execute("SELECT sentiment, COUNT(*) AS n FROM posts GROUP BY sentiment")
        }
        risk_counts = {
            row["risk_level"]: int(row["n"])
            for row in conn.execute("SELECT risk_level, COUNT(*) AS n FROM posts GROUP BY risk_level")
        }
        appointment_count = int(conn.execute("SELECT COUNT(*) FROM appointments").fetchone()[0])
        recent_rows = conn.execute(
            "SELECT sentiment, created_at FROM posts WHERE datetime(created_at) >= datetime(?)",
            (cutoff.isoformat(timespec="seconds"),),
        ).fetchall()

    buckets = []
    labels = []
    for offset in range(hours):
        bucket_start = cutoff + timedelta(hours=offset)
        labels.append(bucket_start.strftime("%H:00"))
        buckets.append({"positive": 0, "neutral": 0, "negative": 0})

    for row in recent_rows:
        try:
            created = datetime.fromisoformat(row["created_at"])
        except (TypeError, ValueError):
            continue
        delta_hours = int((created - cutoff).total_seconds() // 3600)
        if 0 <= delta_hours < hours and row["sentiment"] in buckets[delta_hours]:
            buckets[delta_hours][row["sentiment"]] += 1

    positive = counts.get("positive", 0)
    neutral = counts.get("neutral", 0)
    negative = counts.get("negative", 0)
    positive_rate = round(positive / total * 100, 1) if total else 0.0
    negative_rate = round(negative / total * 100, 1) if total else 0.0

    return {
        "total": total,
        "positive": positive,
        "neutral": neutral,
        "negative": negative,
        "positive_rate": positive_rate,
        "negative_rate": negative_rate,
        "risk_high": risk_counts.get("high", 0),
        "risk_medium": risk_counts.get("medium", 0),
        "appointments": appointment_count,
        "hours": hours,
        "labels": labels,
        "series": {
            "positive": [bucket["positive"] for bucket in buckets],
            "neutral": [bucket["neutral"] for bucket in buckets],
            "negative": [bucket["negative"] for bucket in buckets],
        },
    }


@_with_write_retry
def insert_appointment(item: dict) -> dict:
    payload = {
        "doctor_id": item["doctor_id"],
        "doctor_name": item["doctor_name"],
        "student_name": item["student_name"],
        "contact": item.get("contact") or "",
        "slot": item["slot"],
        "reason": item.get("reason") or "",
        "status": "已预约",
        "created_at": now_iso(),
    }
    with get_conn() as conn:
        cursor = conn.execute(
            """
            INSERT INTO appointments
                (doctor_id, doctor_name, student_name, contact, slot, reason, status, created_at)
            VALUES
                (:doctor_id, :doctor_name, :student_name, :contact, :slot, :reason, :status, :created_at)
            """,
            payload,
        )
        row = conn.execute("SELECT * FROM appointments WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return dict(row)


def list_appointments(student_name: str | None = None, limit: int = 50) -> list[dict]:
    params: list = []
    where = ""
    if student_name:
        where = "WHERE student_name = ?"
        params.append(student_name)
    params.append(max(1, min(limit, 200)))
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM appointments {where} ORDER BY datetime(created_at) DESC LIMIT ?",
            params,
        ).fetchall()
    return [dict(row) for row in rows]


def list_posts_since(hours: int = 24, limit: int = 200) -> list[dict]:
    """按时间窗口取帖子，用于深度分析快照。"""
    hours = max(1, min(hours, 72))
    limit = max(1, min(limit, 500))
    cutoff = datetime.now().astimezone() - timedelta(hours=hours)
    conn = get_conn()
    try:
        rows = conn.execute(
            """
            SELECT * FROM posts
            WHERE datetime(created_at) >= datetime(?)
            ORDER BY datetime(created_at) DESC, id DESC
            LIMIT ?
            """,
            (cutoff.isoformat(timespec="seconds"), limit),
        ).fetchall()
    finally:
        conn.close()
    return [_row_to_post(row) for row in rows]


_ANALYSIS_SUMMARY_FIELDS = (
    "id",
    "window_hours",
    "title",
    "status",
    "phase",
    "progress",
    "mode",
    "degraded",
    "error",
    "created_at",
    "updated_at",
)


def _report_summary(row: sqlite3.Row) -> dict:
    item = {key: row[key] for key in _ANALYSIS_SUMMARY_FIELDS}
    item["degraded"] = bool(item["degraded"])
    return item


@_with_write_retry
def insert_analysis_report(window_hours: int, title: str) -> dict:
    timestamp = now_iso()
    conn = get_conn()
    try:
        cursor = conn.execute(
            """
            INSERT INTO analysis_reports
                (window_hours, title, status, phase, progress, mode, degraded, created_at, updated_at)
            VALUES (?, ?, 'queued', '', 0, 'rule', 1, ?, ?)
            """,
            (int(window_hours), title, timestamp, timestamp),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM analysis_reports WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
    finally:
        conn.close()
    return _report_summary(row)


@_with_write_retry
def update_analysis_report(report_id: int, **fields) -> bool:
    allowed = {"title", "status", "phase", "progress", "mode", "degraded", "ir_json", "error"}
    updates = {key: value for key, value in fields.items() if key in allowed}
    if not updates:
        return False
    updates["updated_at"] = now_iso()
    assignments = ", ".join(f"{key} = ?" for key in updates)
    params = list(updates.values()) + [report_id]
    conn = get_conn()
    try:
        cursor = conn.execute(
            f"UPDATE analysis_reports SET {assignments} WHERE id = ?", params
        )
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def get_analysis_report(report_id: int) -> dict | None:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM analysis_reports WHERE id = ?", (report_id,)
        ).fetchone()
    finally:
        conn.close()
    if not row:
        return None
    item = _report_summary(row)
    raw = row["ir_json"]
    if raw:
        try:
            item["ir"] = json.loads(raw)
        except ValueError:
            item["ir"] = None
    else:
        item["ir"] = None
    return item


def list_analysis_reports(limit: int = 20) -> list[dict]:
    limit = max(1, min(limit, 100))
    conn = get_conn()
    try:
        rows = conn.execute(
            """
            SELECT id, window_hours, title, status, phase, progress, mode,
                   degraded, error, created_at, updated_at
            FROM analysis_reports
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    finally:
        conn.close()
    return [_report_summary(row) for row in rows]


@_with_write_retry
def mark_interrupted_analysis_reports() -> int:
    conn = get_conn()
    try:
        cursor = conn.execute(
            """
            UPDATE analysis_reports
            SET status = 'failed', error = '服务重启导致任务中断', updated_at = ?
            WHERE status IN ('queued', 'running')
            """,
            (now_iso(),),
        )
        conn.commit()
        return cursor.rowcount
    finally:
        conn.close()
