# -*- coding: utf-8 -*-
"""多角色分析 Agent：情绪/话题/行动 + 报告主持人。

有 AI Key 时调用大模型，任何失败都回退到确定性规则文本，保证报告始终完整。
"""

from __future__ import annotations

import asyncio
from collections import Counter
from datetime import datetime

from services import ai_proxy
from services.analysis_data import snapshot_digest
from services.analysis_prompts import reflect_messages, role_messages, section_messages
from services.llm_json import extract_json

ROLES = ("emotion", "topic", "action")

SECTION_PLAN = [
    {"id": "s1", "title": "样本概览", "roles": ["emotion"], "charts": ["c2"]},
    {"id": "s2", "title": "情绪结构与时间趋势", "roles": ["emotion", "topic"], "charts": ["c1", "c2"]},
    {"id": "s3", "title": "高风险信号", "roles": ["emotion", "action"], "charts": ["c3"]},
    {"id": "s4", "title": "高频话题与热度", "roles": ["topic"], "charts": ["c4"]},
    {"id": "s5", "title": "群体与时段画像", "roles": ["topic", "action"], "charts": ["c5"]},
    {"id": "s6", "title": "风险研判与行动建议", "roles": ["action"], "charts": []},
]

HOTLINE = "学校心理健康教育中心或心理援助热线 12356（北京 010-82951332）"


def _overview(snapshot: dict) -> dict:
    return snapshot.get("overview") or {}


def _peak_negative(snapshot: dict) -> tuple[str, int]:
    trend = snapshot.get("trend") or {}
    labels = trend.get("labels") or []
    series = (trend.get("series") or {}).get("negative") or []
    if not labels or not series:
        return ("无数据", 0)
    index = max(range(len(series)), key=lambda pos: series[pos])
    return (labels[index], series[index])


def _top_keywords(snapshot: dict, count: int = 5) -> list[str]:
    return [item["word"] for item in (snapshot.get("keywords") or [])[:count]]


def _trend_words(snapshot: dict, trend: str, count: int = 3) -> list[str]:
    words = [
        item["word"]
        for item in (snapshot.get("keywords") or [])
        if item.get("trend") == trend
    ]
    return words[:count]


def build_charts(snapshot: dict) -> dict:
    overview = _overview(snapshot)
    trend = snapshot.get("trend") or {}
    labels = trend.get("labels") or []
    series = trend.get("series") or {}
    keywords = snapshot.get("keywords") or []

    charts = {
        "c1": {
            "id": "c1",
            "type": "line",
            "title": "逐小时情绪趋势",
            "x": labels,
            "series": [
                {"name": "正向", "data": series.get("positive") or []},
                {"name": "中性", "data": series.get("neutral") or []},
                {"name": "负向", "data": series.get("negative") or []},
            ],
            "unit": "条",
        },
        "c2": {
            "id": "c2",
            "type": "doughnut",
            "title": "情绪分布",
            "x": ["正向", "中性", "负向"],
            "series": [
                {
                    "name": "情绪分布",
                    "data": [
                        overview.get("positive", 0),
                        overview.get("neutral", 0),
                        overview.get("negative", 0),
                    ],
                }
            ],
            "unit": "条",
        },
        "c3": {
            "id": "c3",
            "type": "bar",
            "title": "风险等级分布",
            "x": ["高风险", "中风险", "低风险"],
            "series": [
                {
                    "name": "帖子数",
                    "data": [
                        overview.get("risk_high", 0),
                        overview.get("risk_medium", 0),
                        overview.get("risk_low", 0),
                    ],
                }
            ],
            "unit": "条",
        },
        "c4": {
            "id": "c4",
            "type": "bar",
            "title": "高频词热度",
            "x": [item["word"] for item in keywords[:10]],
            "series": [
                {"name": "热度", "data": [item["hot"] for item in keywords[:10]]}
            ],
            "unit": "热度",
        },
        "c5": {
            "id": "c5",
            "type": "bar",
            "title": "逐小时发帖量",
            "x": labels,
            "series": [{"name": "帖子数", "data": series.get("total") or []}],
            "unit": "条",
        },
    }
    return charts


