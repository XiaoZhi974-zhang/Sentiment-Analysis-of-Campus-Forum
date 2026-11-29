# -*- coding: utf-8 -*-
"""深度分析的数据快照与统计聚合。

只依赖标准库与现有 db / sentiment 模块，不引入分词库：
- 关键词优先复用 posts.keywords（情感分析已产出），再用中文 2-3 字滑窗补足；
- 热度 = 风险/情绪加权 * 时间衰减 * IDF；
- 趋势用窗口前后半段词频对比判断上升/下降。
"""

from __future__ import annotations

import math
import re
from collections import Counter
from datetime import datetime, timedelta

import db
from services.sentiment import crisis_check

_CJK_RUN = re.compile(r"[一-鿿]{2,}")
_EN_WORD = re.compile(r"[A-Za-z]{2,}")

STOPWORDS = {
    "我们", "你们", "他们", "她们", "它们", "自己", "大家", "这个", "那个",
    "这些", "那些", "这样", "那样", "什么", "怎么", "为什么", "因为", "所以",
    "但是", "可是", "不过", "只是", "还有", "而且", "或者", "以及", "如果",
    "虽然", "然后", "现在", "已经", "可能", "觉得", "感觉", "真的", "非常",
    "特别", "一个", "一种", "一些", "一直", "一样", "不是", "就是", "没有",
    "可以", "知道", "时候", "东西", "事情", "问题", "今天", "昨天", "明天",
    "有点", "一点", "还是", "这里", "那里", "这种", "那种", "的话", "之类",
}


def _now() -> datetime:
    return datetime.now().astimezone()


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=_now().tzinfo)
    return parsed


def _reset_bucket_start(now: datetime, hours: int) -> datetime:
    return (now - timedelta(hours=hours - 1)).replace(minute=0, second=0, microsecond=0)


def _ngram_words(text: str) -> set[str]:
    """中文 2/3 字滑窗 + 英文单词，过滤停用词。"""
    words: set[str] = set()
    for run in _CJK_RUN.findall(text or ""):
        if len(run) > 80:
            run = run[:80]
        for size in (2, 3):
            for start in range(0, len(run) - size + 1):
                word = run[start : start + size]
                if word not in STOPWORDS:
                    words.add(word)
    for word in _EN_WORD.findall(text or ""):
        if word.lower() not in STOPWORDS:
            words.add(word.lower())
    return words


def _extract_keywords(
    posts: list[dict], hours: int, now: datetime, top_k: int = 12
) -> list[dict]:
    if not posts:
        return []

    total_posts = len(posts)
    tau = max(hours / 3.0, 1.0)
    stats: dict[str, dict] = {}
    lexicon_words: set[str] = set()
    ngram_df: Counter[str] = Counter()

    for post in posts:
        created = _parse_dt(post.get("created_at")) or now
        age_hours = max(0.0, (now - created).total_seconds() / 3600.0)
        decay = math.exp(-age_hours / tau)
        weight = 1.0
        if post.get("risk_level") == "high":
            weight += 1.5
        elif post.get("risk_level") == "medium":
            weight += 0.8
        weight += 0.3 * abs(float(post.get("score") or 0))
        in_first_half = age_hours >= hours / 2.0

        title = post.get("title") or ""
        content = post.get("content") or ""
        lexicon = [str(word) for word in (post.get("keywords") or []) if str(word).strip()]
        lexicon_words.update(lexicon)
        candidates = set(lexicon) | _ngram_words(f"{title} {content}")
        ngram_df.update(_ngram_words(f"{title} {content}"))

        for word in candidates:
            if len(word) < 2 or word in STOPWORDS or word.isdigit():
                continue
            item = stats.setdefault(
                word, {"count": 0, "df": 0, "hot": 0.0, "first": 0, "second": 0}
            )
            item["count"] += 1
            item["df"] += 1
            item["hot"] += weight * decay
            if in_first_half:
                item["first"] += 1
            else:
                item["second"] += 1

    candidates: list[dict] = []
    for word, item in stats.items():
        # 纯 n-gram 要求至少出现在 2 条帖子中，词表词放宽
        if word not in lexicon_words and item["df"] < 2:
            continue
        first, second = item["first"], item["second"]
        if second >= max(2, int(first * 1.3)) and second > first:
            trend = "rising"
        elif first >= max(2, int(second * 1.3)) and first > second:
            trend = "falling"
        else:
            trend = "stable"
        idf = math.log((total_posts + 1) / (item["df"] + 1)) + 1.0
        candidates.append(
            {
                "word": word,
                "count": item["count"],
                "df": item["df"],
                "hot": round(item["hot"] * idf, 2),
                "trend": trend,
            }
        )

    candidates.sort(key=lambda item: (item["hot"], item["count"]), reverse=True)

    # 去掉被更高热度的更长词包含的子串，减少“焦虑/焦”类噪声
    selected: list[dict] = []
    for item in candidates:
        word = item["word"]
        if any(word in kept["word"] and kept["word"] != word for kept in selected[:top_k]):
            continue
        selected.append(item)
        if len(selected) >= top_k:
            break
    return selected


def _topic_pairs(posts: list[dict], top_k: int = 5) -> list[dict]:
    counter: Counter[tuple[str, str]] = Counter()
    for post in posts:
        words = sorted({str(word) for word in (post.get("keywords") or []) if str(word).strip()})
        for left in range(len(words)):
            for right in range(left + 1, len(words)):
                counter[(words[left], words[right])] += 1
    if not counter:
        return []
    return [
        {"a": pair[0], "b": pair[1], "count": count}
        for pair, count in counter.most_common(top_k)
    ]


