#!/usr/bin/env python3
"""探针：下载一个页面的原始 HTML 存盘，用来分析页面结构（配合助手调试解析规则）。

用法：
  py probe.py "https://tieba.baidu.com/f?kw=中央财经大学&ie=utf-8" list
  py probe.py "https://tieba.baidu.com/p/1234567890" thread
  （标签名可选，默认用 URL 里的关键词自动起名）

可选环境变量：TIEBA_COOKIE / TIEBA_UA（同 crawl_tieba.py）

输出：probe/<标签>_<序号>.html 和同名的 .meta.txt（状态码/编码/标题/长度/前 300 字摘要）
"""

from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests
from bs4 import BeautifulSoup

# 允许直接运行本脚本（py tools/probe.py）时找到上级目录的 common 包
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.winssl import trust_windows_ca

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    url = sys.argv[1]
    tag = sys.argv[2] if len(sys.argv) > 2 else re.sub(r"[^0-9A-Za-z一-鿿]+", "_", urlsplit(url).path).strip("_") or "page"

    session = requests.Session()
    trust_windows_ca(session)
    session.headers.update({
        "User-Agent": os.environ.get("TIEBA_UA") or DEFAULT_UA,
        "Accept-Language": "zh-CN,zh;q=0.9",
    })
    cookie = os.environ.get("TIEBA_COOKIE")
    if cookie:
        for part in cookie.split(";"):
            if "=" in part:
                key, value = part.strip().split("=", 1)
                session.cookies.set(key, value)

    print(f"正在抓取：{url}")
    response = session.get(url, timeout=15)
    print(f"状态码：{response.status_code}")
    print(f"最终地址：{response.url}")
    print(f"编码：{response.encoding}")
    text = response.text

    probe_dir = Path("probe")
    probe_dir.mkdir(exist_ok=True)
    stamp = time.strftime("%H%M%S")
    html_path = probe_dir / f"{tag}_{stamp}.html"
    html_path.write_text(text, encoding="utf-8")

    soup = BeautifulSoup(text, "lxml")
    title = soup.title.get_text(strip=True) if soup.title else ""
    body_text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))[:300]
    meta_path = probe_dir / f"{tag}_{stamp}.meta.txt"
    meta_path.write_text(
        f"URL: {url}\n最终地址: {response.url}\n状态码: {response.status_code}\n"
        f"编码: {response.encoding}\n标题: {title}\n长度: {len(text)}\n\n正文摘要:\n{body_text}\n",
        encoding="utf-8",
    )
    print(f"\n已保存：\n  {html_path}\n  {meta_path}")
    print("把这两个文件发给我（或告诉我文件名），我来分析页面结构。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