def _time_buckets(snapshot: dict) -> Counter:
    buckets: Counter = Counter()
    for post in snapshot.get("posts") or []:
        try:
            hour = datetime.fromisoformat(post.get("created_at") or "").hour
        except (TypeError, ValueError):
            continue
        if hour < 6:
            buckets["凌晨（0-6 点）"] += 1
        elif hour < 12:
            buckets["上午（6-12 点）"] += 1
        elif hour < 18:
            buckets["下午（12-18 点）"] += 1
        else:
            buckets["晚间（18-24 点）"] += 1
    return buckets


def _risk_evidence(snapshot: dict) -> list[dict]:
    return [
        {
            "post_id": item.get("id"),
            "title": item.get("title") or "",
            "risk_level": item.get("risk_level") or "high",
        }
        for item in (snapshot.get("risk_posts") or [])[:4]
    ]


def _post_evidence(snapshot: dict, count: int = 3) -> list[dict]:
    return [
        {
            "post_id": post.get("id"),
            "title": post.get("title") or "",
            "risk_level": post.get("risk_level") or "low",
        }
        for post in (snapshot.get("posts") or [])[:count]
    ]


def rule_memo(role: str, snapshot: dict) -> dict:
    overview = _overview(snapshot)
    total = overview.get("total", 0)
    negative = overview.get("negative", 0)
    rate = overview.get("negative_rate", 0)
    high = overview.get("risk_high", 0)
    medium = overview.get("risk_medium", 0)
    peak_label, peak_value = _peak_negative(snapshot)
    keywords = _top_keywords(snapshot)
    rising = _trend_words(snapshot, "rising")
    gaps: list[str] = []
    if total < 8:
        gaps.append("样本量偏小，趋势判断仅供参考")

    if role == "emotion":
        summary = (
            f"近 {snapshot.get('hours')} 小时共 {total} 条帖子，负向 {negative} 条"
            f"（{rate}%），高风险 {high} 条、中风险 {medium} 条。"
            f"负向峰值出现在 {peak_label}（{peak_value} 条）。"
        )
        key_points = [
            f"负向占比 {rate}%",
            f"高风险帖子 {high} 条",
            f"负向峰值时段 {peak_label}",
        ]
        evidence_ids = [item.get("id") for item in (snapshot.get("risk_posts") or [])[:3]]
    elif role == "topic":
        summary = (
            "窗口内高频词为 " + "、".join(keywords or ["无"])
            + ("；上升话题：" + "、".join(rising) if rising else "")
            + "。"
        )
        key_points = [
            "高频词：" + "、".join(keywords[:5]),
            "上升话题：" + ("、".join(rising) or "暂不明显"),
        ]
        pairs = snapshot.get("topic_pairs") or []
        if pairs:
            key_points.append(
                "共现话题：" + "、".join(f"{item['a']}+{item['b']}" for item in pairs[:3])
            )
        evidence_ids = [post.get("id") for post in (snapshot.get("posts") or [])[:3]]
    else:
        actions = []
        if high:
            actions.append("优先跟进高风险帖子，必要时由辅导员或心理中心介入")
        if rate and rate > 40:
            actions.append("负向情绪集中，建议开展小范围支持活动或主题班会")
        actions.append(f"在页面与报告显著位置保留求助入口：{HOTLINE}")
        summary = "根据本期数据，建议把资源集中在高风险跟进、负向情绪疏导和求助入口曝光上。"
        key_points = actions
        evidence_ids = [item.get("id") for item in (snapshot.get("risk_posts") or [])[:3]]

    return {
        "role": role,
        "summary": summary,
        "key_points": key_points,
        "evidence_ids": [item for item in evidence_ids if item is not None],
        "gaps": gaps,
        "confidence": 0.85 if total >= 8 else 0.55,
        "source": "rule",
    }


def _normalize_memo(role: str, data: dict) -> dict | None:
    if not isinstance(data, dict):
        return None
    summary = str(data.get("summary") or "").strip()
    if not summary:
        return None
    evidence_ids = []
    for item in (data.get("evidence_ids") or [])[:5]:
        try:
            evidence_ids.append(int(item))
        except (TypeError, ValueError):
            continue
    try:
        confidence = float(data.get("confidence"))
    except (TypeError, ValueError):
        confidence = 0.6
    return {
        "role": role,
        "summary": summary[:500],
        "key_points": [str(item)[:160] for item in (data.get("key_points") or [])[:4]],
        "evidence_ids": evidence_ids,
        "gaps": [str(item)[:160] for item in (data.get("gaps") or [])[:3]],
        "confidence": max(0.0, min(1.0, confidence)),
        "source": "llm",
    }


