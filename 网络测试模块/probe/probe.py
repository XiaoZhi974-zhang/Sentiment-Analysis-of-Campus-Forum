#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校园墙实时探针。

从公开站点（水木社区 RSS / 百度热搜）或本地模拟源抓取帖子，按 JSON Lines
输出事件，供后端任务管理器消费。只用标准库，方便单独运行和答辩演示。

事件格式：
  {"type": "status", "source": "smth", "status": "ok", "http": 200,
   "items": 10, "new": 2, "latency_ms": 123, "ts": "..."}
  {"type": "post", "source": "smth", "external_id": "...", "author": "...",
   "title": "...", "content": "...", "url": "...", "published_at": "..."}
  {"type": "error", "source": "smth", "message": "...", "retry_in": 40.0,
   "ts": "..."}

用法：
  python probe.py --source smth --interval 20
  python probe.py --source baidu --interval 30 --once
  python probe.py --source mock --interval 5
  python probe.py --source smth --proxy http://127.0.0.1:7897   # 需要时手动指定代理
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import random
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

STATE_FILE = Path(__file__).with_name(".probe_state.json")
SMTH_URL = "https://www.newsmth.net/nForum/rss/topten"
BAIDU_URL = "https://top.baidu.com/api/board?platform=wise&tab=realtime"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36 CampusMindProbe/1.0"
)

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

MOCK_POSTS = [
    ("图书馆四楼靠窗的位置真的绝了，下午的阳光晒得人想睡觉，但期末周还是得卷。", "匿名同学"),
    ("今天高数小测终于及格了，感谢室友昨晚给我讲了三遍泰勒展开。", "大二小李"),
    ("食堂新开的麻辣香锅排队二十分钟，味道还行，就是有点咸。", "干饭人"),
    ("社团招新面试好紧张，学长学姐问的问题比想象中温柔，希望能过。", "大一新生"),
    ("连续三天失眠，一闭眼就是论文和答辩，感觉自己快撑不住了。", "深夜树洞"),
    ("校园里那棵银杏黄了，拍照的人比落叶还多，挺可爱的。", "摄影社"),
    ("室友最近总是独来独往，问他也不说，有点担心他。", "匿名同学"),
    ("考研自习室认识了一个很努力的女生，每天互相打卡，突然觉得没那么孤单。", "备考人"),
    ("投了十几份实习简历都没有回音，开始怀疑自己是不是真的不行。", "大三焦虑中"),
    ("今天在操场跑了五公里，耳机里放着喜欢的歌，整个人都轻松了。", "夜跑者"),
    ("小组作业又是我一个人干活，真的会谢，但也不好意思撕破脸。", "匿名同学"),
    ("失恋一个月了，还是会路过那家奶茶店想起他，希望能早点走出来。", "匿名树洞"),
    ("拿到了心仪公司的暑期实习 offer，第一时间给爸妈打了电话。", "准实习生"),
    ("宿舍楼下有人一直哭，我在阳台看了很久，要不要下去问问？", "住楼上的"),
    ("最近总觉得活着没意思，做什么都提不起劲，不知道该怎么办。", "匿名"),
    ("期末复习计划又崩了，图书馆坐到闭馆还是没看完一章。", "期末人"),
    ("今天被老师当众表扬了，虽然只是一个小作业，但开心了一整天。", "小透明"),
    ("和家里打电话又吵架了，他们不理解我为什么不想考公。", "迷茫大三"),
    ("学校心理中心可以免费预约，去过一次，老师很温柔，推荐给需要的同学。", "过来人"),
    ("其实很多人都和你一样，在深夜怀疑自己，但天亮以后还是会继续走。", "匿名鼓励"),
]


def emit(event: dict) -> None:
    print(json.dumps(event, ensure_ascii=False), flush=True)


def log(message: str) -> None:
    print(f"[probe] {message}", file=sys.stderr, flush=True)


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(state: dict) -> None:
    try:
        STATE_FILE.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        log(f"状态保存失败: {exc}")


def http_get(url: str, state: dict, key: str, timeout: int = 15):
    """带 ETag / Last-Modified 条件请求的 GET。返回 (bytes|None, status, headers)。"""
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/rss+xml, application/json, text/xml;q=0.9, */*;q=0.8",
    }
    cache = state.setdefault(key, {})
    if cache.get("etag"):
        headers["If-None-Match"] = cache["etag"]
    if cache.get("last_modified"):
        headers["If-Modified-Since"] = cache["last_modified"]

    request = urllib.request.Request(url, headers=headers)
    try:
        with OPENER.open(request, timeout=timeout) as response:
            raw = response.read()
            cache["etag"] = response.headers.get("ETag")
            cache["last_modified"] = response.headers.get("Last-Modified")
            return raw, response.status, response.headers
    except urllib.error.HTTPError as exc:
        if exc.code == 304:
            return None, 304, exc.headers
        raise


def clean_html(text: str) -> str:
    text = re.sub(r"<br\s*/?>", "\n", text or "", flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    # RSS 正文用 &nbsp; 对齐「发信人 / 标 题」，先归一成普通空格再按行过滤
    text = html.unescape(text).replace("\xa0", " ")
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        compact = re.sub(r"\s+", "", stripped)
        if compact.startswith(("发信人:", "标题:", "发信站:", "来源:", "修改:", "※来源:", "[FROM:")):
            continue
        if compact.startswith("--"):
            continue
        lines.append(stripped)
    text = re.sub(r"\s+", " ", " ".join(lines)).strip()
    return text[:280]


