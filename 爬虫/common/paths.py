"""从接口返回的 JSON 里按路径取值、自动寻找记录列表。

路径语法：点分路径，如 "data.items"；"*" 表示对数组的每个元素继续取值。
不引入第三方依赖。
"""

from __future__ import annotations

import hashlib
import json
from collections import deque
from typing import Any

MISSING = object()


def _step(data: Any, parts: list[str]) -> Any:
    if not parts:
        return data
    part, rest = parts[0], parts[1:]
    if part == "*":
        if not isinstance(data, list):
            return MISSING
        collected: list[Any] = []
        for item in data:
            value = _step(item, rest)
            if value is not MISSING:
                if isinstance(value, list):
                    collected.extend(value)
                else:
                    collected.append(value)
        return collected if collected else MISSING
    if isinstance(data, dict):
        if part not in data:
            return MISSING
        return _step(data[part], rest)
    if isinstance(data, list):
        # 数组视为隐式通配：对每个元素继续取剩余路径
        collected = []
        for item in data:
            value = _step(item, parts)
            if value is not MISSING:
                if isinstance(value, list):
                    collected.extend(value)
                else:
                    collected.append(value)
        return collected if collected else MISSING
    return MISSING


def get_path(data: Any, path: str) -> Any:
    """按点分路径取值；取不到返回 MISSING。"""
    if not path or path == ".":
        return data
    return _step(data, [p for p in path.split(".") if p])


def find_records_with_path(payload: Any) -> tuple[list[dict], str]:
    """从任意 JSON 里找出"最像记录列表"的数组，返回 (列表, 路径)。

    先看顶层常用键名，再对常见包装键广度优先搜索；只启发式识别，结果需人工核对。
    """
    if isinstance(payload, list):
        if payload and all(isinstance(item, dict) for item in payload):
            return payload, "."
        return [], ""
    if not isinstance(payload, dict):
        return [], ""

    preferred = ("items", "records", "list", "posts", "articles", "rows")
    for key in preferred:
        value = payload.get(key)
        if isinstance(value, list) and value and all(isinstance(item, dict) for item in value):
            return value, key

    queue = deque((payload.get(key), key) for key in ("data", "result", "content", "info") if key in payload)
    while queue:
        value, path = queue.popleft()
        if isinstance(value, list):
            if value and all(isinstance(item, dict) for item in value):
                return value, path
        elif isinstance(value, dict):
            for key, item in value.items():
                queue.append((item, f"{path}.{key}"))
    return [], ""


def find_records(payload: Any) -> list[dict]:
    """find_records_with_path 的简写：只要列表。"""
    records, _ = find_records_with_path(payload)
    return records


def stable_hash(value: dict) -> str:
    """无 id 字段时的兜底主键：整个记录的 sha256。"""
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()
