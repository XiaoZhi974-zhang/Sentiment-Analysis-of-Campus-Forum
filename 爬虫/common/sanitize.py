"""落盘前删除常见直接身份字段，避免把不必要的个人信息写入数据库。

树洞是匿名社区，但接口响应里仍可能带 openid 等标识；
默认删除，仅当明确获授权且确有必要时才用 --keep-sensitive 保留。
"""

from __future__ import annotations

from typing import Any

SENSITIVE_KEYS = {
    "openid",
    "unionid",
    "session_key",
    "phone",
    "mobile",
    "telephone",
    "idcard",
    "身份证",
    "真实姓名",
    "real_name",
    "wechat_id",
    "student_id",
    "学号",
    "email",
}


def remove_sensitive(value: Any, keep_sensitive: bool = False) -> Any:
    """递归删除 SENSITIVE_KEYS 中的字段。"""
    if keep_sensitive:
        return value
    if isinstance(value, dict):
        return {
            key: remove_sensitive(item, keep_sensitive)
            for key, item in value.items()
            if str(key).lower() not in SENSITIVE_KEYS
        }
    if isinstance(value, list):
        return [remove_sensitive(item, keep_sensitive) for item in value]
    return value
