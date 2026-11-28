# -*- coding: utf-8 -*-
"""首次启动时写入演示数据，保证前端图表和列表不为空。"""

from __future__ import annotations

from datetime import datetime, timedelta

import db
from services.sentiment import analyze

SEED_POSTS: list[tuple[str, str, int]] = [
    ("图书馆四楼靠窗的位置真的绝了，下午的阳光晒得人想睡觉，但期末周还是得卷。", "匿名同学", 8),
    ("今天高数小测终于及格了，感谢室友昨晚给我讲了三遍泰勒展开。", "大二小李", 26),
    ("食堂新开的麻辣香锅排队二十分钟，味道还行，就是有点咸。", "干饭人", 41),
    ("社团招新面试好紧张，学长学姐问的问题比想象中温柔，希望能过。", "大一新生", 57),
    ("连续三天失眠，一闭眼就是论文和答辩，感觉自己快撑不住了。", "深夜树洞", 73),
    ("校园里那棵银杏黄了，拍照的人比落叶还多，挺可爱的。", "摄影社", 96),
    ("室友最近总是独来独往，问他也不说，有点担心他。", "匿名同学", 118),
    ("考研自习室认识了一个很努力的女生，每天互相打卡，突然觉得没那么孤单。", "备考人", 137),
    ("投了十几份实习简历都没有回音，开始怀疑自己是不是真的不行。", "大三焦虑中", 155),
    ("今天在操场跑了五公里，耳机里放着喜欢的歌，整个人都轻松了。", "夜跑者", 172),
    ("小组作业又是我一个人干活，真的会谢，但也不好意思撕破脸。", "匿名同学", 191),
    ("失恋一个月了，还是会路过那家奶茶店想起他，希望能早点走出来。", "匿名树洞", 214),
    ("拿到了心仪公司的暑期实习 offer，第一时间给爸妈打了电话。", "准实习生", 236),
    ("宿舍楼下有人一直哭，我在阳台看了很久，要不要下去问问？", "住楼上的", 258),
    ("最近总觉得活着没意思，做什么都提不起劲，不知道该怎么办。", "匿名", 276),
    ("期末复习计划又崩了，图书馆坐到闭馆还是没看完一章。", "期末人", 298),
    ("今天被老师当众表扬了，虽然只是一个小作业，但开心了一整天。", "小透明", 317),
    ("和家里打电话又吵架了，他们不理解我为什么不想考公。", "迷茫大三", 335),
    ("学校心理中心可以免费预约，去过一次，老师很温柔，推荐给需要的同学。", "过来人", 352),
    ("其实很多人都和你一样，在深夜怀疑自己，但天亮以后还是会继续走。", "匿名鼓励", 366),
]


def seed_if_empty() -> int:
    if db.count_posts() > 0:
        return 0
    base = datetime.now().astimezone()
    inserted = 0
    for index, (content, author, minutes_ago) in enumerate(SEED_POSTS, start=1):
        created = base - timedelta(minutes=minutes_ago)
        analysis = analyze(content)
        record = db.insert_post(
            {
                "source": "seed",
                "external_id": f"seed-{index}",
                "author": author,
                "title": content if len(content) <= 32 else content[:32] + "…",
                "content": content,
                "url": "",
                "published_at": created.isoformat(timespec="seconds"),
                "created_at": created.isoformat(timespec="seconds"),
                **analysis,
            }
        )
        if record:
            inserted += 1
    return inserted