def parse_xml(raw: bytes):
    """按 XML 声明解码后再解析，兼容水木 RSS 的 gb2312 编码。"""
    match = re.match(rb"<\?xml[^>]*encoding=[\"']([\w-]+)[\"']", raw)
    encoding = match.group(1).decode("ascii") if match else "utf-8"
    try:
        text = raw.decode(encoding, errors="replace")
    except LookupError:
        text = raw.decode("gb18030", errors="replace")
    text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text)
    return ET.fromstring(text)


def parse_rfc822(value: str) -> str:
    try:
        parsed = parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            return parsed.isoformat(timespec="seconds")
        return parsed.astimezone().isoformat(timespec="seconds")
    except (TypeError, ValueError, OverflowError):
        return ""


def fetch_smth(state: dict):
    raw, status, _ = http_get(SMTH_URL, state, "smth")
    if status == 304:
        return None, status, 0
    root = parse_xml(raw)
    channel = root.find("channel")
    items = []
    for item in channel.findall("item") if channel is not None else []:
        title = (item.findtext("title") or "").strip()
        if not title:
            continue
        link = (item.findtext("link") or "").strip()
        guid = (item.findtext("guid") or link or title).strip()
        author = (item.findtext("author") or "水木用户").strip()
        content = clean_html(item.findtext("description") or "")
        published_at = parse_rfc822((item.findtext("pubDate") or "").strip())
        items.append(
            {
                "external_id": guid,
                "author": author,
                "title": title,
                "content": content,
                "url": link,
                "published_at": published_at,
            }
        )
    return items, status, len(items)


def fetch_baidu(state: dict):
    raw, status, _ = http_get(BAIDU_URL, state, "baidu")
    if status == 304:
        return None, status, 0
    payload = json.loads(raw.decode("utf-8"))
    cards = (payload.get("data") or {}).get("cards") or []
    items = []
    for card in cards:
        for block in card.get("content") or []:
            for index, entry in enumerate(block.get("content") or [], start=1):
                word = (entry.get("word") or "").strip()
                if not word:
                    continue
                rank = entry.get("index") or index
                hot_tag = entry.get("hotTag") or entry.get("newHotName") or ""
                if isinstance(hot_tag, str) and hot_tag.isdigit():
                    hot_tag = ""
                content = f"百度热搜第 {rank} 位"
                if hot_tag:
                    content += f" · {hot_tag}"
                items.append(
                    {
                        "external_id": "baidu-" + hashlib.sha1(word.encode("utf-8")).hexdigest()[:16],
                        "author": "百度热搜",
                        "title": word,
                        "content": content,
                        "url": entry.get("url") or "",
                        "published_at": "",
                    }
                )
                if len(items) >= 20:
                    return items, status, len(items)
    return items, status, len(items)


def fetch_mock(state: dict):
    count = random.randint(2, 4)
    items = []
    for _ in range(count):
        content, author = random.choice(MOCK_POSTS)
        title = content if len(content) <= 32 else content[:32] + "…"
        items.append(
            {
                "external_id": "mock-" + uuid.uuid4().hex[:16],
                "author": author,
                "title": title,
                "content": content,
                "url": "",
                "published_at": now_iso(),
            }
        )
    return items, 200, len(items)


SOURCES = {
    "smth": fetch_smth,
    "baidu": fetch_baidu,
    "mock": fetch_mock,
}


def run(args: argparse.Namespace) -> None:
    global OPENER
    if args.proxy:
        OPENER = urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": args.proxy, "https": args.proxy})
        )
        log(f"使用代理: {args.proxy}")
    else:
        log("直连模式（忽略系统代理）")

    state = load_state()
    seen = set(state.get(args.source, {}).get("seen") or [])
    failures = 0
    fetcher = SOURCES[args.source]

    while True:
        started = time.time()
        try:
            items, status, fetched = fetcher(state)
            latency_ms = int((time.time() - started) * 1000)
            if status == 304:
                emit(
                    {
                        "type": "status",
                        "source": args.source,
                        "status": "not_modified",
                        "http": 304,
                        "items": 0,
                        "new": 0,
                        "latency_ms": latency_ms,
                        "ts": now_iso(),
                    }
                )
                failures = 0
            else:
                new_items = [item for item in items or [] if item["external_id"] not in seen]
                for item in new_items:
                    emit({"type": "post", "source": args.source, **item})
                    seen.add(item["external_id"])
                emit(
                    {
                        "type": "status",
                        "source": args.source,
                        "status": "ok",
                        "http": status,
                        "items": fetched,
                        "new": len(new_items),
                        "latency_ms": latency_ms,
                        "ts": now_iso(),
                    }
                )
                failures = 0
            state.setdefault(args.source, {})["seen"] = list(seen)[-800:]
            state.setdefault(args.source, {})["last_ok"] = now_iso()
            save_state(state)
        except Exception as exc:  # noqa: BLE001 - 探针需要兜住所有网络异常
            failures += 1
            delay = min(args.interval * (2 ** failures), 300)
            emit(
                {
                    "type": "error",
                    "source": args.source,
                    "message": f"{type(exc).__name__}: {exc}",
                    "retry_in": round(delay + random.uniform(0, 1), 1),
                    "ts": now_iso(),
                }
            )
            log(f"抓取失败: {exc}")
            if args.once:
                break
            time.sleep(delay + random.uniform(0, 1))
            continue

        if args.once:
            break
        time.sleep(args.interval + random.uniform(0, 0.5))


def main() -> None:
    parser = argparse.ArgumentParser(description="校园墙实时探针")
    parser.add_argument("--source", choices=sorted(SOURCES), default="smth")
    parser.add_argument("--interval", type=float, default=20, help="轮询间隔（秒）")
    parser.add_argument("--once", action="store_true", help="只抓取一次后退出")
    parser.add_argument("--proxy", default="", help="可选 HTTP 代理，例如 http://127.0.0.1:7897")
    args = parser.parse_args()
    run(args)


if __name__ == "__main__":
    main()