async def run_role(role: str, snapshot: dict, use_llm: bool) -> dict:
    if use_llm:
        digest = snapshot_digest(snapshot)
        try:
            text = await ai_proxy.complete(
                role_messages(role, digest, snapshot.get("hours", 24)),
                temperature=0.4,
                timeout=45,
                max_tokens=700,
            )
            memo = _normalize_memo(role, extract_json(text) or {})
            if memo:
                return memo
        except Exception:  # noqa: BLE001 - 任意失败回退规则
            pass
    return rule_memo(role, snapshot)


def _section_evidence(section_id: str, snapshot: dict) -> list[dict]:
    if section_id in {"s3", "s6"}:
        return _risk_evidence(snapshot)
    return _post_evidence(snapshot)


def rule_section(section: dict, snapshot: dict, memos: list[dict]) -> dict:
    overview = _overview(snapshot)
    total = overview.get("total", 0)
    high = overview.get("risk_high", 0)
    rate = overview.get("negative_rate", 0)
    section_id = section["id"]
    paragraphs: list[str] = []
    bullets: list[str] = []

    if section_id == "s1":
        paragraphs.append(
            f"本期窗口共采集站内帖子 {total} 条，平均情绪分 {overview.get('avg_score', 0)}，"
            f"覆盖 {len(overview.get('sources') or {})} 个数据源。"
        )
        bullets = [
            f"正向 {overview.get('positive', 0)} 条，中性 {overview.get('neutral', 0)} 条，负向 {overview.get('negative', 0)} 条",
            f"风险分布：高 {high}、中 {overview.get('risk_medium', 0)}、低 {overview.get('risk_low', 0)}",
        ]
    elif section_id == "s2":
        peak_label, peak_value = _peak_negative(snapshot)
        trend = snapshot.get("trend") or {}
        labels = trend.get("labels") or []
        negative_series = (trend.get("series") or {}).get("negative") or []
        direction = "平稳"
        if len(negative_series) >= 4:
            half = len(negative_series) // 2
            first = sum(negative_series[:half])
            second = sum(negative_series[half:])
            if second > first * 1.3:
                direction = "走高"
            elif first > second * 1.3:
                direction = "回落"
        paragraphs.append(
            f"负向占比 {rate}%，负向峰值出现在 {peak_label}（{peak_value} 条）；"
            f"窗口后半段整体{direction}。"
        )
        bullets = [
            "负向曲线与发帖量可用于判断夜间与考试周的压力聚集",
            f"正向占比 {overview.get('positive_rate', 0)}%",
        ]
    elif section_id == "s3":
        risk_posts = snapshot.get("risk_posts") or []
        paragraphs.append(
            f"本期识别高风险帖子 {high} 条，其中 {sum(1 for item in risk_posts if item.get('crisis'))} 条命中危机词。"
            if risk_posts
            else "本期未识别到命中危机词的高风险帖子，但仍需关注持续性负向表达。"
        )
        bullets = [
            f"#{item.get('id')} {item.get('title')}" for item in risk_posts[:4]
        ] or ["暂无高风险帖子"]
        paragraphs.append(f"如发现自伤或自杀风险表达，请尽快联系{HOTLINE}。")
    elif section_id == "s4":
        keywords = snapshot.get("keywords") or []
        paragraphs.append(
            "窗口内热度最高的词为 " + "、".join(item["word"] for item in keywords[:5])
            + "。" if keywords else "窗口内尚未形成稳定的高频词。"
        )
        rising = _trend_words(snapshot, "rising")
        bullets = [f"{item['word']}：热度 {item['hot']}，趋势 {item['trend']}" for item in keywords[:6]]
        if rising:
            bullets.append("上升话题：" + "、".join(rising))
        pairs = snapshot.get("topic_pairs") or []
        if pairs:
            bullets.append(
                "共现话题：" + "、".join(f"{item['a']}+{item['b']}" for item in pairs[:3])
            )
    elif section_id == "s5":
        sources = overview.get("sources") or {}
        buckets = _time_buckets(snapshot)
        paragraphs.append(
            "来源分布：" + "、".join(f"{key} {value} 条" for key, value in sources.items())
            if sources
            else "暂无来源数据。"
        )
        if buckets:
            top_bucket, top_count = buckets.most_common(1)[0]
            paragraphs.append(f"发帖最集中的时段是{top_bucket}，共 {top_count} 条。")
        bullets = [f"{name}：{count} 条" for name, count in buckets.most_common()]
    else:
        actions = []
        if high:
            actions.append("优先跟进高风险帖子，必要时由辅导员或心理中心介入")
        if rate > 40:
            actions.append("负向情绪占比较高，建议开展小范围支持活动或主题班会")
        actions.append("保持求助入口可见，告知学生可预约心理老师或拨打 12356")
        paragraphs.append(
            "综合情绪、风险与话题数据，本期需要重点关注高风险个体的跟进与负向情绪的疏导。"
        )
        bullets = actions

    return {
        "paragraphs": paragraphs,
        "bullets": bullets,
        "evidence": _section_evidence(section_id, snapshot),
        "charts": section.get("charts") or [],
        "written_by": "rule",
    }


