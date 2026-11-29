# -*- coding: utf-8 -*-
"""中文情感与风险识别：关键词词典 + 加权打分。

对外接口：
  analyze(text) -> {sentiment, score, keywords, risk_level, reason}
  crisis_check(text) -> {crisis, matches, advice}
"""

from __future__ import annotations

import re

POSITIVE: dict[str, float] = {
    "开心": 1.2, "高兴": 1.2, "幸福": 1.5, "感谢": 1.2, "谢谢": 1.0, "温暖": 1.2,
    "喜欢": 1.0, "希望": 1.0, "加油": 1.2, "期待": 1.0, "轻松": 1.0, "治愈": 1.3,
    "顺利": 1.2, "通过": 1.0, "及格": 1.2, "拿到": 1.0, "offer": 1.5, "满足": 1.0,
    "推荐": 0.8, "温柔": 1.0, "鼓励": 1.0, "阳光": 0.8, "不错": 0.8, "表扬": 1.2,
    "努力": 0.8, "坚持": 0.8, "陪伴": 1.0, "好转": 1.2, "放心": 1.0, "安心": 1.0,
    "幸运": 1.0, "感动": 1.2, "有趣": 0.8, "可爱": 0.8, "成功": 1.2, "进步": 1.0,
}

NEGATIVE: dict[str, float] = {
    "焦虑": 1.4, "失眠": 1.4, "压力": 1.2, "崩溃": 2.0, "孤独": 1.4, "难过": 1.2,
    "失望": 1.2, "害怕": 1.2, "担心": 1.0, "迷茫": 1.2, "痛苦": 1.8, "委屈": 1.2,
    "累": 0.8, "烦": 0.8, "讨厌": 1.0, "吵架": 1.2, "失恋": 1.6, "怀疑": 0.8,
    "没意思": 1.8, "提不起劲": 1.8, "撑不住": 2.2, "撑不下去": 2.2, "扛不住": 2.0,
    "绝望": 2.2, "抑郁": 1.8, "哭": 1.2, "内耗": 1.4, "煎熬": 1.6, "烦躁": 1.2,
    "心累": 1.6, "自卑": 1.4, "emo": 1.2, "想哭": 1.8, "压抑": 1.6, "无助": 1.8,
    "空虚": 1.4, "没意义": 1.8, "失败": 1.2, "挂科": 1.4, "熬夜": 0.8, "排队": 0.4,
}

CRISIS: dict[str, float] = {
    "自杀": 3.0, "自残": 3.0, "轻生": 3.0, "想死": 3.0, "不想活": 3.2,
    "结束生命": 3.2, "跳楼": 3.2, "割腕": 3.2, "死了算了": 3.0,
    "活着没意思": 2.8, "世界没有我会更好": 3.0, "撑不下去": 2.4,
}

_PUNCT = re.compile(r"\s+")


def _hits(text: str, lexicon: dict[str, float]) -> list[tuple[str, float, int]]:
    return [(word, weight, text.count(word)) for word, weight in lexicon.items() if word in text]


def analyze(text: str) -> dict:
    text = _PUNCT.sub("", (text or "").lower())
    if not text:
        return {
            "sentiment": "neutral",
            "score": 0.0,
            "keywords": [],
            "risk_level": "low",
            "reason": "内容为空，按中性处理。",
        }

    pos_hits = _hits(text, POSITIVE)
    neg_hits = _hits(text, NEGATIVE)
    crisis_hits = _hits(text, CRISIS)

    pos_score = sum(weight * min(count, 3) for _, weight, count in pos_hits)
    neg_score = sum(weight * min(count, 3) for _, weight, count in neg_hits)
    crisis_score = sum(weight * min(count, 3) for _, weight, count in crisis_hits)
    neg_total = neg_score + crisis_score

    raw = (pos_score - neg_total) / (pos_score + neg_total + 1.0)
    score = round(max(-1.0, min(1.0, raw)), 3)

    if score >= 0.15:
        sentiment = "positive"
    elif score <= -0.15:
        sentiment = "negative"
    else:
        sentiment = "neutral"

    if crisis_hits:
        risk_level = "high"
    elif score <= -0.5 or neg_total >= 3.0:
        risk_level = "medium"
    else:
        risk_level = "low"

    weighted = [(word, weight * min(count, 3)) for word, weight, count in pos_hits + neg_hits + crisis_hits]
    weighted.sort(key=lambda item: item[1], reverse=True)
    keywords: list[str] = []
    for word, _ in weighted:
        if word not in keywords:
            keywords.append(word)
        if len(keywords) >= 5:
            break

    parts = []
    if pos_hits:
        parts.append("正向词：" + "、".join(word for word, _, _ in pos_hits[:4]))
    if neg_hits:
        parts.append("负向词：" + "、".join(word for word, _, _ in neg_hits[:4]))
    if crisis_hits:
        parts.append("风险词：" + "、".join(word for word, _, _ in crisis_hits[:4]))
    reason = "；".join(parts) or "未命中情感词典，按中性处理。"

    return {
        "sentiment": sentiment,
        "score": score,
        "keywords": keywords,
        "risk_level": risk_level,
        "reason": reason,
    }


def crisis_check(text: str) -> dict:
    text = _PUNCT.sub("", (text or "").lower())
    matches = [word for word in CRISIS if word in text]
    return {
        "crisis": bool(matches),
        "matches": matches,
        "advice": (
            "检测到明显的高风险表达，请优先联系学校心理健康教育中心或拨打心理援助热线 "
            "（全国：12356，北京：010-82951332），也可继续在本站预约心理老师。"
            if matches
            else "暂未检测到明显的高风险表达，如有需要仍可预约心理老师或联系辅导员。"
        ),
    }
