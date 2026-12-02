# -*- coding: utf-8 -*-
"""端到端冒烟：登录 → 启动 campus_wall 探针 → 校验双进程 → 停止。"""
import sqlite3
import sys
import time
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8000"
BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))
from service import auth  # noqa: E402

USER, PWD = "probe_smoke_admin", "smoke123456"

# 幂等插入测试 admin（本地开发库）
with sqlite3.connect(BACKEND / "data" / "accounts.sqlite3") as conn:
    conn.execute(
        "INSERT OR REPLACE INTO accounts(username, salt, password_hash, role, status) VALUES (?,?,?,?,?)",
        (USER, "ab" * 16, auth.digest(PWD, "ab" * 16), "admin", "approved"),
    )

s = requests.Session()
r = s.post(f"{BASE}/api/auth/login", json={"username": USER, "password": PWD, "role": "admin"}, timeout=5)
assert r.status_code == 200, f"login failed: {r.status_code} {r.text}"
print("login OK")

r = s.post(f"{BASE}/api/probe/start", json={"source": "campus_wall", "interval": 30}, timeout=15)
assert r.status_code == 200, f"probe start failed: {r.status_code} {r.text}"
data = r.json()
assert data["running"], data
assert data["source"] == "campus_wall", data
assert len(data["pids"]) == 2, f"应 2 个采集进程: {data['pids']}"
print(f"probe start OK: pids={data['pids']}")

time.sleep(3)
r = s.get(f"{BASE}/api/probe/status", timeout=5)
st = r.json()
assert st["running"], st
print("probe status OK: running, last_status=", (st.get("last_status") or {}).get("type"))

r = s.post(f"{BASE}/api/probe/stop", timeout=15)
st = r.json()
assert not st["running"], st
print("probe stop OK")
print("PASS: E2E login -> campus_wall start(2 procs) -> status -> stop")