def _build_trend(posts: list[dict], hours: int, now: datetime) -> dict:
    start = _reset_bucket_start(now, hours)
    labels = [(start + timedelta(hours=offset)).strftime("%H:00") for offset in range(hours)]
    series = {
        "positive": [0] * hours,
        "neutral": [0] * hours,
        "negative": [0] * hours,
        "total": [0] * hours,
    }
    for post in posts:
        created = _parse_dt(post.get("created_at"))
        if not created:
            continue
        index = int((created - start).total_seconds() // 3600)
        if 0 <= index < hours:
            sentiment = post.get("sentiment")
            if sentiment in series:
                series[sentiment][index] += 1
            series["total"][index] += 1
    return {"labels": labels, "series": series}


def _slim_post(post: dict) -> dict:
    """送给模型/报告时去掉作者与链接，正文截断。"""
    content = (post.get("content") or "").strip()
    return {
        "id": post.get("id"),
        "title": post.get("title") or "",
        "content": content[:280],
        "sentiment": post.get("sentiment"),
        "score": post.get("score"),
        "risk_level": post.get("risk_level"),
        "keywords": post.get("keywords") or [],
        "source": post.get("source"),
        "created_at": post.get("created_at"),
    }


def collect_snapshot(hours: int = 24, limit: int = 200) -> dict:
    hours = max(1, min(hours, 72))
    posts = db.list_posts_since(hours=hours, limit=limit)
    now = _now()

    sentiment_counts = Counter(post.get("sentiment") for post in posts)
    risk_counts = Counter(post.get("risk_level") for post in posts)
    source_counts = Counter(post.get("source") for post in posts)
    scores = [float(post.get("score") or 0) for post in posts]
    total = len(posts)
    negative = sentiment_counts.get("negative", 0)
    positive = sentiment_counts.get("positive", 0)

    high_risk = sorted(
        (post for post in posts if post.get("risk_level") == "high"),
        key=lambda post: post.get("created_at") or "",
        reverse=True,
    )
    risk_items = []
    for post in high_risk[:8]:
        check = crisis_check(f"{post.get('title') or ''} {post.get('content') or ''}")
        risk_items.append(
            {
                "id": post.get("id"),
                "title": post.get("title") or "",
                "risk_level": post.get("risk_level"),
                "sentiment": post.get("sentiment"),
                "score": post.get("score"),
                "created_at": post.get("created_at"),
                "crisis": bool(check.get("crisis")),
                "matches": check.get("matches") or [],
            }
        )

    overview = {
        "total": total,
        "positive": positive,
        "neutral": sentiment_counts.get("neutral", 0),
        "negative": negative,
        "positive_rate": round(positive / total * 100, 1) if total else 0.0,
        "negative_rate": round(negative / total * 100, 1) if total else 0.0,
        "risk_high": risk_counts.get("high", 0),
        "risk_medium": risk_counts.get("medium", 0),
        "risk_low": risk_counts.get("low", 0),
        "avg_score": round(sum(scores) / total, 3) if total else 0.0,
        "sources": dict(source_counts),
    }

    return {
        "hours": hours,
        "generated_at": now.isoformat(timespec="seconds"),
        "total": total,
        "overview": overview,
        "trend": _build_trend(posts, hours, now),
        "keywords": _extract_keywords(posts, hours, now),
        "topic_pairs": _topic_pairs(posts),
        "risk_posts": risk_items,
        "posts": [_slim_post(post) for post in posts],
    }


def snapshot_digest(snapshot: dict, max_posts: int = 20) -> str:
    """把快照压缩成提示词可用的纯文本摘要。"""
    overview = snapshot.get("overview") or {}
    lines = [
        f"窗口：近 {snapshot.get('hours')} 小时；样本 {overview.get('total', 0)} 条",
        (
            f"情绪：正向 {overview.get('positive', 0)} 条（{overview.get('positive_rate', 0)}%），"
            f"中性 {overview.get('neutral', 0)} 条，负向 {overview.get('negative', 0)} 条"
            f"（{overview.get('negative_rate', 0)}%）；平均分 {overview.get('avg_score', 0)}"
        ),
        (
            f"风险：高 {overview.get('risk_high', 0)} 条，中 {overview.get('risk_medium', 0)} 条，"
            f"低 {overview.get('risk_low', 0)} 条"
        ),
        "来源：" + "、".join(
            f"{source} {count}" for source, count in (overview.get("sources") or {}).items()
        ),
        "高频词："
        + "、".join(
            f"{item['word']}({item['trend']})" for item in (snapshot.get("keywords") or [])[:10]
        ),
    ]
    trend = snapshot.get("trend") or {}
    series = trend.get("series") or {}
    if trend.get("labels"):
        negative = series.get("negative") or []
        if negative:
            peak = max(range(len(negative)), key=lambda index: negative[index])
            lines.append(
                f"负向峰值时段：{trend['labels'][peak]}，{negative[peak]} 条"
            )
    for post in (snapshot.get("posts") or [])[:max_posts]:
        content = (post.get("content") or "").replace("\n", " ")[:160]
        lines.append(
            f"[{post.get('id')}][{post.get('sentiment')}/{post.get('risk_level')}] "
            f"{post.get('title')}：{content}"
        )
    return "\n".join(lines)
