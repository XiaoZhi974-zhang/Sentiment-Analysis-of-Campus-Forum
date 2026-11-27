#!/usr/bin/env python3
"""采集高校 BBS 论坛的公开 RSS 主题索引，写入 SQLite。

支持站点（均为 nForum 系统，RSS 格式一致）：
  byr      北邮人论坛 bbs.byr.cn（十大热门/工作/推荐/焦点/失物招领/公告）
  newsmth  水木社区 newsmth.net（按版面，如大学生活 CampusLife）

RSS 的 description 里包含主帖正文，所以每个条目 = 标题+作者+时间+正文。
楼层回复无法通过匿名渠道获取（水木帖子页有游客验证码、北邮人页面是登录墙），
本脚本只采集主题帖。

用法示例：
  py crawl_bbs.py --site byr
  py crawl_bbs.py --site byr --feeds topten,job,recommend --db data/byr.db
  py crawl_bbs.py --site newsmth --boards CampusLife,Graduate --db data/newsmth.db
  py crawl_bbs.py --site byr --stats

合规：只读站点公开提供的 RSS，默认限速 2 秒/请求，仅用于课程作业。
"""

from __future__ import annotations

import argparse
import html
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

# 允许直接运行本脚本（py bbs/crawl_bbs.py）时找到上级目录的 common 包
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.storage import Database, print_db_stats
from common.winssl import trust_windows_ca

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

SITES = {
    "byr": {
        "name": "北邮人论坛",
        "base": "https://bbs.byr.cn",
        "feeds": {
            "topten": "/rss/topten",       # 十大热门话题
            "job": "/rss/job",             # 工作信息
            "recommend": "/rss/recommend", # 推荐文章
            "focus": "/rss/focus",         # 焦点
            "lost": "/rss/lost",           # 失物招领
            "bulletin": "/rss/bulletin",   # 公告
            "bless": "/rss/bless",         # 生日祝福
        },
        "default_feeds": "topten,job,recommend,focus,lost,bulletin,bless",
    },
    "newsmth": {
        "name": "水木社区",
        "base": "https://www.newsmth.net",
        "board_feed_tpl": "/nForum/rss/board-{board}",
        "default_boards": "CampusLife",
    },
}

HEADER_RE = re.compile(r"^发信人:.*?发信站:.*?站内\s*", re.S)


def build_session() -> requests.Session:
    session = requests.Session()
    trust_windows_ca(session)
    session.headers.update({
        "User-Agent": DEFAULT_UA,
        "Accept-Language": "zh-CN,zh;q=0.9",
    })
    return session


def fetch(session: requests.Session, url: str, retries: int = 3) -> str:
    for attempt in range(1, retries + 1):
        try:
            response = session.get(url, timeout=20)
        except requests.RequestException as exc:
            print(f"  网络错误，{2 ** attempt} 秒后重试：{exc}", file=sys.stderr)
            time.sleep(2 ** attempt)
            continue
        if response.status_code != 200:
            print(f"  HTTP {response.status_code}，{2 ** attempt} 秒后重试：{url}", file=sys.stderr)
            time.sleep(2 ** attempt)
            continue
        return response.text
    raise RuntimeError(f"多次请求失败：{url}")


