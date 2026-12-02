# -*- coding: utf-8 -*-
"""树洞 OCR 帖子解析回归（防止作者头 OCR 读歪导致漏帖）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend" / "crawlers" / "shudong_ui_crawler"))
import ui_scraper as s  # noqa: E402

# 用例1：真实 OCR——含读歪的头（禾《0」'子．J VVCHXLII）+ 顶部无头帖（巡视组）
TEXT1 = """中 财 树 洞
6 》 巡 视 组 能 不 能 来 查 查 中 财 jwc ？
最 新
新 回 我 发
禾 《 0 」 ' 子 ． J VVCHXLII
不 是 哥 们 ， 图 书 馆 昨 天 不 收 坐 垫 ，
的 坐 垫 拿 了
67 次 围 观
某 同 学 APAkqKZR
0
互 挂 呗 ， 觉 得 别 人 把 骨 头 吐 桌 上 e ）
着 口 水 的 骨 头 吐 盘 子 里 别 人 就 不 e ）
带 有 上 一 个 人 病 毒 的 盘 子
0
0
0"""

# 用例2：标准干净文本（回归，不能破坏原行为）
TEXT2 = """某同学LQvpcpFN
今天在图书馆学到闭馆，收获满满
12次围观
某同学AB12cd34
有没有人一起拼车去机场啊
3次围观"""

# 用例3：正文行尾英文单词不能被误判为帖子头
TEXT3 = """某同学XYZ12345
我觉得这个project真的很离谱
5次围观
另一行内容ending with englishword"""

r1 = s.parse_posts(TEXT1)
assert len(r1) == 3, "用例1应3条，得%d：%s" % (len(r1), r1)
assert any("巡视组" in p["content"] for p in r1), "无头帖丢失: %s" % r1
assert any("不是哥们" in p["content"] for p in r1), "歪头帖丢失: %s" % r1
assert any("互挂" in p["content"] for p in r1), "标准帖丢失: %s" % r1
assert r1[1]["views"] == 67, "围观数应67，得%s" % r1[1]["views"]
assert r1[1]["author"] == "VVCHXLII", "歪头作者应VVCHXLII，得%s" % r1[1]["author"]
assert "中财树洞" not in r1[0]["content"], "App标题混入正文: %s" % r1[0]

r2 = s.parse_posts(TEXT2)
assert len(r2) == 2, "用例2应2条，得%d" % len(r2)
assert r2[0]["author"] == "LQvpcpFN" and r2[0]["views"] == 12
assert r2[1]["author"] == "AB12cd34" and r2[1]["views"] == 3

r3 = s.parse_posts(TEXT3)
assert len(r3) == 1, "用例3应1条，得%d：%s" % (len(r3), r3)
assert r3[0]["author"] == "XYZ12345"
assert "project" in r3[0]["content"]

print("ALL PARSE TESTS PASS")
