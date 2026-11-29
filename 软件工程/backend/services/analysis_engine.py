# -*- coding: utf-8 -*-
"""深度分析任务引擎：状态机、SSE 事件、并发限制与取消。

任务由引擎注册表持有，不随 HTTP 请求结束；SSE 断线可回放，任务照常落库。
"""

from __future__ import annotations

import asyncio
import json
import time
from collections import deque
from datetime import datetime

import db
from services import ai_proxy
from services.analysis_agents import (
    SECTION_PLAN,
    build_charts,
    reflect_section,
    reflection_gaps,
    run_roles,
    write_section,
)
from services.analysis_data import collect_snapshot
from services.analysis_ir import ChartSpec, Evidence, ReportIR, Section

MAX_EVENTS = 500
DEADLINE_SECONDS = 180.0
ACTIVE_STATUSES = {"queued", "running"}


class AnalysisRun:
    def __init__(self, report_id: int, hours: int, title: str):
        self.id = report_id
        self.hours = hours
        self.title = title
        self.status = "queued"
        self.phase = "queued"
        self.progress = 0
        self.mode = "rule"
        self.degraded = True
        self.events: deque = deque(maxlen=MAX_EVENTS)
        self.section_results: dict[str, dict] = {}
        self.snapshot: dict | None = None
        self.charts: dict | None = None
        self.ir: dict | None = None
        self.task: asyncio.Task | None = None
        self.cancel = asyncio.Event()
        self.started_at = time.monotonic()
        self._seq = 0

    def publish(self, event_type: str, data: dict) -> None:
        self._seq += 1
        self.events.append({"seq": self._seq, "type": event_type, **data})

    def events_after(self, after: int) -> list[dict]:
        return [event for event in self.events if event["seq"] > after]

    def summary(self) -> dict:
        return {
            "id": self.id,
            "status": self.status,
            "phase": self.phase,
            "progress": self.progress,
            "mode": self.mode,
            "degraded": self.degraded,
            "window_hours": self.hours,
            "title": self.title,
        }


def _format_event(event: dict) -> str:
    body = {key: value for key, value in event.items() if key not in {"seq", "type"}}
    payload = json.dumps(body, ensure_ascii=False)
    return f"id: {event['seq']}\nevent: {event['type']}\ndata: {payload}\n\n"


def _build_ir(
    run: AnalysisRun,
    snapshot: dict,
    charts: dict,
    mode: str,
    degraded: bool,
) -> dict:
    sections = []
    for order, plan in enumerate(SECTION_PLAN, start=1):
        result = run.section_results.get(plan["id"]) or {}
        sections.append(
            Section(
                id=plan["id"],
                order=order,
                title=plan["title"],
                roles=plan["roles"],
                paragraphs=result.get("paragraphs") or [],
                bullets=result.get("bullets") or [],
                evidence=[
                    Evidence.from_dict(item) for item in (result.get("evidence") or [])
                ],
                charts=result.get("charts") or plan["charts"],
            )
        )
    report = ReportIR(
        run_id=run.id,
        title=run.title,
        window_hours=run.hours,
        mode=mode,
        degraded=degraded,
        overview=snapshot.get("overview") or {},
        sections=sections,
        charts=[
            ChartSpec.from_dict(item) for item in charts.values() if isinstance(item, dict)
        ],
        created_at=datetime.now().astimezone().isoformat(timespec="seconds"),
    )
    return report.to_dict()


