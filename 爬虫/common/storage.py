"""SQLite 入库：posts / comments / crawl_state 三张表。

原始 JSON 整条保存（默认已脱敏），同时按 fields 配置提取常用列方便查询。
post_id / comment_id 冲突时跳过，天然支持断点重跑、增量采集。
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .paths import MISSING, get_path
from .sanitize import remove_sensitive

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
    post_id       TEXT PRIMARY KEY,
    raw_json      TEXT NOT NULL,
    detail_json   TEXT,
    content       TEXT,
    author        TEXT,
    post_time     TEXT,
    like_count    INTEGER,
    comment_count INTEGER,
    source_page   INTEGER,
    fetched_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS comments (
    comment_id   TEXT PRIMARY KEY,
    post_id      TEXT NOT NULL,
    raw_json     TEXT NOT NULL,
    content      TEXT,
    author       TEXT,
    comment_time TEXT,
    fetched_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_comments_post ON comments (post_id);
CREATE TABLE IF NOT EXISTS crawl_state (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""

NUMERIC_COLUMNS = ("like_count", "comment_count")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def extract_fields(record: dict, mapping: dict) -> dict[str, Any]:
    """按 fields 配置从一条记录里提取各列的值，取不到为 None。"""
    out: dict[str, Any] = {}
    for column, path in (mapping or {}).items():
        if not path:
            continue
        value = get_path(record, str(path))
        if value is MISSING:
            value = None
        if column in NUMERIC_COLUMNS:
            if isinstance(value, bool) or value is None:
                value = None
            else:
                try:
                    value = int(value)
                except (TypeError, ValueError):
                    value = None
        elif value is not None:
            value = str(value)
        out[column] = value
    return out


def print_db_stats(db_path: str | Path) -> None:
    """打印数据库概况：帖子数、评论数、最新 5 条帖子。"""
    path = Path(db_path)
    if not path.exists():
        print(f"数据库不存在：{path}")
        return
    conn = sqlite3.connect(str(path))
    try:
        posts = conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
        comments = conn.execute("SELECT COUNT(*) FROM comments").fetchone()[0]
        print(f"帖子：{posts} 条")
        print(f"楼层回复：{comments} 条")
        if posts:
            print("\n最新 5 条帖子：")
            for post_id, content, post_time in conn.execute(
                "SELECT post_id, content, post_time FROM posts ORDER BY rowid DESC LIMIT 5"
            ):
                text = (content or "(content 为空，见 raw_json)").replace("\n", " ")[:60]
                print(f"  [{post_id}] {post_time or '无时间'}  {text}")
    finally:
        conn.close()


class Database:
    def __init__(self, path: str | Path, keep_sensitive: bool = False):
        self.path = Path(path)
        self.conn = sqlite3.connect(str(self.path))
        self.keep_sensitive = keep_sensitive
        with self.conn:
            self.conn.executescript(SCHEMA)

    def __enter__(self) -> "Database":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def close(self) -> None:
        self.conn.close()

    def commit(self) -> None:
        self.conn.commit()

    # ---------- 帖子 ----------

    def post_exists(self, post_id: str) -> bool:
        return self.conn.execute("SELECT 1 FROM posts WHERE post_id = ?", (post_id,)).fetchone() is not None

    def upsert_post(self, post_id: str, record: dict, fields: dict, source_page: int) -> bool:
        """插入新帖子；已存在返回 False。"""
        exists = self.conn.execute("SELECT 1 FROM posts WHERE post_id = ?", (post_id,)).fetchone()
        if exists:
            return False
        values = extract_fields(record, fields)
        self.conn.execute(
            "INSERT INTO posts (post_id, raw_json, content, author, post_time,"
            " like_count, comment_count, source_page, fetched_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                post_id,
                _dump(remove_sensitive(record, self.keep_sensitive)),
                values.get("content"),
                values.get("author"),
                values.get("post_time"),
                values.get("like_count"),
                values.get("comment_count"),
                source_page,
                _now(),
            ),
        )
        return True

    def update_post_detail(self, post_id: str, detail: dict, fields: dict) -> None:
        """用详情接口的数据补充帖子行；已有值不被 NULL 覆盖。"""
        values = extract_fields(detail, fields)
        self.conn.execute(
            "UPDATE posts SET detail_json = ?,"
            " content = COALESCE(?, content),"
            " author = COALESCE(?, author),"
            " post_time = COALESCE(?, post_time),"
            " like_count = COALESCE(?, like_count),"
            " comment_count = COALESCE(?, comment_count)"
            " WHERE post_id = ?",
            (
                _dump(remove_sensitive(detail, self.keep_sensitive)),
                values.get("content"),
                values.get("author"),
                values.get("post_time"),
                values.get("like_count"),
                values.get("comment_count"),
                post_id,
            ),
        )

    # ---------- 评论 ----------

    def insert_comment(self, comment_id: str, post_id: str, record: dict, fields: dict) -> bool:
        """插入评论；重复返回 False。comment_id 建议用 "帖子id:评论id" 防止跨帖冲突。"""
        values = extract_fields(record, fields)
        cursor = self.conn.execute(
            "INSERT OR IGNORE INTO comments (comment_id, post_id, raw_json, content, author, comment_time, fetched_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                comment_id,
                post_id,
                _dump(remove_sensitive(record, self.keep_sensitive)),
                values.get("content"),
                values.get("author"),
                values.get("comment_time"),
                _now(),
            ),
        )
        return cursor.rowcount > 0

    # ---------- 状态 ----------

    def get_state(self, key: str) -> str | None:
        row = self.conn.execute("SELECT value FROM crawl_state WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def set_state(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO crawl_state (key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
