# -*- coding: utf-8 -*-
"""中财树洞 · UI 自动化定时爬虫入口（探针协议版）。

按 JSON Lines 输出事件到 stdout，供 backend/service/probe_manager.py 消费，
与 网络测试模块/probe/probe.py 的事件协议完全一致：

  {"type": "post", "source": "shudong_ui", "external_id": "ui:ab12...",
   "author": "JGXmu1ZY", "title": "...", "content": "...", "url": "",
   "published_at": ""}
  {"type": "status", "source": "shudong_ui", "status": "ok", "http": 200,
   "items": 3, "new": 2, "latency_ms": 8200, "ts": "..."}
  {"type": "error", "source": "shudong_ui", "message": "...", "retry_in": 40.0, "ts": "..."}

特点：
  - 不走接口：截屏 + 系统 OCR + 滚轮翻页，零 HTTP 请求、零登录态，无封号风险
  - 增量抓取：已抓帖子 id 落盘记忆，重复运行只发新帖
  - 需要微信 PC 端树洞小程序窗口保持打开（可以在网页后面）

用法（一般由 ProbeManager 自动拉起，也可手动调试）：
  python crawl_shudong_ui.py --source shudong_ui --interval 60
  python crawl_shudong_ui.py --source shudong_ui --interval 60 --once --pages 3
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import random
import re
import sys
import time
from difflib import SequenceMatcher
from pathlib import Path

from ui_scraper import (
    _head_at_line,
    capture,
    extract_published_at,
    find_window,
    make_external_id,
    ocr_lines,
    parse_posts,
    scroll,
)
from ui_refresh import (
    _InvisibleGuard,
    _page_kind,
    click_back,
    ensure_home_latest,
    heal_window,
    img_to_screen,
    real_click,
    refresh_latest,
    snap_path,
)

from PIL import Image

STATE_DIR = Path(__file__).resolve().parents[2] / "data" / "crawler_state"
STATE_FILE = STATE_DIR / "shudong_ui_seen_ids.json"
# 近期正文指纹（OCR 噪声模糊去重用）：同一条帖子识别文字略有差异不重复入库
RECENT_FILE = STATE_DIR / "shudong_ui_recent_texts.json"
# 帖子卡片截图目录：界面「查看原帖」弹窗展示（和树洞里看到的一模一样）
CARD_DIR = Path(__file__).resolve().parents[2] / "data" / "card_shots"


def card_filename(external_id: str) -> str:
    """external_id → 卡片文件名。Windows 文件名不允许冒号（会被当成 NTFS
    备用数据流，静默写坏），统一把 ui: 前缀的冒号换成下划线。"""
    return (external_id or "").replace(":", "_") + ".png"


def emit(event: dict) -> None:
    print(json.dumps(event, ensure_ascii=False), flush=True)


def log(message: str) -> None:
    print(f"[shudong_ui] {time.strftime('%H:%M:%S')} {message}", file=sys.stderr, flush=True)


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def load_seen() -> list:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def save_seen(seen: list) -> None:
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(seen[-2000:], ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        log(f"状态保存失败: {exc}")


# ============================================================
# OCR 噪声模糊去重：同一条帖子每次识别文字略有差异 → 不重复入库
# ============================================================

_RE_VIEWS_SUFFIX = re.compile(r"[（(]\s*\d+\s*次围观\s*[)）]")
# 裸围观数后缀（含 OCR 变体：次闱观/次雨观/次闱呗/次闱规），去重指纹里一并剔除，
# 否则同一帖子两轮 OCR 的「N次围观 / M次雨观」差异会漏过去重
_RE_VIEWS_BARE = re.compile(r"\s*\d*\s*次[围闱雨][观呗规]\s*$")


def norm_for_dup(content: str) -> str:
    """去重指纹：去围观数后缀/空白标点，仅留汉字字母数字，取前 160 字。"""
    s = _RE_VIEWS_SUFFIX.sub("", content or "")
    s = _RE_VIEWS_BARE.sub("", s)
    return re.sub(r"[^\w一-鿿]+", "", s, flags=re.U).lower()[:160]


def load_recent() -> list:
    try:
        return json.loads(RECENT_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def save_recent(recent: list) -> None:
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        # 窗口加大：树洞列表翻页会把老帖重新带回屏幕，
        # 记忆过短会让同一帖子在窗口滚动后以 OCR 变体重复入库
        RECENT_FILE.write_text(json.dumps(recent[-3000:], ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        log(f"状态保存失败: {exc}")


# 图片帖 OCR 乱码特征字：偏旁部首独立成字 + 生僻字（持续补充实测样本）。
# 正常文字帖几乎不会密集出现；图片帖（课表/成绩截图等）的 OCR 结果则
# 密集出现。规则：≥3 个不同乱码字，或 2 个乱码字间距很近 → 整条丢弃；
# 否则乱码前有 ≥6 个汉字的干净正文 → 截断保留（真帖 + 相邻图片卡片噪声）。
OCR_GARBAGE_CHARS = set(
    "匚凵匕丿丶亻氵厶夂夊冼谘庶莊皓岫懊悍夻鮝粼嵝镔伽櫧巫圭忑鬲廴辶冖宀亠爫癶弋彡犭忄扌讠纟钅礻衤"
    "刂牝闩朔陌彰廿蜘罒麿乚灬"
)


def trim_garbage(body: str):
    """图片帖 OCR 乱码处理，返回 (处理后的正文, 是否应丢弃)。"""
    hits = [(i, ch) for i, ch in enumerate(body) if ch in OCR_GARBAGE_CHARS]
    if not hits:
        # 过短碎片丢弃：折行残留（如「照啊」）、纯符号、置顶徽标乱码
        # （「» 、L」）。汉字 <4 且字母数字 <8 的正文不可能是完整帖子。
        han = len(re.findall(r"[一-鿿]", body))
        alnum = len(re.findall(r"[A-Za-z0-9]", body))
        if han < 4 and alnum < 8:
            return None, True
        return body, False
    distinct = {ch for _, ch in hits}
    dense = len(hits) >= 2 and (hits[-1][0] - hits[0][0]) < 15
    if len(distinct) >= 3 or (len(distinct) == 2 and dense):
        return None, True  # 密集乱码：整条丢弃（不记 seen，变体不再重复入库）
    prefix = body[: hits[0][0]]
    if len(re.findall(r"[一-鿿]", prefix)) >= 6:
        return prefix.strip(" ·|>凸@．,，。、"), False
    return None, True


def _strip_noise_prefix(body: str) -> str:
    """剥离句首碎片前缀：前一帖折行尾巴误贴到本句首（如「啦，」）。

    只剥「单汉字+标点」或纯标点前缀，且剥除后剩余正文仍有 ≥4 汉字——
    「救命，我的饭卡丢了」这类二字感叹开头不受影响。
    循环剥离（最多 3 次），连续多个碎片也能清干净。
    """
    for _ in range(3):
        m = re.match(r"^([一-鿿][，,。．.！？!?]|[，,。．.！？!?]+)\s*", body)
        if not m:
            break
        rest = body[m.end():]
        if len(re.findall(r"[一-鿿]", rest)) < 4:
            break
        body = rest
    return body


def _strip_noise_suffix(body: str) -> str:
    """剥离句尾碎片后缀：后一帖开头误贴到本句尾（如「…qq号 啦，」）。

    只剥「1~3 汉字+逗号」结尾的碎片（正常帖几乎不会以汉字+逗号收尾），
    且剥除后剩余正文仍有 ≥4 汉字。
    """
    for _ in range(3):
        m = re.search(r"[一-鿿]{1,3}[，,]\s*$", body)
        if not m:
            break
        rest = body[: m.start()].rstrip()
        if len(re.findall(r"[一-鿿]", rest)) < 4:
            break
        body = rest
    return body


def _strip_known_suffix(body: str, recent: list) -> str:
    """缝合拆分：正文里若包含近期已入库帖子的内容（作者行漏识别导致
    两帖缝在一起），在边界处截断，只保留前半新帖部分。

    例：「雪宝…欢迎大家来拍 gyj老师的回归分析咋学」中「gyj老师的
    回归分析咋学」是已知帖 → 截断为「雪宝…欢迎大家来拍」。
    截断后的帖子会走详情补全拿到完整正文，不受影响。
    """
    loose = re.sub(r"[^\w一-鿿]+", "", body, flags=re.U)
    for entry in recent:
        text = entry[1] or ""
        if len(text) < 8:
            continue
        idx = loose.find(text)
        if idx <= 0:
            continue
        prefix = loose[:idx]
        if len(re.findall(r"[一-鿿]", prefix)) < 4:
            continue
        cut = int(len(body) * idx / max(1, len(loose)))
        return body[:cut].rstrip(" ·|>凸@．,，。、…")
    return body


def is_near_dup(recent: list, author: str, content: str) -> bool:
    """与近期帖比对：正文高度相似（或互含）→ 判为 OCR 噪声重复。

    同作者相似度 ≥0.8 即判重；作者代号被 OCR 读歪时放宽为任意作者 ≥0.9。
    顶部被截断帖常多出/少掉开头的「的」「了」等单字，比较时允许
    一方去掉首字再比（去重更稳，避免「的各类考试…」重复入库）。
    """
    key = norm_for_dup(content)
    if len(key) < 4:
        return False
    key_variants = {key}
    if len(key) > 4:
        key_variants.add(key[1:])
    for entry in recent:
        if not entry:
            continue
        text = entry[1] or ""
        if not text:
            continue
        same_author = entry[0] == author
        text_variants = {text}
        if len(text) > 4:
            text_variants.add(text[1:])
        for t in text_variants:
            for k in key_variants:
                short, long_ = (t, k) if len(t) <= len(k) else (k, t)
                if same_author and len(short) >= 10 and short in long_:
                    return True  # 截断/多识别出的子串
                if abs(len(t) - len(k)) > max(8, int(0.35 * max(len(t), len(k)))):
                    continue
                ratio = SequenceMatcher(None, t, k).ratio()
                if ratio >= (0.8 if same_author else 0.9):
                    return True
    return False


def _round_sleep(started: float, interval: float) -> float:
    """按轮询间隔对齐节拍：扣除本轮已耗时，确保「拉新+抓取」每隔 interval 秒执行一次。

    本轮耗时超过 interval 时只留 1 秒空隙，避免空转占满 CPU。
    """
    remaining = interval - (time.time() - started)
    return max(1.0, remaining)


# 用户空闲多久（秒）才允许做「切新回→最新」真实点击拉新与详情页点击。
# 用户正在操作鼠标时只做纯截屏抓取（不碰鼠标、不改窗口样式），
# 避免抢鼠标、避免守卫样式与用户点击互相干扰。
# 可用环境变量 SHUDONG_IDLE_MIN 覆盖（0 = 调试时不设门槛）。
IDLE_REFRESH_MIN = float(os.environ.get("SHUDONG_IDLE_MIN", "0") or 0)


def idle_seconds() -> float:
    """距用户最后一次键鼠输入的时间（秒）。检测失败按空闲处理。"""
    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return (ctypes.windll.kernel32.GetTickCount() - info.dwTime) / 1000.0
    return 999.0


def _save_card_shots(shot_path: str, parsed_items: list, lines: list) -> list:
    """把当前屏帖子卡片从截图裁剪保存，供界面「查看原帖」弹窗展示。

    parsed_items: [(item, external_id, dropped)]，与 parse_posts 输出顺序一致。
    裁剪规则：
      - 顶部被截断的无头帖（作者行不可见）不裁剪：上边界不可靠，
        会混入小程序标题栏/热门话题区；
      - 卡片顶部 = 作者行上方 40px（头像区），底部 = 下一张作者行上方 40px；
      - 最后一张的底部 = 小程序底部导航（首页/搜索/发帖/消息/我的）上方，
        避免把导航栏和空白截进图里；
      - 作者码校验：若头部行与帖子作者对不上（OCR 漏检导致错位），在附近
        ±4 行内寻找匹配，找不到就跳过该帖，宁缺勿错。

    返回已保存的区域列表 [{"eid", "line", "top", "bottom"}]，
    供详情页点击流程使用（line 为作者行在 lines 中的序号）。
    """
    regions: list = []
    non_dropped = [(item, eid) for item, eid, dropped in parsed_items if not dropped]
    if not non_dropped:
        return regions
    try:
        im = Image.open(shot_path)
    except OSError:
        return regions
    height = im.height
    head_idx = [i for i, ln in enumerate(lines) if _head_at_line(ln["text"])]
    pre_head = len(non_dropped) > len(head_idx)
    start = 1 if pre_head else 0

    # 作者码校验 + 附近搜索，得到 (external_id, 头行序号) 的可靠列表。
    # 约束：头行的 y 坐标必须随帖子顺序严格递增（OCR 行序不保证按 y 排序，
    # 必须比 y 而不是行号），违反的匹配丢弃——否则相邻卡片区域倒挂，
    # 产生 20px 碎片图。
    verified: list = []
    prev_y = -1.0
    for k in range(start, len(non_dropped)):
        hi = k - start
        if hi >= len(head_idx):
            break
        eid = non_dropped[k][1]
        author = non_dropped[k][0].get("author") or ""
        found = None
        for di in range(max(0, head_idx[hi] - 4), min(len(lines), head_idx[hi] + 5)):
            if not (lines[di]["y0"] > prev_y):
                continue
            # 「同学」是置顶/无头帖的兜底作者名，头行文本里没有这两个字，
            # 不做文本匹配，取范围内 y 合法的头行即可。
            if not author or author == "同学" or author in lines[di]["text"].replace(" ", ""):
                found = di
                break
        if found is not None:
            verified.append((eid, found, author))
            prev_y = lines[found]["y0"]
    if not verified:
        return regions

    # 底部导航位置（最后一张卡片的下边界）
    nav_chars = set("首页搜索发帖消息我的")
    nav_y = None
    for ln in lines:
        t = ln["text"].replace(" ", "")
        if len(t) >= 2 and set(t) <= nav_chars:
            nav_y = ln["y0"] if nav_y is None else min(nav_y, ln["y0"])
    last_bottom = int(nav_y - 12) if nav_y else height

    try:
        CARD_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        return regions
    MARGIN = 40
    # 列表卡片被「全文」截断，正常卡高有限；区域高过此值多半是漏配的邻帖头
    # 把下一张整卡圈了进来（宁缺勿错，截到正常卡高）。
    MAX_REGION_H = 620
    head_ys = sorted(lines[i]["y0"] for i in head_idx)
    for n, (eid, hpos, author) in enumerate(verified):
        top = max(0, int(lines[hpos]["y0"] - MARGIN))
        if n + 1 < len(verified):
            bottom = int(lines[verified[n + 1][1]]["y0"] - MARGIN)
        else:
            bottom = last_bottom
        # 防御性收底：区域内若出现其它已识别头行（错位漏配的邻帖头），
        # 以最上面一个为界截断，防止邻帖整卡混进本帖截图。
        my_y = lines[hpos]["y0"]
        for hy in head_ys:
            if my_y + 25 < hy < bottom - 12:
                bottom = int(hy - 30)
                break
        if bottom - top > MAX_REGION_H:
            bottom = top + MAX_REGION_H
        # 正常单卡 ≥150px；碎片（重复头行误切、贴边截断）宁缺勿错直接跳过
        if bottom - top < 110:
            continue
        bottom = min(height, bottom)
        # 该帖在列表中是否被「全文」截断（详情页点击的候选条件之一）
        seg_end = verified[n + 1][1] if n + 1 < len(verified) else len(lines)
        truncated = any(
            "全文" in (lines[i]["text"] or "").replace(" ", "")
            for i in range(hpos + 1, min(seg_end, len(lines)))
        )
        regions.append({
            "eid": eid, "line": hpos, "top": top, "bottom": bottom,
            "truncated": truncated,
            "author": author,
        })
        try:
            crop = im.crop((0, top, im.width, bottom))
            crop.save(CARD_DIR / card_filename(eid))
        except OSError as exc:
            log(f"卡片截图保存失败 {eid}: {exc}")
    return regions


def _scrape_round(hwnd: int, tmp_shot: str, args: argparse.Namespace, seen: set, recent: list,
                  do_detail: bool = True):
    """滚动 + 截屏解析一轮，返回 (识别条数, 新帖列表)。

    do_detail=True 时每屏解析后立刻点进该屏帖子详情（截详情页存图、补全正文）——
    必须在翻页前做：点击坐标以当前屏截屏为基准，翻页后坐标就失效了。
    每轮详情点击总数由 --detail-limit 控制（budget 跨屏共享）。
    """
    # 尽力回列表顶部：上一轮翻页+详情往返会把列表留在深处，只滚 2 格
    # 不够回顶（会越滚越深、最后每屏相同）。16 格 ≈ 1900px，超过一轮
    # 下滚总量（2 页 × 3~5 格）；已在顶部时多滚无副作用。
    scroll(hwnd, 120, 16)
    time.sleep(0.5)

    fetched = 0
    fresh_items: list = []
    budget = {"left": max(0, int(getattr(args, "detail_limit", 3)))}
    prev_first = None
    for page in range(1, args.pages + 1):
        mode = capture(hwnd, tmp_shot, background=not args.foreground)
        lines = ocr_lines(tmp_shot)
        text = "\n".join(ln["text"] for ln in lines)
        parsed = parse_posts(text)
        # 滚动失效自检：翻页后首帖与上一页相同 = 没滚动，提前结束
        first = parsed[0]["content"][:60] if parsed else None
        if page > 1 and first and first == prev_first:
            log(f"第 {page} 屏与上一屏相同（滚动无效），停止翻页")
            break
        prev_first = first
        fetched += len(parsed)

        # 先算好每条的去重 id（乱码丢弃的不参与卡片保存）
        parsed_items = []
        for item in parsed:
            body, drop = trim_garbage(item["content"])
            if drop or not body or len(body) < 2:
                parsed_items.append((item, "", True))
                continue
            # 句首/句尾碎片剥离（前帖折行尾巴如「啦，」误贴）
            body = _strip_noise_prefix(body)
            body = _strip_noise_suffix(body)
            # 缝合拆分：正文含已知帖内容时在边界截断
            body = _strip_known_suffix(body, recent)
            if len(body) < 2:
                parsed_items.append((item, "", True))
                continue
            item["content"] = body  # 后续 fresh_items/卡片区域用截断后的正文
            parsed_items.append((item, make_external_id(item["author"], body), False))

        # 卡片截图：所有可见帖都存图（老帖也能看图），按解析顺序对应头行
        page_regions = _save_card_shots(tmp_shot, parsed_items, lines)

        for item, external_id, dropped in parsed_items:
            if dropped:
                continue  # 图片帖 OCR 乱码：不记 seen，下轮重试（变体不再重复入库）
            if external_id in seen:
                continue
            seen.add(external_id)
            body = item["content"]
            if is_near_dup(recent, item["author"], body):
                continue  # OCR 噪声重复：同一帖子识别文字略有差异
            recent.append([item["author"], norm_for_dup(body)])
            # 「匿名」是完整署名（树洞原样显示），其余代号补「某同学」前缀
            author = item["author"] if item["author"] == "匿名" else f"某同学{item['author']}"
            fresh_items.append({
                "external_id": external_id,
                "author": author,
                "title": body[:32] + ("…" if len(body) > 32 else ""),
                "content": body + (f"（{item['views']}次围观）" if item["views"] else ""),
                "url": "",
                "published_at": item.get("published_at") or "",
                "raw_item": item,  # 详情补全用：作者码等原始信息
            })
        log(f"第 {page} 屏 [{mode}]：识别 {len(parsed)} 条，新 {len(fresh_items)} 条")

        # 点进帖子详情：抓完整正文 + 存「点进去后的详情页」截图（覆盖列表卡片图）。
        # 透明置顶守卫由 run() 统一持有；用户忙碌轮（do_detail=False）不点击。
        if do_detail and page_regions:
            _detail_round(hwnd, tmp_shot, args, page_regions, fresh_items, seen, budget)

        if page < args.pages:
            scroll(hwnd, -120, random.randint(3, 5))
            time.sleep(random.uniform(2.0, 3.5))
    return fetched, fresh_items


def _save_detail_card(shot_path: str, lines: list, eid: str) -> None:
    """详情页截图裁剪保存为卡片图：去掉顶部「详情」标题栏与底部输入栏。"""
    try:
        im = Image.open(shot_path)
    except OSError:
        return
    top = 0
    for ln in lines:
        t = (ln["text"] or "").replace(" ", "")
        if len(t) >= 2 and t != "详情":
            top = max(0, int(ln["y0"] - 15))
            break
    bottom = max(top + 20, im.height - 40)
    try:
        im.crop((0, top, im.width, bottom)).save(CARD_DIR / card_filename(eid))
    except OSError as exc:
        log(f"详情截图保存失败 {eid}: {exc}")


# 详情补全冷却（秒）：同一帖子点进详情的间隔，避免每轮重复点击。
# 成功补全后 30 分钟不再点；失败/跳过 5 分钟后重试（提高覆盖成功率）。
# 新帖与「全文」截断帖不受冷却限制。
DETAIL_COOLDOWN_SEC = 1800.0
DETAIL_RETRY_SEC = 300.0
_detail_cooldown: dict = {}


def _detail_due(eid: str) -> bool:
    return time.time() - _detail_cooldown.get(eid, 0.0) >= DETAIL_COOLDOWN_SEC


def _author_near(a: str, b: str) -> bool:
    """作者码近似比较：OCR 在列表/详情两次识别常把相似字符读混
    （O/0、I/1、l/1 等），完全相等才通过会导致补全全部被跳过。"""
    if a == b:
        return True
    if len(a) != len(b):
        return False
    diffs = sum(1 for x, y in zip(a, b) if x != y)
    return diffs <= 1


def _return_from_detail(hwnd: int) -> None:
    """从详情页返回列表：确认还在详情页才点返回箭头，最多重试 2 次。

    不用 ensure_home_latest：列表向下滚动后「最新/新回」tab 不在 OCR 首屏，
    home 判定会误判、连续点返回箭头有退出小程序的风险。
    """
    for _ in range(2):
        shot = snap_path("leave")
        capture(hwnd, shot, background=True)
        lines = ocr_lines(shot)
        if _page_kind("\n".join(ln["text"] for ln in lines)) != "detail":
            return
        click_back(hwnd)
        time.sleep(1.0)


def _detail_round(hwnd: int, tmp_shot: str, args: argparse.Namespace,
                  regions: list, fresh_items: list, seen: set, budget: dict) -> None:
    """点进帖子详情页：抓完整正文 + 存详情截图（覆盖列表卡片图）。

    候选：本轮新帖、被「全文」截断的帖、以及冷却到期的可见帖——
    让当前列表的每条帖子最终都拿到详情全文与详情截图（界面点开
    不再出现「暂无原帖截图」）。budget["left"] 为本轮剩余点击数
    （--detail-limit，跨屏共享）。点击坐标基于 tmp_shot（当前屏），
    必须在翻页前调用。
    仅在全屏守卫（透明置顶）内调用——真实点击期间窗口不可见、不抢焦点。
    已在库的帖子通过 update 事件补全，新帖直接改待发字段。
    """
    limit = int(budget.get("left", 0))
    if limit <= 0 or not regions:
        return
    fresh_by_eid = {fi["external_id"]: fi for fi in fresh_items if not fi.get("_emitted")}
    candidates = []
    for r in regions:
        if r["eid"] in fresh_by_eid or r.get("truncated") or _detail_due(r["eid"]):
            candidates.append(r)
        if len(candidates) >= limit:
            break
    if not candidates:
        return
    budget["left"] = max(0, limit - len(candidates))
    log(f"[detail] 本轮点进 {len(candidates)} 条帖子详情")

    for r in candidates:
        eid = r["eid"]
        _detail_cooldown[eid] = time.time() - DETAIL_COOLDOWN_SEC + DETAIL_RETRY_SEC
        try:
            im = Image.open(tmp_shot)
            ix = im.width // 2
            iy = r["top"] + 30 + (r["bottom"] - r["top"]) // 3
            sx, sy = img_to_screen(hwnd, tmp_shot, ix, iy)
        except OSError:
            continue
        # 每次详情点击单独开守卫（透明置顶几秒即还原），
        # 守卫覆盖点击+详情页截屏（Chromium 抬顶后才恢复绘制）
        with _InvisibleGuard(hwnd):
            real_click(sx, sy, wait=2.5)
            time.sleep(1.2)
            shot2 = snap_path("detail")
            capture(hwnd, shot2, background=not args.foreground)
        d_lines = ocr_lines(shot2)
        d_text = "\n".join(ln["text"] for ln in d_lines)
        kind = _page_kind(d_text)
        if kind != "detail":
            log(f"[detail] 点击未进入详情页（{kind}），跳过 {eid}")
            # 误入其它子页才返回；列表滚动态识别为 unknown，不动它
            if kind in ("hot", "match"):
                click_back(hwnd)
                time.sleep(1.0)
            continue
        d_posts = parse_posts(d_text)
        if not d_posts:
            _return_from_detail(hwnd)
            time.sleep(1.0)
            continue
        # 作者码校验（模糊）：详情页第一帖作者应与点击目标一致，防止
        # 列表在截屏与点击之间被刷新重排后点错相邻帖子、内容张冠李戴。
        # 允许 1 个字符差异（OCR 相似字符 O/0、I/1 等在两次识别中读混）；
        # 目标作者未知（置顶帖/无头帖记作「同学」）时不校验。
        d_author = d_posts[0].get("author") or ""
        want = r.get("author") or ""
        if d_author != "同学" and want and want != "同学" and not _author_near(d_author, want):
            log(f"[detail] 详情作者 {d_author!r} 与目标 {want!r} 不符，跳过 {eid[:14]}")
            _return_from_detail(hwnd)
            time.sleep(1.0)
            continue
        body, drop = trim_garbage(d_posts[0]["content"])
        if drop or not body or len(body) < 2:
            _return_from_detail(hwnd)
            time.sleep(1.0)
            continue
        body = body.strip()
        title = body[:32] + ("…" if len(body) > 32 else "")
        published = d_posts[0].get("published_at") or extract_published_at(d_text)[0]
        _save_detail_card(shot2, d_lines, eid)
        if eid in fresh_by_eid:
            fi = fresh_by_eid[eid]
            fi["title"] = title
            fi["content"] = body
            if published:
                fi["published_at"] = published
            _detail_cooldown[eid] = time.time()  # 成功 → 完整冷却
            log(f"[detail] 新帖补全 {eid[:14]}: {body[:26]}")
        elif eid in seen:
            emit({
                "type": "update",
                "external_id": eid,
                "fields": {
                    "title": title,
                    "content": body,
                    "published_at": published or None,
                },
            })
            _detail_cooldown[eid] = time.time()  # 成功 → 完整冷却
            log(f"[detail] 旧帖补全 {eid[:14]}: {body[:26]}")
        # 返回列表（确认在详情页才点左上返回箭头，全程不可见）
        _return_from_detail(hwnd)
        time.sleep(1.0)


def run(args: argparse.Namespace) -> None:
    seen = set(load_seen())
    recent = load_recent()
    failures = 0
    tmp_shot = snap_path("probe_shot")
    healed = False
    if args.refresh:
        log(f"轮询间隔 {args.interval}s：每轮先拉新（新回→最新），再抓 {args.pages} 屏；"
            f"用户空闲时点进帖子详情存截图（每轮 ≤{args.detail_limit} 条）")
    else:
        log(f"轮询间隔 {args.interval}s：拉新已关闭，每轮抓 {args.pages} 屏（按当前列表内容）；"
            f"用户空闲时点进帖子详情存截图（每轮 ≤{args.detail_limit} 条）")

    while True:
        started = time.time()
        try:
            found = find_window()
            if not found:
                raise RuntimeError(
                    "未找到树洞小程序窗口。请在微信 PC 端打开中财树洞小程序"
                    "（窗口标题含'树洞'或'云上校友圈'），窗口保持打开即可。"
                )
            hwnd, title = found
            if not healed:
                # 启动自愈：上次被强杀残留的透明/穿透/不激活样式先清掉，
                # 否则用户点不进小程序窗口
                try:
                    heal_window(hwnd)
                    healed = True
                except Exception as exc:  # noqa: BLE001 - 自愈失败不阻塞抓取
                    log(f"窗口样式自愈失败: {exc}")

            fetched = 0
            fresh_items = []
            if idle_seconds() >= IDLE_REFRESH_MIN:
                # 用户空闲：允许真实点击（拉新 / 点进详情存截图）。
                # 守卫只覆盖点击瞬间，截屏解析在守卫外——窗口透明置顶
                # 的时间降到最短，用户随时可以正常点击小程序。
                if args.refresh:
                    with _InvisibleGuard(hwnd):
                        # 列表只在页面 onShow 时拉新，后台久放会冻结；
                        # 「切新回→切最新」等效退出重进，触发数据重取。
                        if refresh_latest(hwnd, log=log):
                            log("已触发列表拉新（新回→最新）")
                        else:
                            log("拉新失败，仍按当前列表抓取")
                            if not ensure_home_latest(hwnd):
                                log("未在「最新」主页，跳过本轮抓取")
                                fetched = -1

                if fetched != -1:
                    fetched, fresh_items = _scrape_round(
                        hwnd, tmp_shot, args, seen, recent, do_detail=True
                    )
            else:
                # 用户正在操作鼠标：本轮不点击、不碰窗口样式，
                # 纯后台截屏抓取当前列表内容（不抢鼠标、不干扰用户操作）。
                if args.refresh:
                    log(f"用户空闲 {idle_seconds():.0f}s < {IDLE_REFRESH_MIN:.0f}s，"
                        f"本轮跳过拉新与详情点击，仅抓当前列表")
                fetched, fresh_items = _scrape_round(
                    hwnd, tmp_shot, args, seen, recent, do_detail=False
                )

            if fetched == -1:
                if args.once:
                    break
                time.sleep(_round_sleep(started, args.interval))
                continue

            try:
                os.remove(tmp_shot)
            except OSError:
                pass

            latency_ms = int((time.time() - started) * 1000)
            for item in fresh_items:
                emit({
                    "type": "post",
                    "source": args.source,
                    **{k: item[k] for k in
                       ("external_id", "author", "title", "content", "url", "published_at")},
                })
            emit({
                "type": "status", "source": args.source, "status": "ok", "http": 200,
                "items": fetched, "new": len(fresh_items),
                "latency_ms": latency_ms, "ts": now_iso(),
            })
            failures = 0
            save_seen(list(seen))
            save_recent(recent)
        except Exception as exc:  # noqa: BLE001 - 探针需要兜住所有异常
            failures += 1
            delay = min(args.interval * (2 ** failures), 300)
            emit({
                "type": "error", "source": args.source,
                "message": f"{type(exc).__name__}: {exc}",
                "retry_in": round(delay + random.uniform(0, 1), 1),
                "ts": now_iso(),
            })
            log(f"抓取失败: {exc}")
            if args.once:
                break
            time.sleep(delay + random.uniform(0, 1))
            continue

        if args.once:
            break
        time.sleep(_round_sleep(started, args.interval))


def main() -> None:
    parser = argparse.ArgumentParser(description="中财树洞 UI 自动化定时爬虫（探针协议）")
    parser.add_argument("--source", default="shudong_ui", help="事件来源标识（探针协议字段）")
    parser.add_argument("--interval", type=float, default=60,
                        help="轮询间隔（秒），跟随界面「轮询间隔（秒）」")
    parser.add_argument("--refresh", action="store_true",
                        help="开启「切新回→最新」拉新（模拟点击 tab 触发列表重取）；"
                             "默认关闭，按当前列表内容抓取（不影响详情截图采集）")
    parser.add_argument("--once", action="store_true", help="只抓取一次后退出")
    parser.add_argument("--pages", type=int, default=1, help="每轮抓取屏数（滚动翻页）")
    parser.add_argument("--detail-limit", type=int, default=3,
                        help="每轮点进详情页的帖子数上限（新帖+「全文」截断帖+冷却到期帖，"
                             "跨屏共享）；空闲即采集详情页截图，与 --refresh 无关")
    parser.add_argument("--foreground", action="store_true",
                        help="调试用：后台截屏失败时允许前台全屏回退（会抢焦点）；默认纯后台不抢焦点")
    args = parser.parse_args()
    run(args)


if __name__ == "__main__":
    main()
