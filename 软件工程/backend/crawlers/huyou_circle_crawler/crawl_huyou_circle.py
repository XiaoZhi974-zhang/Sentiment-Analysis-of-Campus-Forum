# -*- coding: utf-8 -*-
"""狐友·中财圈子定时爬虫入口（探针协议版）。

按 JSON Lines 输出事件到 stdout，供 backend/service/probe_manager.py 消费，
与 计算机网络/probe/probe.py 的事件协议完全一致：

  {"type": "post", "source": "huyou", "external_id": "huyou:1498...",
   "author": "...", "title": "...", "content": "...", "url": "",
   "published_at": "2026-11-30T21:15:03"}
  {"type": "status", "source": "huyou", "status": "ok", "http": 200,
   "items": 20, "new": 3, "latency_ms": 456, "ts": "..."}
  {"type": "error", "source": "huyou", "message": "...", "retry_in": 40.0, "ts": "..."}

特点：
  - 无账号、纯公开 API（MD5 签名），不碰微信登录态，无封号风险
  - 增量抓取：已抓 external_id 落盘记忆，重复运行只发新帖
  - 实时轮询：探针侧把间隔压到 ≤10 秒（跟随界面「轮询间隔」但更快），
    新帖出现后一个轮询周期内即入库；页间随机停 4~8 秒仅用于多页翻页限速，
    连续失败指数退避

用法（一般由 ProbeManager 自动拉起，也可手动调试）：
  python crawl_huyou_circle.py --source huyou --interval 10
  python crawl_huyou_circle.py --source huyou --interval 10 --once --pages 3
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

from huyou_client import (
    CIRCLE_ZHONGCAI_LUNTAN,
    HuyouClient,
    fetch_comments,
    fetch_feed_page,
)

STATE_DIR = Path(__file__).resolve().parents[2] / "data" / "crawler_state"
STATE_FILE = STATE_DIR / "huyou_circle_seen_ids.json"


def emit(event: dict) -> None:
    print(json.dumps(event, ensure_ascii=False), flush=True)


def log(message: str) -> None:
    print(f"[huyou_circle] {message}", file=sys.stderr, flush=True)


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def load_seen() -> list:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def save_seen(seen: list) -> None:
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(seen[-800:], ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        log(f"状态保存失败: {exc}")


def run(args: argparse.Namespace) -> None:
    client = HuyouClient()
    seen = set(load_seen())
    failures = 0
    log(f"圈子 {args.circle}，每轮 {args.pages} 页，间隔 {args.interval}s")

    while True:
        started = time.time()
        try:
            fetched = 0
            fresh_items = []
            score = 0
            for page in range(1, args.pages + 1):
                result = fetch_feed_page(client, args.circle, score=score,
                                         with_top=(page == 1))
                fetched += len(result["items"])
                for item in result["items"]:
                    if item["external_id"] in seen:
                        continue
                    seen.add(item["external_id"])
                    fresh_items.append(item)
                score = result["score"]
                if not result["has_more"]:
                    break
                if page < args.pages:
                    time.sleep(random.uniform(4.0, 8.0))  # 低频限速，别加速

            latency_ms = int((time.time() - started) * 1000)
            for item in fresh_items:
                if args.with_comments:
                    try:
                        comments = fetch_comments(client, item["feed_id"])
                        item["content"] += "\n[评论] " + "；".join(
                            f"{c['author'] or '匿名'}: {c['content']}" for c in comments[:5] if c["content"]
                        )
                    except Exception as exc:  # noqa: BLE001 - 评论失败不影响主帖
                        log(f"评论获取失败 {item['feed_id']}: {exc}")
                emit({"type": "post", "source": args.source, **{
                    k: item[k] for k in
                    ("external_id", "author", "title", "content", "url", "published_at")
                }})
            emit({
                "type": "status", "source": args.source, "status": "ok", "http": 200,
                "items": fetched, "new": len(fresh_items),
                "latency_ms": latency_ms, "ts": now_iso(),
            })
            failures = 0
            save_seen(list(seen))
        except Exception as exc:  # noqa: BLE001 - 探针需要兜住所有网络异常
            failures += 1
            delay = min(args.interval * (2 ** failures), 300)
            emit({
                "type": "error", "source": args.source,
                "message": f"{type(exc).__name__}: {exc}",
                "retry_in": round(delay + random.uniform(0, 1), 1),
                "ts": now_iso(),
            })
            log(f"抓取失败: {exc}")
            if args.once:
                break
            time.sleep(delay + random.uniform(0, 1))
            continue

        if args.once:
            break
        time.sleep(args.interval + random.uniform(0, 0.5))


def main() -> None:
    parser = argparse.ArgumentParser(description="狐友·中财圈子定时爬虫（探针协议）")
    parser.add_argument("--source", default="huyou", help="事件来源标识（探针协议字段）")
    parser.add_argument("--interval", type=float, default=10, help="轮询间隔（秒），实时抓取建议 ≤ 10")
    parser.add_argument("--once", action="store_true", help="只抓取一次后退出")
    parser.add_argument("--pages", type=int, default=1, help="每轮抓取页数（每页约 20 条）")
    parser.add_argument("--circle", default=CIRCLE_ZHONGCAI_LUNTAN,
                        help="圈子 ID，默认中财论坛（含树洞分区）")
    parser.add_argument("--with-comments", action="store_true", help="同时抓取每帖前几条评论（更慢）")
    args = parser.parse_args()
    run(args)


if __name__ == "__main__":
    main()