def _normalize_section(data: dict) -> dict | None:
    if not isinstance(data, dict):
        return None
    paragraphs = [str(item).strip()[:1200] for item in (data.get("paragraphs") or []) if str(item).strip()]
    bullets = [str(item).strip()[:200] for item in (data.get("bullets") or []) if str(item).strip()]
    if not paragraphs and not bullets:
        return None
    return {"paragraphs": paragraphs[:5], "bullets": bullets[:6]}


async def write_section(
    section: dict, snapshot: dict, memos: list[dict], use_llm: bool
) -> dict:
    if use_llm:
        digest = snapshot_digest(snapshot, max_posts=12)
        try:
            text = await ai_proxy.complete(
                section_messages(section["title"], section["roles"], digest, memos),
                temperature=0.4,
                timeout=45,
                max_tokens=800,
            )
            data = _normalize_section(extract_json(text) or {})
            if data:
                return {
                    "paragraphs": data["paragraphs"],
                    "bullets": data["bullets"],
                    "evidence": _section_evidence(section["id"], snapshot),
                    "charts": section.get("charts") or [],
                    "written_by": "llm",
                }
        except Exception:  # noqa: BLE001 - 单节失败不影响整份报告
            pass
    return rule_section(section, snapshot, memos)


def reflection_gaps(section: dict, snapshot: dict, memos: list[dict]) -> list[str]:
    overview = _overview(snapshot)
    gaps: list[str] = []
    for memo in memos:
        if memo.get("role") in section["roles"]:
            gaps.extend(memo.get("gaps") or [])
            if float(memo.get("confidence") or 0) < 0.6:
                gaps.append("分析置信度偏低，需要补充证据")
    if section["id"] == "s2" and overview.get("negative_rate", 0) > 40:
        gaps.append("负向占比较高，需要解释可能的集中原因")
    if section["id"] == "s3" and overview.get("risk_high", 0) >= 3:
        gaps.append("高风险帖子较多，需要区分危机信号与一般负向情绪")
    if overview.get("total", 0) < 8 and section["id"] == "s1":
        gaps.append("样本量不足，需要标注结论的局限")
    return gaps[:2]


async def reflect_section(
    section: dict, result: dict, gaps: list[str], snapshot: dict
) -> dict:
    try:
        text = await ai_proxy.complete(
            reflect_messages(section["title"], gaps, result.get("paragraphs") or []),
            temperature=0.35,
            timeout=45,
            max_tokens=800,
        )
        data = _normalize_section(extract_json(text) or {})
        if data:
            result = dict(result)
            result["paragraphs"] = data["paragraphs"]
            result["bullets"] = data["bullets"] or result.get("bullets") or []
            result["written_by"] = "reflected"
    except Exception:  # noqa: BLE001
        pass
    return result


async def run_roles(snapshot: dict, use_llm: bool, cancel_event: asyncio.Event | None = None) -> list[dict]:
    tasks = [run_role(role, snapshot, use_llm) for role in ROLES]
    if cancel_event is not None and cancel_event.is_set():
        raise asyncio.CancelledError
    return list(await asyncio.gather(*tasks))
