# -*- coding: utf-8 -*-
"""探针进程管理：拉起 probe.py，读取 JSON Lines，落库并广播。

使用 subprocess + 后台线程读取标准输出，避免依赖 Windows 事件循环的具体实现，
在任何 uvicorn 启动方式下都能工作。
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Awaitable

import db
from services.sentiment import analyze

PROBE_PATH = Path(__file__).resolve().parents[3] / "计算机网络" / "probe" / "probe.py"

Broadcast = Callable[[dict[str, Any]], Awaitable[None]]


def _terminate(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass


class ProbeManager:
    def __init__(self, broadcast: Broadcast) -> None:
        self._broadcast = broadcast
        self._loop: asyncio.AbstractEventLoop | None = None
        self._proc: subprocess.Popen | None = None
        self._reader: threading.Thread | None = None
        self._source = ""
        self._interval = 0.0
        self._started_at = ""
        self._last_status: dict[str, Any] = {}
        self._last_error: dict[str, Any] = {}

    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def status(self) -> dict[str, Any]:
        return {
            "running": self.running,
            "source": self._source,
            "interval": self._interval,
            "pid": self._proc.pid if self._proc else None,
            "started_at": self._started_at,
            "probe_path": str(PROBE_PATH),
            "last_status": self._last_status,
            "last_error": self._last_error,
        }

    async def start(self, source: str = "smth", interval: float = 20.0) -> bool:
        self._loop = asyncio.get_running_loop()
        await self.stop()
        if not PROBE_PATH.exists():
            await self._broadcast(
                {
                    "type": "error",
                    "source": source,
                    "message": f"探针脚本不存在：{PROBE_PATH}",
                }
            )
            return False

        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self._proc = subprocess.Popen(
            [
                sys.executable,
                "-u",
                str(PROBE_PATH),
                "--source",
                source,
                "--interval",
                str(interval),
            ],
            cwd=str(PROBE_PATH.parent),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            creationflags=creationflags,
        )
        self._source = source
        self._interval = float(interval)
        self._started_at = db.now_iso()
        self._last_status = {}
        self._last_error = {}
        self._reader = threading.Thread(target=self._read_stdout, args=(self._proc,), daemon=True)
        self._reader.start()
        threading.Thread(target=self._read_stderr, args=(self._proc,), daemon=True).start()
        await self._broadcast(
            {"type": "probe", "running": True, "source": source, "interval": interval, "pid": self._proc.pid}
        )
        return True

    async def stop(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        await asyncio.to_thread(_terminate, proc)
        await self._broadcast({"type": "probe", "running": False, "source": self._source})

    def _schedule(self, coro: Awaitable[Any]) -> None:
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        try:
            asyncio.run_coroutine_threadsafe(coro, loop)
        except RuntimeError:
            pass

    def _read_stdout(self, proc: subprocess.Popen) -> None:
        stream = proc.stdout
        if stream is None:
            return
        for raw in iter(stream.readline, b""):
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            self._schedule(self._handle(event))
        self._schedule(self._on_exit(proc))

    def _read_stderr(self, proc: subprocess.Popen) -> None:
        stream = proc.stderr
        if stream is None:
            return
        for raw in iter(stream.readline, b""):
            text = raw.decode("utf-8", errors="replace").rstrip()
            if text:
                print(f"[probe] {text}", flush=True)

    async def _on_exit(self, proc: subprocess.Popen) -> None:
        if proc is not self._proc:
            return
        code = proc.poll()
        self._proc = None
        await self._broadcast(
            {
                "type": "probe",
                "running": False,
                "source": self._source,
                "message": f"探针进程已退出（code={code}）",
            }
        )

    async def _handle(self, event: dict[str, Any]) -> None:
        etype = event.get("type")
        if etype == "post":
            event.setdefault("source", self._source)
            text = f"{event.get('title') or ''}。{event.get('content') or ''}"
            analysis = analyze(text)
            payload = {**event, **analysis}
            record = await asyncio.to_thread(db.insert_post, payload)
            if record:
                await self._broadcast({"type": "post", "post": record})
        elif etype == "status":
            self._last_status = event
            await self._broadcast(event)
        elif etype == "error":
            self._last_error = event
            await self._broadcast(event)
