# -*- coding: utf-8 -*-
"""探针进程管理：拉起采集脚本，读取 JSON Lines，落库并广播。

使用 subprocess + 后台线程读取标准输出，避免依赖 Windows 事件循环的具体实现，
在任何 uvicorn 启动方式下都能工作。

数据源 → 采集脚本映射（SOURCE_SCRIPTS，值为脚本列表，可一次拉起多个采集进程）：
  campus_wall（校园墙）→ 同时运行 huyou + shudong_ui 两个爬虫，事件统一以
                          campus_wall 入库，前端合并显示为「校园墙」
  huyou / shudong_ui   → 单独运行对应爬虫（调试用）
未登记的 source 回退到 计算机网络/probe/probe.py（兼容旧的 smth / baidu / mock 启动方式）。
所有脚本输出相同的 JSON Lines 事件协议，可整链路复用。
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
from service.sentiment import analyze

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROBE_PATH = BACKEND_DIR.parents[1] / "计算机网络" / "probe" / "probe.py"
HUYOU_SCRIPT = BACKEND_DIR / "crawlers" / "huyou_circle_crawler" / "crawl_huyou_circle.py"
SHUDONG_SCRIPT = BACKEND_DIR / "crawlers" / "shudong_ui_crawler" / "crawl_shudong_ui.py"

# 数据源 → 采集脚本列表。campus_wall 是合并源（校园墙 = 中财树洞 + 狐友中财圈子）。
SOURCE_SCRIPTS: dict[str, list[Path]] = {
    "campus_wall": [HUYOU_SCRIPT, SHUDONG_SCRIPT],
    "huyou": [HUYOU_SCRIPT],
    "shudong_ui": [SHUDONG_SCRIPT],
}

# 各采集脚本的轮询间隔下限（秒）。
# 狐友是公开接口（单次请求约 100ms，无登录态），保证实时抓取：
#   实际间隔 = min(界面「轮询间隔」, HUYOU_MAX_INTERVAL)，不低于下限——
#   界面间隔调得再大，狐友也按 ≤10s 拉新，新帖秒级进库；
# 树洞完全跟随界面「轮询间隔（秒）」（不实时可接受），下限与界面输入框一致（5 秒）。
SCRIPT_MIN_INTERVAL: dict[Path, float] = {
    HUYOU_SCRIPT: 5.0,   # 狐友：实时拉新，下限 5 秒
    SHUDONG_SCRIPT: 5.0,  # 树洞：跟随界面「轮询间隔（秒）」
}

# 狐友实时抓取间隔上限（秒）。树洞不实时无所谓，狐友必须实时。
HUYOU_MAX_INTERVAL = 10.0

Broadcast = Callable[[dict[str, Any]], Awaitable[None]]

# 各采集脚本的额外参数（树洞一屏仅约 2 帖，多抓几屏提高覆盖率）。
# 「点新回→点最新」拉新保持关闭（用户要求）：不带 --refresh，树洞不做 tab 切换，
# 按当前列表内容抓取；详情页截图采集与拉新解耦，用户空闲时自动点进帖子存图。
SCRIPT_EXTRA_ARGS: dict[Path, list[str]] = {
    # --refresh：每轮「切新回→最新」触发列表重取（小程序列表只在 onShow 拉新，
    # 后台窗口是冻结快照，不刷新就永远看不到新帖）
    # --detail-limit 5：每轮点进详情补全的帖子数上限（新帖+截断帖+冷却到期帖）
    SHUDONG_SCRIPT: ["--pages", "3", "--refresh", "--detail-limit", "5"],
}


def eff_interval_for(script: Path, interval: float) -> float:
    """算出某采集脚本的实际轮询间隔（秒）。

    狐友：min(界面间隔, HUYOU_MAX_INTERVAL)，再抬到下限——保证实时；
    其余：max(界面间隔, 下限)——完全跟随界面设置。
    """
    lo = SCRIPT_MIN_INTERVAL.get(script, 5.0)
    if script == HUYOU_SCRIPT:
        return max(lo, min(float(interval), HUYOU_MAX_INTERVAL))
    return max(float(interval), lo)


def _reconcile_seen_with_db() -> None:
    """启动前对账：seen_ids 里标了"已见过"但库里没有的帖子放出来重新抓。

    手动 --once 调试时事件只打到终端、并未入库，却污染了去重状态，
    导致探针之后永远跳过这些帖子。对账后自愈。
    """
    state_dir = BACKEND_DIR / "data" / "crawler_state"
    if not state_dir.is_dir():
        return
    try:
        import sqlite3

        db_path = BACKEND_DIR / "data" / "app.db"
        if not db_path.exists():
            return
        with sqlite3.connect(str(db_path), timeout=5) as conn:
            db_ids = {row[0] for row in conn.execute("SELECT external_id FROM posts")}
    except Exception as exc:  # noqa: BLE001 - 对账失败不能阻塞探针启动
        print(f"[probe] seen/DB 对账跳过: {exc}", flush=True)
        return
    for state_file in state_dir.glob("*_seen_ids.json"):
        try:
            seen = json.loads(state_file.read_text(encoding="utf-8"))
            kept = [i for i in seen if i in db_ids]
            dropped = len(seen) - len(kept)
            if dropped:
                state_file.write_text(json.dumps(kept, ensure_ascii=False), encoding="utf-8")
                print(f"[probe] {state_file.name} 对账放出 {dropped} 条未入库帖子", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"[probe] {state_file.name} 对账失败: {exc}", flush=True)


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
        self._procs: list[subprocess.Popen] = []
        self._proc_scripts: dict[subprocess.Popen, Path] = {}
        self._restart_counts: dict[Path, int] = {}
        self._generation = 0  # 每次 start/stop 递增，作废迟到的自动重启定时器
        self._source = ""
        self._interval = 0.0
        self._started_at = ""
        self._last_status: dict[str, Any] = {}
        self._last_error: dict[str, Any] = {}

    @property
    def running(self) -> bool:
        return any(proc.poll() is None for proc in self._procs)

    def status(self) -> dict[str, Any]:
        scripts = SOURCE_SCRIPTS.get(self._source) or [PROBE_PATH]
        return {
            "running": self.running,
            "source": self._source,
            "interval": self._interval,
            "pid": self._procs[0].pid if self._procs else None,
            "pids": [proc.pid for proc in self._procs],
            "started_at": self._started_at,
            "probe_path": ", ".join(str(script) for script in scripts),
            "last_status": self._last_status,
            "last_error": self._last_error,
        }

    def _spawn(self, script: Path, source: str, interval: float) -> subprocess.Popen:
        """拉起一个采集脚本进程，并挂上 stdout/stderr 读取线程。"""
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        proc = subprocess.Popen(
            [
                sys.executable,
                "-u",
                str(script),
                "--source",
                source,
                "--interval",
                str(eff_interval_for(script, interval)),
                *SCRIPT_EXTRA_ARGS.get(script, []),
            ],
            cwd=str(script.parent),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            creationflags=creationflags,
        )
        self._procs.append(proc)
        self._proc_scripts[proc] = script
        threading.Thread(target=self._read_stdout, args=(proc,), daemon=True).start()
        threading.Thread(target=self._read_stderr, args=(proc,), daemon=True).start()
        return proc

    async def start(self, source: str = "campus_wall", interval: float = 20.0) -> bool:
        self._loop = asyncio.get_running_loop()
        await self.stop()
        scripts = SOURCE_SCRIPTS.get(source) or [PROBE_PATH]
        missing = [str(script) for script in scripts if not script.exists()]
        if missing:
            await self._broadcast(
                {
                    "type": "error",
                    "source": source,
                    "message": f"探针脚本不存在：{missing[0]}",
                }
            )
            return False

        self._source = source
        self._interval = float(interval)
        self._started_at = db.now_iso()
        self._last_status = {}
        self._last_error = {}
        self._procs = []
        self._proc_scripts = {}
        self._restart_counts = {}
        _reconcile_seen_with_db()
        for script in scripts:
            self._spawn(script, source, self._interval)
        await self._broadcast(
            {
                "type": "probe",
                "running": True,
                "source": source,
                "interval": interval,
                "pids": [proc.pid for proc in self._procs],
            }
        )
        return True

    async def stop(self) -> None:
        self._generation += 1  # 作废所有待执行的自动重启
        procs, self._procs = self._procs, []
        self._proc_scripts.clear()
        self._restart_counts.clear()
        if not procs:
            return
        for proc in procs:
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
        if proc not in self._procs:
            return  # 已由 stop() 主动终止，不再重启
        self._procs.remove(proc)
        code = proc.poll()
        script = self._proc_scripts.pop(proc, None)
        if script is None or not self._source:
            if not self._procs:
                await self._broadcast(
                    {
                        "type": "probe",
                        "running": False,
                        "source": self._source,
                        "message": f"探针进程已退出（code={code}）",
                    }
                )
            return
        # 采集进程意外退出：自动重启（指数退避 5→10→20→40→60s 封顶），
        # 避免「一个源悄悄死掉、界面还显示运行中」——狐友必须持续实时抓取。
        count = self._restart_counts.get(script, 0) + 1
        self._restart_counts[script] = count
        delay = min(5.0 * (2 ** min(count - 1, 4)), 60.0)
        gen = self._generation
        await self._broadcast(
            {
                "type": "error",
                "source": self._source,
                "message": f"{script.name} 采集进程已退出（code={code}），{delay:.0f}s 后自动重启（第 {count} 次）",
            }
        )
        loop = self._loop
        if loop is not None and not loop.is_closed():
            loop.call_later(delay, lambda: self._schedule(self._respawn(script, gen)))

    async def _respawn(self, script: Path, gen: int) -> None:
        if gen != self._generation or not self._source:
            return  # 探针已被停止/重启，丢弃本次自动重启
        if not script.exists():
            await self._broadcast(
                {
                    "type": "error",
                    "source": self._source,
                    "message": f"{script.name} 脚本不存在，无法自动重启",
                }
            )
            return
        proc = self._spawn(script, self._source, self._interval)
        await self._broadcast(
            {
                "type": "probe",
                "running": True,
                "source": self._source,
                "interval": self._interval,
                "pids": [p.pid for p in self._procs],
                "message": f"{script.name} 已自动重启（pid={proc.pid}）",
            }
        )

    async def _handle(self, event: dict[str, Any]) -> None:
        etype = event.get("type")
        if etype == "post":
            event.setdefault("source", self._source)
            text = f"{event.get('title') or ''}。{event.get('content') or ''}"
            analysis = analyze(text)
            payload = {**event, **analysis}
            try:
                record = await asyncio.to_thread(db.insert_post, payload)
            except Exception as exc:  # noqa: BLE001 - 入库失败必须可见，不能静默丢帖
                print(f"[probe] 帖子入库失败 {event.get('external_id')}: {exc}", flush=True)
                await self._broadcast(
                    {
                        "type": "error",
                        "source": self._source,
                        "message": f"帖子入库失败：{type(exc).__name__}: {exc}",
                        "ts": event.get("ts") or "",
                    }
                )
                return
            if record:
                # 树洞帖卡片截图在爬虫发帖事件前已保存，实时推送直接带上
                # has_card，前端插入新卡片时「查看原帖」按钮即可用
                xid = record.get("external_id") or ""
                if xid.startswith("ui:"):
                    # 冒号在 Windows 文件名非法，统一换下划线（与爬虫保存一致）
                    card_file = BACKEND_DIR / "data" / "card_shots" / f"{xid.replace(':', '_')}.png"
                    record["has_card"] = card_file.is_file()
                await self._broadcast({"type": "post", "post": record})
        elif etype == "status":
            self._last_status = event
            await self._broadcast(event)
        elif etype == "error":
            self._last_error = event
            await self._broadcast(event)
        elif etype == "update":
            # 爬虫点进详情页补全正文后的事件：按 external_id 更新已有帖子
            ext = str(event.get("external_id") or "")
            if not ext:
                return
            try:
                record = await asyncio.to_thread(
                    db.update_post_by_external_id, ext, event.get("fields") or {}
                )
            except Exception as exc:  # noqa: BLE001 - 更新失败不能阻塞探针
                print(f"[probe] 帖子补全失败 {ext}: {exc}", flush=True)
                return
            if record:
                await self._broadcast({"type": "post_update", "post": record})
