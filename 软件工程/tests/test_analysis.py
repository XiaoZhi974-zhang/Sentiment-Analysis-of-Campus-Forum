# -*- coding: utf-8 -*-
"""深度分析模块单元测试与接口冒烟测试（标准库 unittest）。

运行（仓库根目录）：
    python -m unittest discover -s 软件工程/tests -v
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

BASE_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = BASE_DIR / "backend"
sys.path.insert(0, str(BACKEND_DIR))

TMP_DIR = tempfile.mkdtemp(prefix="campusmind-test-")
os.environ["CM_DB_PATH"] = str(Path(TMP_DIR) / "test.db")
os.environ["PROBE_AUTOSTART"] = "0"
os.environ.pop("AI_API_KEY", None)

import db  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from main import app  # noqa: E402
from services import auth, analysis_agents, analysis_data, analysis_engine, llm_json
auth.DB = Path(TMP_DIR) / "accounts.sqlite3"  # noqa: E402
from services.analysis_ir import validate_ir  # noqa: E402


def _seed_posts(count: int = 12) -> None:
    now = db.now_iso()
    for index in range(count):
        sentiment = ("negative", "positive", "neutral")[index % 3]
        risk = "high" if index % 6 == 0 else ("medium" if index % 4 == 0 else "low")
        db.insert_post(
            {
                "source": "test",
                "external_id": f"test-{index}",
                "author": "测试同学",
                "title": f"测试帖子 {index}：期末压力与睡眠",
                "content": "最近复习压力很大，晚上总是失眠，有点焦虑。",
                "sentiment": sentiment,
                "score": -0.6 if sentiment == "negative" else (0.5 if sentiment == "positive" else 0.0),
                "keywords": ["期末", "压力", "睡眠", "焦虑"],
                "risk_level": risk,
                "created_at": now,
            }
        )


def setUpModule() -> None:
    db.init_db()
    _seed_posts()


class DataAndIrTests(unittest.TestCase):
    def test_extract_json_repairs_fence_and_trailing_comma(self):
        data = llm_json.extract_json('```json\n{"summary": "ok", "items": [1, 2,],}\n```')
        self.assertEqual(data, {"summary": "ok", "items": [1, 2]})

    def test_extract_json_returns_none_for_plain_text(self):
        self.assertIsNone(llm_json.extract_json("这不是 JSON"))

    def test_snapshot_shape_and_privacy(self):
        snapshot = analysis_data.collect_snapshot(24, 200)
        self.assertGreaterEqual(snapshot["total"], 12)
        overview = snapshot["overview"]
        for key in ("total", "negative_rate", "risk_high", "avg_score", "sources"):
            self.assertIn(key, overview)
        self.assertEqual(len(snapshot["trend"]["labels"]), 24)
        self.assertEqual(len(snapshot["trend"]["series"]["negative"]), 24)
        self.assertTrue(snapshot["risk_posts"])
        self.assertNotIn("author", snapshot["posts"][0])
        self.assertNotIn("url", snapshot["posts"][0])

    def test_keywords_and_chart_specs(self):
        snapshot = analysis_data.collect_snapshot(24, 200)
        self.assertTrue(snapshot["keywords"])
        self.assertLessEqual(len(snapshot["keywords"]), 12)
        charts = analysis_agents.build_charts(snapshot)
        self.assertEqual(set(charts), {"c1", "c2", "c3", "c4", "c5"})
        self.assertEqual(charts["c1"]["type"], "line")
        self.assertEqual(len(charts["c1"]["x"]), 24)

    def test_rule_section_fallback(self):
        snapshot = analysis_data.collect_snapshot(24, 200)
        memos = [analysis_agents.rule_memo(role, snapshot) for role in analysis_agents.ROLES]
        for plan in analysis_agents.SECTION_PLAN:
            section = analysis_agents.rule_section(plan, snapshot, memos)
            self.assertEqual(section["written_by"], "rule")
            self.assertTrue(section["paragraphs"] or section["bullets"])

    def test_validate_ir_filters_unknown_values(self):
        ir = validate_ir(
            {
                "run_id": 1,
                "title": "测试报告",
                "window_hours": 24,
                "sections": [
                    {"id": "s1", "order": 1, "title": "章节", "roles": ["emotion", "evil"]}
                ],
                "charts": [
                    {"id": "c1", "type": "evil", "series": [{"name": "a", "data": ["x", 1]}]}
                ],
            }
        )
        self.assertEqual(ir.sections[0].roles, ["emotion"])
        self.assertEqual(ir.charts[0].type, "bar")
        self.assertEqual(ir.charts[0].series[0]["data"], [0.0, 1.0])


class AnalysisApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)
        cls.client.__enter__()
        result = cls.client.post("/api/auth/register", json={"username": "test_user", "password": "test_password"})
        assert result.status_code == 201, result.text

    @classmethod
    def tearDownClass(cls) -> None:
        cls.client.__exit__(None, None, None)

    def _wait(self, report_id: int, timeout: float = 30.0) -> dict:
        deadline = time.time() + timeout
        detail: dict = {}
        while time.time() < deadline:
            detail = self.client.get(f"/api/analysis/{report_id}").json()
            if detail.get("status") not in {"queued", "running"}:
                return detail
            time.sleep(0.2)
        self.fail(f"分析任务未在 {timeout}s 内完成：{detail}")

    def test_full_analysis_flow_without_api_key(self):
        response = self.client.post("/api/analysis", json={"hours": 24})
        self.assertEqual(response.status_code, 201)
        run = response.json()
        self.assertEqual(run["status"], "queued")
        self.assertEqual(run["hours"], 24)

        detail = self._wait(run["id"])
        self.assertEqual(detail["status"], "done")
        self.assertEqual(detail["mode"], "rule")
        self.assertTrue(detail["degraded"])
        ir = detail["ir"]
        self.assertIsNotNone(ir)
        self.assertEqual(ir["version"], "1.0")
        self.assertEqual(len(ir["sections"]), 6)
        self.assertEqual(len(ir["charts"]), 5)
        self.assertTrue(any(section["paragraphs"] for section in ir["sections"]))
        for section in ir["sections"]:
            for chart_id in section["charts"]:
                self.assertIn(chart_id, {chart["id"] for chart in ir["charts"]})

        history = self.client.get("/api/analysis?limit=5").json()["items"]
        self.assertTrue(any(item["id"] == run["id"] for item in history))

        stream = self.client.get(f"/api/analysis/{run['id']}/stream?after=0")
        self.assertEqual(stream.status_code, 200)
        self.assertIn("event: progress", stream.text)
        self.assertIn("event: section", stream.text)
        self.assertIn("event: done", stream.text)
        self.assertIn("id: 1", stream.text)

        cancel = self.client.post(f"/api/analysis/{run['id']}/cancel")
        self.assertEqual(cancel.status_code, 409)

    def test_concurrent_start_conflict_and_cancel(self):
        async def slow_roles(snapshot, use_llm, cancel_event=None):
            await asyncio.sleep(5)
            return [analysis_agents.rule_memo(role, snapshot) for role in analysis_agents.ROLES]

        with mock.patch.object(analysis_engine, "run_roles", side_effect=slow_roles):
            first = self.client.post("/api/analysis", json={"hours": 24})
            self.assertEqual(first.status_code, 201)
            report_id = first.json()["id"]

            second = self.client.post("/api/analysis", json={"hours": 12})
            self.assertEqual(second.status_code, 409)

            cancel = self.client.post(f"/api/analysis/{report_id}/cancel")
            self.assertEqual(cancel.status_code, 200)

            detail = self._wait(report_id, timeout=15)
            self.assertEqual(detail["status"], "cancelled")
            self.assertIn("取消", detail.get("error") or "")

    def test_invalid_requests(self):
        self.assertEqual(self.client.get("/api/analysis/999999").status_code, 404)
        self.assertEqual(self.client.post("/api/analysis", json={"hours": 0}).status_code, 422)
        self.assertEqual(self.client.get("/api/analysis/999999/stream").status_code, 404)


if __name__ == "__main__":
    unittest.main()
