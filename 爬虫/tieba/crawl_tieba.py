#!/usr/bin/env python3
"""采集百度贴吧（默认：中央财经大学吧）的帖子与楼层，写入 SQLite。

使用贴吧 WAP 版页面（https://tieba.baidu.com/mo/q/...），服务器直接渲染 HTML，
无需登录即可拿到：帖子列表（标题/作者/时间/回复数）+ 主楼全文。
注意：未登录时帖子页只返回主楼（回复楼层被登录墙挡住）；用浏览器登录贴吧后
复制 Cookie 到 TIEBA_COOKIE 环境变量，即可采到全部楼层回复。

数据映射：
  每个主题帖 -> posts 表（post_id=帖子数字 id，content=主楼内容，raw_json 含标题）
  每个楼层   -> comments 表（comment_id="帖子id:楼层号"）

用法示例：
  py crawl_tieba.py --max-threads 20
  py crawl_tieba.py --kw 北京大学 --max-pages 3 --max-threads 50
  py crawl_tieba.py --kw 中央财经大学 --db data/tieba.db

可选环境变量：
  TIEBA_COOKIE  浏览器登录贴吧后 F12 -> Network -> 任意请求 -> 复制 Cookie 头。
                带上后帖子页会返回全部楼层回复（否则只有主楼）。
  TIEBA_UA      浏览器 User-Agent（默认内置桌面 UA）

合规说明：仅采集公开可见内容，默认限速 1.5 秒/请求，落盘前删除手机号等身份字段。
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from pathlib import Path
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

# 允许直接运行本脚本（py tieba/crawl_tieba.py）时找到上级目录的 common 包
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.sanitize import remove_sensitive
from common.storage import Database, print_db_stats
from common.winssl import trust_windows_ca

BASE = "https://tieba.baidu.com"
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def build_session() -> requests.Session:
    session = requests.Session()
    trust_windows_ca(session)  # 信任 Windows 证书库，开着 Charles/Fiddler 也能爬
    session.headers.update({
        "User-Agent": os.environ.get("TIEBA_UA") or DEFAULT_UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": BASE + "/",
    })
    cookie = os.environ.get("TIEBA_COOKIE")
    if cookie:
        for part in cookie.split(";"):
            if "=" in part:
                key, value = part.strip().split("=", 1)
                session.cookies.set(key, value)
    return session


def warm_up(session: requests.Session) -> None:
    """先访问百度首页拿 BAIDUID 等基础 Cookie，否则贴吧直接 403。"""
    try:
        session.get("https://www.baidu.com/", timeout=15)
    except requests.RequestException:
        pass  # 预热失败也继续试，让 fetch 的重试去报错


def fetch(session: requests.Session, url: str, delay: float, retries: int = 3) -> requests.Response:
    for attempt in range(1, retries + 1):
        try:
            response = session.get(url, timeout=15)
        except requests.RequestException as exc:
            print(f"  网络错误，{2 ** attempt} 秒后重试（第 {attempt} 次）：{exc}", file=sys.stderr)
            time.sleep(2 ** attempt)
            continue
        if response.status_code == 403:  # 限流：贴吧对短时间大量请求会临时拒绝，等久一点再试
            wait = min(60, 10 * 2 ** (attempt - 1))
            if attempt >= retries:
                raise RuntimeError(
                    f"连续被 403 限流：{url}\n已入库的数据安全。请等 5-10 分钟再重跑"
                    "（会跳过已采集的帖子，从断点继续），或设置 TIEBA_COOKIE 后重试。"
                )
            print(f"  403 被限流，{wait} 秒后重试（第 {attempt} 次）…", file=sys.stderr)
            time.sleep(wait)
            continue
        if response.status_code != 200:
            print(f"  HTTP {response.status_code}，{2 ** attempt} 秒后重试：{url}", file=sys.stderr)
            time.sleep(2 ** attempt)
            continue
        return response
    raise RuntimeError(f"多次请求失败：{url}")


def save_snapshot(name: str, text: str) -> Path:
    """解析失败时保存页面 HTML 到 probe/ 目录，供分析。"""
    probe_dir = Path("probe")
    probe_dir.mkdir(exist_ok=True)
    path = probe_dir / f"{name}.html"
    path.write_text(text, encoding="utf-8")
    return path


# ---------- 解析（WAP 版页面） ----------

def parse_thread_list(html: str) -> list[dict]:
    """解析吧内列表页 /mo/q/m?kw=...，返回帖子列表。"""
    soup = BeautifulSoup(html, "lxml")
    threads: list[dict] = []
    for li in soup.select("ul#frslistcontent li[data-tid]"):
        tid = li.get("data-tid")
        title_node = li.select_one(".ti_title")
        title = title_node.get_text(" ", strip=True) if title_node else ""
        if not tid or not title:
            continue
        author_node = li.select_one(".ti_author")
        time_node = li.select_one(".ti_time")
        reply_node = li.select_one(".btn_reply .btn_icon")
        reply_num = reply_node.get_text(strip=True) if reply_node else "0"
        threads.append({
            "id": str(tid),
            "title": title,
            "author": author_node.get_text(strip=True) if author_node else "",
            "time": time_node.get_text(strip=True) if time_node else "",
            "reply_num": int(reply_num) if reply_num.isdigit() else 0,
        })
    return threads


def parse_thread_page(html: str) -> list[dict]:
    """解析帖子页 /mo/q/m?kz=...，返回楼层列表（第 1 个是主楼）。

    未登录时贴吧只返回主楼；带登录 Cookie 时返回全部楼层。
    """
    soup = BeautifulSoup(html, "lxml")
    floors: list[dict] = []
    for li in soup.select("ul#pblist li[data-info]"):
        try:
            info = json.loads(li.get("data-info"))
        except json.JSONDecodeError:
            info = {}
        content_node = li.select_one("div.content")
        content = content_node.get_text("\n", strip=True) if content_node else ""
        time_node = li.select_one(".list_item_time")
        floors.append({
            "floor": str(info.get("floor_num") or ""),
            "pid": str(info.get("pid") or ""),
            "author": info.get("un") or info.get("name_show") or "",
            "content": content,
            "time": time_node.get_text(strip=True) if time_node else "",
        })
    return floors


# ---------- 主流程 ----------

def crawl(args: argparse.Namespace) -> None:
    session = build_session()
    warm_up(session)
    list_tpl = f"{BASE}/mo/q/m?kw={{kw}}&pn={{pn}}"
    kw = quote(args.kw)
    db_path = Path(args.db)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    # 1. 翻列表页收集帖子（pn 是偏移量：每页 30 条，第 N 页 = 1 + (N-1)*30）
    threads: list[dict] = []
    for page in range(1, args.max_pages + 1):
        url = list_tpl.format(kw=kw, pn=1 + (page - 1) * 30)
        response = fetch(session, url, args.delay)
        found = parse_thread_list(response.text)
        if not found:
            saved = save_snapshot("tieba_list", response.text)
            print(
                f"列表第 {page} 页没解析到帖子（可能被验证码拦截或页面结构变了）。\n"
                f"页面已存到 {saved}。可先设置 TIEBA_COOKIE 重试。",
                file=sys.stderr,
            )
            raise RuntimeError("列表页解析失败")
        print(f"列表第 {page} 页：{len(found)} 个帖子", file=sys.stderr)
        threads.extend(found)
        time.sleep(args.delay * random.uniform(0.9, 1.4))

    # 2. 逐个帖子取楼层
    post_fields = {"content": "content", "author": "author", "post_time": "time"}
    comment_fields = {"content": "content", "author": "author", "comment_time": "time"}
    new_posts = 0
    new_comments = 0
    anonymous_hint_shown = False

    with Database(db_path, keep_sensitive=args.keep_sensitive) as db:
        for thread in threads:
            if new_posts >= args.max_threads:
                break
            tid = thread["id"]
            if db.post_exists(tid):
                print(f"  [{tid}] 已存在，跳过：{thread['title'][:30]}", file=sys.stderr)
                continue

            floors: list[dict] = []
            for pn in range(1, args.thread_pages + 1):
                response = fetch(session, f"{BASE}/mo/q/m?kz={tid}&pn={pn}", args.delay)
                page_floors = parse_thread_page(response.text)
                if not page_floors:
                    saved = save_snapshot(f"tieba_thread_{tid}_p{pn}", response.text)
                    print(f"  帖子 {tid} 第 {pn} 页没解析到楼层，页面已存到 {saved}", file=sys.stderr)
                    break
                floors.extend(page_floors)
                if len(page_floors) < 30:  # 一页不足 30 层说明到底了
                    break
                time.sleep(args.delay * random.uniform(0.9, 1.4))

            if not floors:
                print(f"  跳过 {tid}（一个楼层都没解析到）", file=sys.stderr)
                continue

            main = floors[0]
            record = {
                "id": tid,
                "title": thread["title"],
                "content": main["content"],
                "author": main["author"] or thread["author"],
                "time": main["time"] or thread["time"],
                "reply_num": thread["reply_num"],
                "url": f"{BASE}/p/{tid}",
            }
            db.upsert_post(tid, record, post_fields, 0)
            new_posts += 1
            for index, floor in enumerate(floors):
                cid = f"{tid}:{floor['floor'] or index + 1}"
                comment = {
                    "content": floor["content"],
                    "author": floor["author"],
                    "time": floor["time"],
                }
                if db.insert_comment(cid, tid, comment, comment_fields):
                    new_comments += 1
            db.commit()
            if len(floors) == 1 and thread["reply_num"] > 0 and not anonymous_hint_shown:
                anonymous_hint_shown = True
                print(
                    "提示：未登录只能采到主楼。浏览器登录贴吧后复制 Cookie 到环境变量 "
                    "TIEBA_COOKIE 再重跑，可采到全部楼层回复。",
                    file=sys.stderr,
                )
            print(
                f"  [{tid}] {thread['title'][:40]}：{len(floors)} 层（回复数显示 {thread['reply_num']}）",
                file=sys.stderr,
            )
            time.sleep(args.delay * random.uniform(0.9, 1.4))

    print("=== 采集完成 ===")
    print(f"帖子：新增 {new_posts}")
    print(f"楼层回复：新增 {new_comments}")
    print(f"数据库：{db_path}")
    print(f"提示：py crawl.py stats --db {db_path} 可查看概况")


def show_stats(db_path: str) -> int:
    """只查看数据库概况，不发起任何网络请求。"""
    path = Path(db_path)
    if not path.exists():
        print(f"数据库不存在：{path}", file=sys.stderr)
        return 1
    print_db_stats(path)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="采集百度贴吧公开内容（默认中央财经大学吧）")
    parser.add_argument("--kw", default="中央财经大学", help="贴吧名（默认：中央财经大学）")
    parser.add_argument("--max-pages", type=int, default=2, help="列表页数（每页约 30 个帖子）")
    parser.add_argument("--max-threads", type=int, default=20, help="最多采集多少个帖子")
    parser.add_argument("--thread-pages", type=int, default=1, help="每个帖子最多翻几页楼层")
    parser.add_argument("--delay", type=float, default=1.5, help="请求间隔秒数（默认 1.5）")
    parser.add_argument("--db", default="data/tieba.db", help="数据库路径")
    parser.add_argument("--keep-sensitive", action="store_true", help="保留手机号等身份字段（默认删除）")
    parser.add_argument("--stats", action="store_true", help="只查看数据库概况，不采集")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.stats:
        return show_stats(args.db)
    if args.max_pages <= 0 or args.max_threads <= 0 or args.delay < 0:
        print("--max-pages、--max-threads 必须大于 0，--delay 不能小于 0", file=sys.stderr)
        return 2
    try:
        crawl(args)
    except KeyboardInterrupt:
        print("\n已中断。已入库的数据不受影响，重跑即可续采。", file=sys.stderr)
        return 130
    except (requests.RequestException, RuntimeError, ValueError) as exc:
        print(f"采集失败：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
