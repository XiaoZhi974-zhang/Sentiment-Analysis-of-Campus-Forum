# -*- coding: utf-8 -*-
"""心理老师名录与可预约时段（模拟数据）。"""

from __future__ import annotations

from datetime import datetime, timedelta

DOCTORS: list[dict] = [
    {
        "id": "d1",
        "name": "林知远",
        "title": "副主任医师",
        "avatar": "林",
        "focus": ["学业压力", "睡眠障碍", "情绪调节"],
        "style": "认知行为疗法",
        "intro": "擅长把焦虑拆成可执行的小步骤，帮助同学重建作息与学习节奏。",
        "room": "心理健康中心 A203",
        "days": [1, 2, 4],
        "times": ["09:00", "10:30", "14:00", "15:30"],
    },
    {
        "id": "d2",
        "name": "苏婉",
        "title": "心理咨询师",
        "avatar": "苏",
        "focus": ["人际关系", "失恋陪伴", "家庭沟通"],
        "style": "人本主义取向",
        "intro": "更愿意先听你说完，再一起看看关系里那些被忽略的感受。",
        "room": "心理健康中心 B105",
        "days": [0, 2, 3],
        "times": ["10:00", "13:30", "15:00", "16:30"],
    },
    {
        "id": "d3",
        "name": "陈默",
        "title": "主治医师",
        "avatar": "陈",
        "focus": ["抑郁情绪", "危机干预", "自我认同"],
        "style": "危机干预 + 正念",
        "intro": "处理过较多危机个案，重视安全评估与转介，节奏稳、边界清晰。",
        "room": "心理健康中心 A301",
        "days": [1, 3, 4],
        "times": ["09:30", "11:00", "14:30", "16:00"],
    },
    {
        "id": "d4",
        "name": "周晓禾",
        "title": "实习咨询师",
        "avatar": "周",
        "focus": ["新生适应", "社团人际", "轻度焦虑"],
        "style": "焦点解决短期治疗",
        "intro": "同龄视角，擅长聊适应期的小困扰，预约等待时间通常更短。",
        "room": "心理健康中心 B208",
        "days": [0, 1, 2, 3, 4],
        "times": ["12:30", "14:00", "17:00"],
    },
]


def _build_slots(days: list[int], times: list[str]) -> list[str]:
    today = datetime.now().date()
    slots: list[str] = []
    for offset in days:
        day = today + timedelta(days=offset)
        for moment in times:
            slots.append(f"{day:%m-%d} {moment}")
    return slots


def list_doctors() -> list[dict]:
    return [
        {**doctor, "slots": _build_slots(doctor["days"], doctor["times"])}
        for doctor in DOCTORS
    ]


def get_doctor(doctor_id: str) -> dict | None:
    for doctor in list_doctors():
        if doctor["id"] == doctor_id:
            return doctor
    return None
