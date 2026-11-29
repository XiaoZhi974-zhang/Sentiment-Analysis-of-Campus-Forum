# -*- coding: utf-8 -*-
"""分析报告的中间表示（IR）与 Markdown 渲染。

IR 只包含受限字段，图表类型走白名单，前端据此渲染，避免执行任意内容。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

CHART_TYPES = {"line", "bar", "pie", "doughnut", "gauge"}
ROLE_KEYS = {"emotion", "topic", "action", "host"}
MAX_PARAGRAPHS = 8
MAX_BULLETS = 10
MAX_EVIDENCE = 6


def _text(value, limit: int = 1200) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return text[:limit]


def _string_list(value, limit: int, item_limit: int = 400) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    items = []
    for item in value:
        text = _text(item, item_limit)
        if text:
            items.append(text)
        if len(items) >= limit:
            break
    return items


@dataclass
class Evidence:
    post_id: int | None = None
    title: str = ""
    risk_level: str = "low"

    def to_dict(self) -> dict:
        return {"post_id": self.post_id, "title": self.title, "risk_level": self.risk_level}

    @classmethod
    def from_dict(cls, data: dict) -> "Evidence":
        try:
            post_id = int(data.get("post_id"))
        except (TypeError, ValueError):
            post_id = None
        risk = data.get("risk_level")
        return cls(
            post_id=post_id,
            title=_text(data.get("title"), 100),
            risk_level=risk if risk in {"low", "medium", "high"} else "low",
        )


@dataclass
class ChartSpec:
    id: str
    type: str
    title: str = ""
    x: list = field(default_factory=list)
    series: list = field(default_factory=list)
    unit: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "type": self.type,
            "title": self.title,
            "x": self.x,
            "series": self.series,
            "unit": self.unit,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ChartSpec":
        chart_type = data.get("type")
        if chart_type not in CHART_TYPES:
            chart_type = "bar"
        categories = [str(item)[:40] for item in (data.get("x") or [])][:48]
        series = []
        for item in (data.get("series") or [])[:6]:
            if not isinstance(item, dict):
                continue
            values = []
            for number in (item.get("data") or [])[:48]:
                try:
                    values.append(round(float(number), 3))
                except (TypeError, ValueError):
                    values.append(0)
            series.append({"name": _text(item.get("name"), 40), "data": values})
        return cls(
            id=_text(data.get("id"), 20) or "chart",
            type=chart_type,
            title=_text(data.get("title"), 80),
            x=categories,
            series=series,
            unit=_text(data.get("unit"), 10),
        )


@dataclass
class Section:
    id: str
    order: int
    title: str
    roles: list = field(default_factory=list)
    paragraphs: list = field(default_factory=list)
    bullets: list = field(default_factory=list)
    evidence: list = field(default_factory=list)
    charts: list = field(default_factory=list)
    status: str = "done"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "order": self.order,
            "title": self.title,
            "roles": self.roles,
            "paragraphs": self.paragraphs,
            "bullets": self.bullets,
            "evidence": [item.to_dict() for item in self.evidence],
            "charts": self.charts,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, data: dict, fallback_order: int = 0) -> "Section":
        roles = [role for role in (data.get("roles") or []) if role in ROLE_KEYS]
        evidence = []
        for item in (data.get("evidence") or [])[:MAX_EVIDENCE]:
            if isinstance(item, dict):
                evidence.append(Evidence.from_dict(item))
        try:
            order = int(data.get("order"))
        except (TypeError, ValueError):
            order = fallback_order
        return cls(
            id=_text(data.get("id"), 20) or f"s{fallback_order}",
            order=order,
            title=_text(data.get("title"), 60) or "未命名章节",
            roles=roles,
            paragraphs=_string_list(data.get("paragraphs"), MAX_PARAGRAPHS),
            bullets=_string_list(data.get("bullets"), MAX_BULLETS, 200),
            evidence=evidence,
            charts=[str(chart)[:20] for chart in (data.get("charts") or [])][:4],
            status="done",
        )


@dataclass
class ReportIR:
    run_id: int
    title: str
    window_hours: int
    mode: str = "rule"
    degraded: bool = True
    overview: dict = field(default_factory=dict)
    sections: list = field(default_factory=list)
    charts: list = field(default_factory=list)
    created_at: str = ""
    version: str = "1.0"

    def to_dict(self) -> dict:
        return {
            "version": self.version,
            "run_id": self.run_id,
            "title": self.title,
            "window_hours": self.window_hours,
            "mode": self.mode,
            "degraded": self.degraded,
            "overview": self.overview,
            "sections": [section.to_dict() for section in self.sections],
            "charts": [chart.to_dict() for chart in self.charts],
            "created_at": self.created_at or datetime.now().astimezone().isoformat(timespec="seconds"),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ReportIR":
        sections = [
            Section.from_dict(item, index)
            for index, item in enumerate(data.get("sections") or [], start=1)
            if isinstance(item, dict)
        ]
        charts = [
            ChartSpec.from_dict(item)
            for item in (data.get("charts") or [])
            if isinstance(item, dict)
        ]
        mode = data.get("mode")
        if mode not in {"rule", "llm", "hybrid"}:
            mode = "rule"
        try:
            run_id = int(data.get("run_id") or 0)
        except (TypeError, ValueError):
            run_id = 0
        try:
            window_hours = int(data.get("window_hours") or 24)
        except (TypeError, ValueError):
            window_hours = 24
        return cls(
            run_id=run_id,
            title=_text(data.get("title"), 80) or "校园墙情绪分析报告",
            window_hours=window_hours,
            mode=mode,
            degraded=bool(data.get("degraded", True)),
            overview=data.get("overview") if isinstance(data.get("overview"), dict) else {},
            sections=sections,
            charts=charts,
            created_at=_text(data.get("created_at"), 40),
        )


def validate_ir(data: dict) -> ReportIR:
    return ReportIR.from_dict(data or {})


def render_markdown(ir: ReportIR) -> str:
    overview = ir.overview or {}
    lines = [
        f"# {ir.title}",
        "",
        (
            f"> 时间窗口：近 {ir.window_hours} 小时 ｜ 生成模式：{ir.mode} ｜ "
            f"样本：{overview.get('total', 0)} 条"
        ),
        "",
        (
            f"- 负向占比：{overview.get('negative_rate', 0)}% ｜ "
            f"高风险：{overview.get('risk_high', 0)} 条 ｜ "
            f"平均情绪分：{overview.get('avg_score', 0)}"
        ),
        "",
    ]
    for section in sorted(ir.sections, key=lambda item: item.order):
        lines.append(f"## {section.order}. {section.title}")
        lines.append("")
        for paragraph in section.paragraphs:
            lines.append(paragraph)
            lines.append("")
        for bullet in section.bullets:
            lines.append(f"- {bullet}")
        if section.bullets:
            lines.append("")
        for evidence in section.evidence:
            lines.append(
                f"- 证据帖 #{evidence.post_id}（{evidence.risk_level}）：{evidence.title}"
            )
        lines.append("")
    lines.append("---")
    lines.append("本报告仅基于站内公开帖子自动生成，不构成医学诊断。")
    return "\n".join(lines)
