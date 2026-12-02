# -*- coding: utf-8 -*-
"""campus_wall 合并源冒烟：ProbeManager 一次拉起狐友+树洞两个采集进程。"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from service.probe_manager import ProbeManager, SOURCE_SCRIPTS  # noqa: E402

events: list[dict] = []


async def broadcast(event: dict) -> None:
    events.append(event)


async def main() -> None:
    assert "campus_wall" in SOURCE_SCRIPTS, "campus_wall 未登记"
    assert len(SOURCE_SCRIPTS["campus_wall"]) == 2, "campus_wall 应映射两个采集脚本"
    manager = ProbeManager(broadcast)
    ok = await manager.start("campus_wall", 30.0)
    assert ok, "探针启动失败"
    status = manager.status()
    assert status["running"], "状态应为运行中"
    assert len(status["pids"]) == 2, f"应拉起 2 个进程，实际 {status['pids']}"
    assert status["source"] == "campus_wall"
    await asyncio.sleep(3)
    await manager.stop()
    assert not manager.running, "stop 后应无存活进程"
    stopped = [e for e in events if e.get("type") == "probe" and not e.get("running")]
    assert stopped, "stop 应广播 running:False"
    print("PASS: campus_wall 一次拉起 2 个采集进程", status["pids"], "→ stop 干净退出")


asyncio.run(main())