class AnalysisEngine:
    def __init__(self) -> None:
        self._runs: dict[int, AnalysisRun] = {}
        self._lock = asyncio.Lock()
        self._active_id: int | None = None

    def get_run(self, report_id: int) -> AnalysisRun | None:
        return self._runs.get(report_id)

    def active_run(self) -> AnalysisRun | None:
        if self._active_id is None:
            return None
        run = self._runs.get(self._active_id)
        if run and run.status in ACTIVE_STATUSES:
            return run
        return None

    def status(self) -> dict:
        active = self.active_run()
        return {
            "active": bool(active),
            "run": active.summary() if active else None,
            "runs": len(self._runs),
        }

    async def start(self, hours: int) -> AnalysisRun:
        async with self._lock:
            if self.active_run() is not None:
                raise RuntimeError("已有分析任务在运行")
            title = f"近 {hours} 小时校园墙情绪深度分析"
            record = await asyncio.to_thread(db.insert_analysis_report, hours, title)
            run = AnalysisRun(record["id"], hours, title)
            run.publish(
                "progress",
                {
                    "run_id": run.id,
                    "phase": "queued",
                    "percent": 0,
                    "message": "任务已创建，等待开始",
                },
            )
            self._runs[run.id] = run
            self._active_id = run.id
            run.task = asyncio.create_task(self._drive(run))
            return run

    async def cancel(self, report_id: int) -> bool:
        run = self._runs.get(report_id)
        if not run or run.status not in ACTIVE_STATUSES:
            return False
        run.cancel.set()
        if run.task and not run.task.done():
            run.task.cancel()
            try:
                await asyncio.wait_for(asyncio.shield(run.task), timeout=8)
            except (asyncio.CancelledError, asyncio.TimeoutError, Exception):
                pass
        return True

    async def shutdown(self) -> None:
        for run in list(self._runs.values()):
            if run.status in ACTIVE_STATUSES and run.task and not run.task.done():
                run.cancel.set()
                run.task.cancel()
        tasks = [
            run.task
            for run in self._runs.values()
            if run.task and not run.task.done()
        ]
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def stream(self, run: AnalysisRun, after: int = 0):
        last = max(0, after)
        idle = 0.0
        while True:
            for event in run.events_after(last):
                last = event["seq"]
                yield _format_event(event)
            if run.status not in ACTIVE_STATUSES and not run.events_after(last):
                break
            await asyncio.sleep(0.4)
            idle += 0.4
            if idle >= 15.0:
                idle = 0.0
                yield f"id: {last}\nevent: heartbeat\ndata: {{}}\n\n"

    # ---------- 内部流程 ----------

    def _check_deadline(self, run: AnalysisRun) -> None:
        if time.monotonic() - run.started_at > DEADLINE_SECONDS:
            raise TimeoutError("分析超时，已中止")

    def _progress(self, run: AnalysisRun, phase: str, percent: int, message: str) -> None:
        run.phase = phase
        run.progress = percent
        run.publish(
            "progress",
            {
                "run_id": run.id,
                "phase": phase,
                "percent": percent,
                "message": message,
            },
        )

    async def _update(self, run: AnalysisRun, **fields) -> None:
        await asyncio.to_thread(db.update_analysis_report, run.id, **fields)

    async def _drive(self, run: AnalysisRun) -> None:
        try:
            run.status = "running"
            await self._update(run, status="running", phase="collect", progress=5)
            self._progress(run, "collect", 5, "正在收集帖子数据")
            run.snapshot = await asyncio.to_thread(
                collect_snapshot, run.hours, 200
            )
            snapshot = run.snapshot
            self._check_deadline(run)

            self._progress(
                run,
                "plan",
                12,
                f"已收集 {snapshot.get('total', 0)} 条帖子，正在规划报告章节",
            )
            run.charts = build_charts(snapshot)
            use_llm = ai_proxy.enabled()

            self._progress(
                run,
                "analyze",
                20,
                "情绪、话题、行动三个 Agent 开始分析"
                + ("" if use_llm else "（未配置 Key，使用本地规则）"),
            )
            memos = await run_roles(snapshot, use_llm, run.cancel)
            self._check_deadline(run)
            for memo in memos:
                run.publish(
                    "agent",
                    {
                        "run_id": run.id,
                        "role": memo.get("role"),
                        "status": "done",
                        "summary": memo.get("summary"),
                        "confidence": memo.get("confidence"),
                        "source": memo.get("source"),
                        "round": 1,
                    },
                )

            semaphore = asyncio.Semaphore(3)
            reflection_budget = {"left": 2}

            async def process_section(plan: dict) -> None:
                async with semaphore:
                    if run.cancel.is_set():
                        raise asyncio.CancelledError
                    self._check_deadline(run)
                    result = await write_section(plan, snapshot, memos, use_llm)
                    reflect_gaps: list[str] = []
                    if use_llm and result.get("written_by") == "llm":
                        reflect_gaps = reflection_gaps(plan, snapshot, memos)
                        if reflect_gaps and reflection_budget["left"] > 0:
                            reflection_budget["left"] -= 1
                            result = await reflect_section(
                                plan, result, reflect_gaps, snapshot
                            )
                            run.publish(
                                "agent",
                                {
                                    "run_id": run.id,
                                    "section_id": plan["id"],
                                    "role": "host",
                                    "status": "reflected",
                                    "summary": "主持人针对缺口完成一轮反思补强",
                                    "confidence": 0.8,
                                    "source": "llm",
                                    "round": 2,
                                },
                            )
                    run.section_results[plan["id"]] = result
                    done = len(run.section_results)
                    percent = 20 + int(60 * done / len(SECTION_PLAN))
                    self._progress(
                        run,
                        "analyze",
                        percent,
                        f"已完成：{plan['title']}（{done}/{len(SECTION_PLAN)}）",
                    )
                    run.publish(
                        "section",
                        {
                            "run_id": run.id,
                            "index": done,
                            "id": plan["id"],
                            "title": plan["title"],
                            "status": "done",
                            "summary": (result.get("paragraphs") or [""])[0][:160],
                            "chart_ids": result.get("charts") or [],
                        },
                    )

            try:
                await asyncio.gather(*(process_section(plan) for plan in SECTION_PLAN))
            finally:
                if run.cancel.is_set():
                    raise asyncio.CancelledError
            self._check_deadline(run)

            self._progress(run, "synthesize", 90, "主持人汇总报告")
            wrote_llm = any(
                result.get("written_by") in {"llm", "reflected"}
                for result in run.section_results.values()
            )
            any_rule = any(
                result.get("written_by") == "rule"
                for result in run.section_results.values()
            )
            if not use_llm or not wrote_llm:
                mode, degraded = "rule", True
            elif any_rule:
                mode, degraded = "hybrid", True
            else:
                mode, degraded = "llm", False

            run.ir = _build_ir(run, snapshot, run.charts, mode, degraded)
            run.mode = mode
            run.degraded = degraded
            await self._update(
                run,
                status="done",
                phase="done",
                progress=100,
                mode=mode,
                degraded=0 if not degraded else 1,
                ir_json=json.dumps(run.ir, ensure_ascii=False),
            )
            run.status = "done"
            self._progress(run, "done", 100, "报告已生成")
            run.publish(
                "done",
                {
                    "run_id": run.id,
                    "status": "done",
                    "mode": mode,
                    "degraded": degraded,
                },
            )
        except asyncio.CancelledError:
            await self._finish_interrupted(run, "cancelled", "用户取消了分析")
        except Exception as exc:  # noqa: BLE001
            await self._finish_interrupted(
                run, "failed", f"{type(exc).__name__}: {exc}"
            )
        finally:
            async with self._lock:
                if self._active_id == run.id:
                    self._active_id = None

    async def _finish_interrupted(self, run: AnalysisRun, status: str, message: str) -> None:
        run.status = status
        ir_json = None
        try:
            if run.snapshot is not None and run.charts is not None:
                partial = _build_ir(
                    run, run.snapshot, run.charts, "rule", True
                )
                partial["degraded"] = True
                partial["mode"] = "rule"
                ir_json = json.dumps(partial, ensure_ascii=False)
                run.ir = partial
        except Exception:  # noqa: BLE001 - 部分报告失败不应影响状态落库
            ir_json = None
        await self._update(
            run,
            status=status,
            phase=run.phase,
            progress=run.progress,
            ir_json=ir_json,
            error=message,
        )
        if status == "cancelled":
            run.publish(
                "done",
                {
                    "run_id": run.id,
                    "status": "cancelled",
                    "mode": run.mode,
                    "degraded": run.degraded,
                },
            )
        else:
            run.publish(
                "error",
                {
                    "run_id": run.id,
                    "phase": run.phase,
                    "message": message,
                    "degraded": True,
                },
            )
            run.publish(
                "done",
                {
                    "run_id": run.id,
                    "status": status,
                    "mode": run.mode,
                    "degraded": True,
                },
            )
