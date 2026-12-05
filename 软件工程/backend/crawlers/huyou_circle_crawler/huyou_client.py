# -*- coding: utf-8 -*-
"""狐友·中财圈子爬虫 —— 签名 API 客户端（无账号、纯公开接口）。

签名算法逆自狐友前端 JS（MD5）：
    sig = MD5( sort(["k=v" 参数对..., "s-nonce=..", "S-VS=.."]).join("") + app_key )
即参数对拼 "k=v" 串 → 加 s-nonce/S-VS → 字典序排序 → 追加 app_key → MD5。
（前端混淆码 cB(u).call(u).push(i) 实为 Array.prototype.sort 后追加密钥，漏排序会 sig check fail。）

接口均无需登录态：
    GET /circle/search/v20?query=中财          搜圈子
    GET /v8/circle/feed/list?circle_id=...     帖子流（分页游标 = data.pageInfo.score）
    GET /v8/comment/list?feed_id=...           帖子评论（data.list）
"""

from __future__ import annotations

import hashlib
import random
import time
from typing import Optional

import requests

APPID = 330012
APP_KEY = "1U32034rUs20A064"
APP_KEY_VS = "6.24.0"
P_APPID = "110503"

BASE = "https://cs-ol.sns.sohu.com"
CIRCLE_ZHONGCAI_LUNTAN = "1144391077613218304"   # 中财论坛（含树洞分区，约 3.2 万帖）
CIRCLE_ZHONGCAI_DAQUAN = "1070750101972136960"   # 中财大圈圈

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")


def sign_params(params: dict) -> tuple[dict, str]:
    """生成带 sig 的查询参数与本次请求的 nonce。"""
    l = {k: v for k, v in params.items() if v is not None}
    nonce = "".join(random.choices("0123456789abcdef", k=32))
    l["flyer"] = int(time.time() * 1000)
    l["appid"] = APPID
    l["app_key_vs"] = APP_KEY_VS
    parts = [f"{k}={v}" for k, v in l.items()]
    parts.append(f"s-nonce={nonce}")
    parts.append(f"S-VS={APP_KEY_VS}")
    parts.sort()                       # 字典序排序（关键，不能漏）
    parts.append(APP_KEY)
    l["sig"] = hashlib.md5("".join(parts).encode("utf-8")).hexdigest()
    return l, nonce


class HuyouClient:
    """带签名的狐友公开 API 客户端（无登录态）。"""

    def __init__(self, timeout: int = 20):
        self.sess = requests.Session()
        self.timeout = timeout

    def get(self, path: str, params: dict) -> dict:
        q, nonce = sign_params(params)
        headers = {
            "User-Agent": UA,
            "Content-Type": "application/x-www-form-urlencoded",
            "S-VS": APP_KEY_VS,
            "S-PID": "", "S-PPID": "", "S-CID": "",
            "gid": "", "token": "",
            "P-APPID": P_APPID,
            "appid": str(APPID),
            "s-nonce": nonce,
            "flyer": str(q["flyer"]),
            "Referer": "https://w.sohu.com/",
            "Origin": "https://w.sohu.com",
        }
        resp = self.sess.get(BASE + path, params=q, headers=headers, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        if data.get("status") not in (100000, 0, None):
            raise RuntimeError(f"狐友 API 错误 {data.get('status')}: {data.get('desc')}")
        return data


def normalize_feed_item(raw: dict, circle_id: str) -> Optional[dict]:
    """把狐友 feed 原始 JSON 归一成通用帖子字典。"""
    f = raw.get("sourceFeed") or raw
    fid = f.get("feedId")
    if not fid:
        return None
    score = f.get("score")  # 排序游标，兼发布时间(ms)
    created = ""
    if isinstance(score, (int, float)) and score > 1e12:
        created = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(score / 1000))
    content = (f.get("content") or "").strip()
    # 帖子详情页 URL：狐友 Web 端在圈子页用 ?feedId= 打开帖子详情（分享链接同此格式）
    url = f"https://w.sohu.com/circle/{circle_id}?feedId={fid}"
    return {
        "external_id": f"huyou:{fid}",
        "author": f.get("userName") or "狐友用户",
        "title": content[:32] + ("…" if len(content) > 32 else ""),
        "content": content,
        "url": url,
        "published_at": created,
        # 以下为扩展字段（库表没有对应列，供日志/调试参考）
        "views": f.get("exposureCount"),
        "comment_count": f.get("commentCount", 0) or 0,
        "tag": f.get("tagDesc") or f.get("tag") or "",
        "feed_id": fid,
        "circle_id": circle_id,
        "score": score,
    }


def fetch_feed_page(client: HuyouClient, circle_id: str, score: float = 0,
                    count: int = 20, with_top: bool = True, list_type: int = 2) -> dict:
    """抓一页帖子流，返回 {items: [...], score: 下一页游标, has_more: bool}。

    list_type: 1=热门排序（最新帖会被压到很后面）2=最新排序（增量抓取必须用这个）。
    """
    data = client.get("/v8/circle/feed/list", {
        "circle_id": circle_id,
        "tpl": "1,2,3,4,26",
        "stpl": "1,2,3,4,7,9,11,12,13,16",
        "count": count,
        "withTop": 1 if with_top else 0,
        "score": score,
        "list_type": list_type,
        "extras": "1",
    })
    inner = data.get("data") or {}
    feed_list = inner.get("feedList") or []
    items = [n for n in (normalize_feed_item(r, circle_id) for r in feed_list) if n]
    page_info = inner.get("pageInfo") or {}
    return {
        "items": items,
        "score": page_info.get("score", score),
        "has_more": bool(page_info.get("hasMore", True)),
    }


def fetch_comments(client: HuyouClient, feed_id: str, limit: int = 20) -> list:
    """抓帖子评论列表。"""
    data = client.get("/v8/comment/list", {
        "feed_id": feed_id, "score": 0, "count": limit,
        "extras": "4", "stpl": "1,2,4,7,8,9,16",
    })
    inner = data.get("data") or {}
    lst = inner.get("list") or inner.get("commentList") or []
    return [{"author": c.get("userName"),
             "content": (c.get("content") or "").strip(),
             "score": c.get("score")} for c in lst]
