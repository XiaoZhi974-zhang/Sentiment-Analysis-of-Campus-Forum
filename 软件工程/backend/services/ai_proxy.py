# -*- coding: utf-8 -*-
"""AI 心理支持代理。

优先调用 OpenAI 兼容接口（DeepSeek 等）流式输出；未配置 AI_API_KEY 或调用失败时，
退化为本地规则回复，保证演示环境始终可用。API Key 只在后端读取，不下发前端。
"""

from __future__ import annotations

import asyncio
import json
import os
from typing import AsyncIterator

import httpx

from services.sentiment import analyze, crisis_check

SYSTEM_PROMPT = (
    "你是「心屿」校园心理支持助手，服务对象是在校大学生。要求："
    "1. 只用简体中文，语气温和、具体，不说教；"
    "2. 先共情对方的感受，再给 1-2 条可执行的建议，不要长篇大论；"
    "3. 不做医学诊断、不承诺疗效，必要时建议预约学校心理老师；"
    "4. 一旦出现自伤、自杀等风险表达，先确认对方当下是否安全，"
    "并明确建议联系学校心理健康教育中心、辅导员或拨打心理援助热线（全国 12356，北京 010-82951332）；"
    "5. 全文控制在 200 字以内，最多分 3 段。"
)


def _base_url() -> str:
    return os.getenv("AI_BASE_URL", "https://api.deepseek.com/v1").rstrip("/")


def _api_key() -> str:
    return os.getenv("AI_API_KEY", "").strip()


def _model() -> str:
    return os.getenv("AI_MODEL", "deepseek-chat")


class AIUnavailable(RuntimeError):
    """未配置密钥或上游不可用，调用方应回退到规则逻辑。"""


def enabled() -> bool:
    return bool(_api_key())


def _latest_user_text(messages: list[dict]) -> str:
    for message in reversed(messages):
        if message.get("role") == "user":
            return str(message.get("content") or "")
    return ""


def _fallback_reply(messages: list[dict]) -> str:
    text = _latest_user_text(messages)
    analysis = analyze(text)
    check = crisis_check(text)

    if check["crisis"]:
        return (
            "谢谢你愿意说出来，这本身就需要很大的勇气。你现在的状态听起来很不好，"
            "我想先确认一下：你现在安全吗？身边有没有可以马上联系到的同学、朋友或家人？\n\n"
            "请尽快联系学校心理健康教育中心，或拨打心理援助热线 12356（全国）、"
            "010-82951332（北京）。如果已经有伤害自己的念头，请立刻告诉身边的人，"
            "或前往最近的医院急诊。\n\n"
            "我可以继续陪你聊，但请答应我，先找一个你信任的人说说话，不要一个人扛。"
        )

    if analysis["sentiment"] == "negative":
        return (
            "听起来这段时间你承受了不少，能把这些说出来已经很不容易了。"
            "先别急着给自己下结论，情绪低落的时候，判断往往会比事实更苛刻。\n\n"
            "可以试试从最小的一步开始：今晚按时吃一顿饭、睡前把担心的事写下来、"
            "或者约一个信得过的朋友走一走。如果这种状态持续两周以上，建议到心理中心聊聊。\n\n"
            "想具体说说是什么让你最难受吗？我们可以一起拆一拆。"
        )

    if analysis["sentiment"] == "positive":
        return (
            "能感受到你此刻的轻松和开心，这种时刻值得被好好记住。\n\n"
            "如果愿意，可以把这份能量分一点给身边的人；也可以顺手记录下今天让你心情变好的小事，"
            "低落的时候它会很有用。\n\n"
            "还有什么想分享的吗？我在听。"
        )

    return (
        "我在听。你提到的这件事，听起来对你有些影响，愿意再多说一点吗？\n\n"
        "比如它是从什么时候开始的、最让你在意的是哪一部分。"
        "如果涉及睡眠、学习或人际上的持续困扰，也可以考虑预约心理老师聊一聊，"
        "学校心理中心是免费的。"
    )


async def _fallback_stream(messages: list[dict]) -> AsyncIterator[str]:
    reply = _fallback_reply(messages)
    for index in range(0, len(reply), 14):
        yield reply[index : index + 14]
        await asyncio.sleep(0.03)


async def stream_chat(
    messages: list[dict], system_prompt: str = SYSTEM_PROMPT
) -> AsyncIterator[str]:
    api_key = _api_key()
    if not api_key:
        async for chunk in _fallback_stream(messages):
            yield chunk
        return

    payload = {
        "model": _model(),
        "messages": [{"role": "system", "content": system_prompt}, *messages],
        "stream": True,
        "temperature": 0.7,
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    url = f"{_base_url()}/chat/completions"

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=10.0)) as client:
            async with client.stream("POST", url, json=payload, headers=headers) as response:
                if response.status_code != 200:
                    yield "（AI 服务暂时不可用，已切换为本地回复）\n\n"
                    async for chunk in _fallback_stream(messages):
                        yield chunk
                    return
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data or data == "[DONE]":
                        if data == "[DONE]":
                            break
                        continue
                    try:
                        obj = json.loads(data)
                    except ValueError:
                        continue
                    choices = obj.get("choices") or []
                    if not choices:
                        continue
                    delta = (choices[0].get("delta") or {}).get("content")
                    if delta:
                        yield delta
    except Exception:  # noqa: BLE001 - 网络异常时保底走本地回复
        yield "（连接 AI 服务失败，已切换为本地回复）\n\n"
        async for chunk in _fallback_stream(messages):
            yield chunk


async def complete(
    messages: list[dict],
    system_prompt: str = SYSTEM_PROMPT,
    temperature: float = 0.3,
    timeout: float = 45.0,
    max_tokens: int = 800,
) -> str:
    """非流式补全，供分析 Agent 使用；不可用时抛 AIUnavailable。"""
    api_key = _api_key()
    if not api_key:
        raise AIUnavailable("未配置 AI_API_KEY")

    payload = {
        "model": _model(),
        "messages": [{"role": "system", "content": system_prompt}, *messages],
        "stream": False,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    url = f"{_base_url()}/chat/completions"

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=10.0)) as client:
            response = await client.post(url, json=payload, headers=headers)
    except Exception as exc:  # noqa: BLE001
        raise AIUnavailable(f"AI 请求失败：{type(exc).__name__}") from exc

    if response.status_code != 200:
        raise AIUnavailable(f"AI 服务返回 {response.status_code}")
    try:
        data = response.json()
    except ValueError as exc:
        raise AIUnavailable("AI 返回内容不是 JSON") from exc
    choices = data.get("choices") or []
    if not choices:
        raise AIUnavailable("AI 返回为空")
    content = (choices[0].get("message") or {}).get("content") or ""
    if not content.strip():
        raise AIUnavailable("AI 回复为空")
    return content