def clean_body(description: str) -> str:
    """从 RSS description 里提取正文：去掉头部（发信人/信区/标题/发信站）、
    尾部签名（-- 之后、※ 来源/※ 修改），并处理 HTML 实体、标签和换行。"""
    text = html.unescape(description or "")
    text = re.sub(r"<br\s*/?>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = HEADER_RE.sub("", text, count=1)
    text = re.split(r"\n\s*--\s*\n|\n※ 来源|\n※ 修改", text)[0]
    return text.strip()


def parse_rss(text: str, source: str, board: str) -> list[dict]:
    """解析 nForum RSS，返回条目列表。"""
    root = ET.fromstring(text)
    items: list[dict] = []
    for item in root.iter("item"):
        def field(tag: str) -> str:
            node = item.find(tag)
            return (node.text or "").strip() if node is not None else ""

        link = field("link")
        match = re.search(r"/article/(?:[^/]+/)?(\d+)$", link)
        if not match:
            continue
        post_id = match.group(1)
        description = field("description")
        items.append({
            "id": post_id,
            "title": field("title"),
            "author": field("author"),
            "time": field("pubDate"),
            "link": link,
            "board": board,
            "source": source,
            "content": clean_body(description),
            "description": description,
        })
    return items


def crawl(args: argparse.Namespace) -> None:
    site = SITES[args.site]
    session = build_session()
    db_path = Path(args.db)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    feed_urls: list[tuple[str, str]] = []  # (来源名, URL)
    if args.site == "byr":
        for name in args.feeds.split(","):
            name = name.strip()
            if name not in site["feeds"]:
                raise ValueError(f"byr 没有名为 {name} 的 feed，可选：{','.join(site['feeds'])}")
            feed_urls.append((name, site["base"] + site["feeds"][name]))
    else:
        for board in args.boards.split(","):
            board = board.strip()
            if board:
                feed_urls.append((board, site["base"] + site["board_feed_tpl"].format(board=board)))

    post_fields = {"content": "content", "author": "author", "post_time": "time"}
    new_posts = 0
    known_posts = 0
    with Database(db_path, keep_sensitive=args.keep_sensitive) as db:
        for source, url in feed_urls:
            print(f"抓取 {site['name']} [{source}]：{url}", file=sys.stderr)
            try:
                text = fetch(session, url)
                items = parse_rss(text, source, source)
            except (requests.RequestException, RuntimeError, ET.ParseError) as exc:
                print(f"  [{source}] 抓取失败，跳过：{exc}", file=sys.stderr)
                continue
            if not items:
                print(f"  [{source}] 没有解析到条目（feed 可能为空或结构变化）", file=sys.stderr)
            for item in items:
                record = {
                    "id": item["id"],
                    "title": item["title"],
                    "content": item["content"],
                    "author": item["author"],
                    "time": item["time"],
                    "link": item["link"],
                    "board": item["board"],
                    "source": item["source"],
                    "description": item["description"],
                }
                if db.upsert_post(item["id"], record, post_fields, 0):
                    new_posts += 1
                else:
                    known_posts += 1
            db.commit()
            print(f"  [{source}] {len(items)} 条（新增 {new_posts}，累计已存在 {known_posts}）", file=sys.stderr)
            time.sleep(args.delay)

    print("=== 采集完成 ===")
    print(f"站点：{site['name']}（{args.site}）")
    print(f"帖子：新增 {new_posts}，已存在 {known_posts}")
    print(f"数据库：{db_path}")
    print("说明：RSS 只含主题帖（标题+作者+时间+正文），不含楼层回复。")
    print(f"查看概况：py crawl_bbs.py --site {args.site} --stats --db {db_path}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="采集高校 BBS 公开 RSS（北邮人论坛/水木社区）")
    parser.add_argument("--site", choices=sorted(SITES), default="byr", help="目标站点（默认 byr）")
    parser.add_argument("--feeds", default=None, help="byr：逗号分隔的 feed 名（默认全部 6 个）")
    parser.add_argument("--boards", default=None, help="newsmth：逗号分隔的版面名（默认 CampusLife）")
    parser.add_argument("--db", default=None, help="数据库路径（默认 data/bbs_<site>.db）")
    parser.add_argument("--delay", type=float, default=2.0, help="请求间隔秒数（默认 2）")
    parser.add_argument("--keep-sensitive", action="store_true", help="保留手机号等身份字段（默认删除）")
    parser.add_argument("--stats", action="store_true", help="只查看数据库概况，不采集")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.site == "byr" and args.feeds is None:
        args.feeds = SITES["byr"]["default_feeds"]
    if args.site == "newsmth" and args.boards is None:
        args.boards = SITES["newsmth"]["default_boards"]
    if args.db is None:
        args.db = f"data/bbs_{args.site}.db"
    if args.stats:
        print_db_stats(args.db)
        return 0
    try:
        crawl(args)
    except KeyboardInterrupt:
        print("\n已中断。已入库数据不受影响，重跑会跳过已存在的条目。", file=sys.stderr)
        return 130
    except (requests.RequestException, RuntimeError, ValueError, ET.ParseError) as exc:
        print(f"采集失败：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
