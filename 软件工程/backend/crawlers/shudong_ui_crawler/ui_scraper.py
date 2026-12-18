# -*- coding: utf-8 -*-
"""中财树洞 · 客户端 UI 自动化爬虫（不走接口的"自动爬"）。

原理：像真人一样"看屏幕"——截取树洞小程序窗口画面 → 系统 OCR 提取文字
      → 解析出帖子 → 滚轮消息翻页。全程不构造任何 HTTP 请求、不碰登录态，
      流量特征与真人浏览完全一致，无封号风险。

窗口定位：微信 PC 端树洞小程序（窗口标题含"树洞/云上校友圈"，Chromium 内核）。
要求：抓取期间微信树洞小程序窗口保持打开（可以在网页后面，不必一直在前台）。

技术要点：
  - 截屏优先 PrintWindow（后台截取目标窗口，不抢焦点），失败自动重试。
  - 翻页用 WM_MOUSEWHEEL 纯后台直投窗口（不抢焦点、不改 z 序，实测可靠）。
  - OCR 用 Windows.Media.Ocr（winsdk），中文识别。
  - 全程不调用 SetForegroundWindow，树洞窗口始终留在其它应用后面。
"""

from __future__ import annotations

import asyncio
import ctypes
import hashlib
import os
import random
import re
import struct
import threading
import time
from typing import List, Optional, Tuple

import ctypes.wintypes as wt

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32

# 句柄原型：不设的话 ctypes 默认按 c_int 传参，64 位句柄会被截断
# （表现为 SelectObject 等偶发 "int too long to convert"）。
_p = ctypes.c_void_p
user32.GetDC.restype = _p
user32.GetDC.argtypes = [_p]
user32.ReleaseDC.argtypes = [_p, _p]
user32.PrintWindow.argtypes = [_p, _p, ctypes.c_uint]
gdi32.CreateCompatibleDC.restype = _p
gdi32.CreateCompatibleDC.argtypes = [_p]
gdi32.CreateCompatibleBitmap.restype = _p
gdi32.CreateCompatibleBitmap.argtypes = [_p, ctypes.c_int, ctypes.c_int]
gdi32.SelectObject.restype = _p
gdi32.SelectObject.argtypes = [_p, _p]
gdi32.DeleteObject.argtypes = [_p]
gdi32.DeleteDC.argtypes = [_p]
gdi32.GetDIBits.argtypes = [_p, _p, ctypes.c_uint, ctypes.c_uint,
                             _p, ctypes.c_void_p, ctypes.c_uint]

# 窗口标题关键词（微信树洞小程序 = "云上校友圈"容器）
WINDOW_KEYWORDS = ("树洞", "云上校友圈")

CJK = r"一-鿿　-〿＀-￯"


# ============================================================
# 窗口
# ============================================================

def find_window(keywords: Tuple[str, ...] = WINDOW_KEYWORDS) -> Optional[Tuple[int, str]]:
    """找树洞小程序窗口，返回 (hwnd, title) 或 None。"""
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def proc(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n:
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            title = buf.value
            if any(k in title for k in keywords):
                found.append((hwnd, title))
        return True

    user32.EnumWindows(proc, 0)
    return found[0] if found else None


# ============================================================
# 截屏
# ============================================================

def _save_bmp(path: str, width: int, height: int, pixel: bytes) -> None:
    bmi = struct.pack("<IiiHHIIiiII", 40, width, -height, 1, 32, 0,
                      width * height * 4, 0, 0, 0, 0)
    hdr = struct.pack("<2sIHHI", b"BM", 14 + 40 + len(pixel), 0, 0, 14 + 40)
    with open(path, "wb") as f:
        f.write(hdr + bmi + pixel)


def _is_blank(pixel: bytes) -> bool:
    """判断位图是否几乎全黑/全白（PrintWindow 对某些窗口会返回空内容）。"""
    step = max(4, len(pixel) // 5000 * 4)
    sampled = pixel[::step]
    uniq = set(sampled[i:i + 3] for i in range(0, len(sampled) - 3, 3))
    return len(uniq) <= 3


def capture_window_background(hwnd: int, out_path: str) -> bool:
    """PrintWindow 后台截取目标窗口（不抢焦点）。失败返回 False。"""
    rect = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    w, h = rect.right - rect.left, rect.bottom - rect.top
    if w <= 0 or h <= 0:
        return False

    hdc_win = user32.GetDC(hwnd)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_win)
    hbmp = gdi32.CreateCompatibleBitmap(hdc_win, w, h)
    gdi32.SelectObject(hdc_mem, hbmp)

    PW_RENDERFULLCONTENT = 2
    ok = user32.PrintWindow(hwnd, hdc_mem, PW_RENDERFULLCONTENT)

    bmi = struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, w * h * 4, 0, 0, 0, 0)
    bmi_buf = ctypes.create_string_buffer(bmi)
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(hdc_mem, hbmp, 0, h, buf, bmi_buf, 0)

    gdi32.DeleteObject(hbmp)
    gdi32.DeleteDC(hdc_mem)
    user32.ReleaseDC(hwnd, hdc_win)

    if not ok or _is_blank(buf.raw):
        return False
    _save_bmp(out_path, w, h, buf.raw)
    return True


def capture_screen_foreground(hwnd: int, out_path: str) -> bool:
    """调试专用回退：激活窗口后全屏 BitBlt（会抢焦点，仅 --foreground 显式开启时使用）。"""
    user32.ShowWindow(hwnd, 9)
    user32.SetForegroundWindow(hwnd)
    kernel32.Sleep(500)

    w = user32.GetSystemMetrics(0)
    h = user32.GetSystemMetrics(1)
    hdc_screen = user32.GetDC(0)
    hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)
    hbmp = gdi32.CreateCompatibleBitmap(hdc_screen, w, h)
    gdi32.SelectObject(hdc_mem, hbmp)
    gdi32.BitBlt(hdc_mem, 0, 0, w, h, hdc_screen, 0, 0, 0x00CC0020)

    bmi = struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, w * h * 4, 0, 0, 0, 0)
    bmi_buf = ctypes.create_string_buffer(bmi)
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(hdc_mem, hbmp, 0, h, buf, bmi_buf, 0)

    gdi32.DeleteObject(hbmp)
    gdi32.DeleteDC(hdc_mem)
    user32.ReleaseDC(0, hdc_screen)

    _save_bmp(out_path, w, h, buf.raw)
    return True


def capture(hwnd: int, out_path: str, background: bool = True) -> str:
    """截取树洞窗口，返回实际使用的模式 'background'|'foreground'。

    默认只走后台 PrintWindow（绝不抢焦点）；偶发空帧自动重试一次。
    仅当 background=False（--foreground 调试参数）才允许前台回退。
    后台连续失败时抛异常跳过本轮，而不是悄悄把窗口拉到前台。
    """
    if capture_window_background(hwnd, out_path):
        return "background"
    time.sleep(0.4)  # 合成表面偶发未就绪，稍候重试
    if capture_window_background(hwnd, out_path):
        return "background"
    if not background:
        capture_screen_foreground(hwnd, out_path)
        return "foreground"
    raise RuntimeError(
        "后台截屏连续失败（PrintWindow 返回空）。"
        "请确认树洞窗口已打开且未最小化；调试可加 --foreground"
    )


# ============================================================
# OCR
# ============================================================

async def _ocr_lines_async(path: str) -> List[dict]:
    """OCR 一次，返回带坐标的行：[{text, x0, y0, x1, y1}]（像素坐标）。

    与旧 _ocr_async 同一次识别，文本内容完全一致（line.text 逐行拼接），
    解析行为不变；额外带上行包围盒供卡片裁剪。
    """
    from winsdk.windows.media.ocr import OcrEngine
    from winsdk.windows.globalization import Language
    from winsdk.windows.graphics.imaging import BitmapDecoder, BitmapPixelFormat
    from winsdk.windows.storage import StorageFile, FileAccessMode

    engine = (OcrEngine.try_create_from_language(Language("zh-Hans"))
              or OcrEngine.try_create_from_user_profile_languages())
    if engine is None:
        raise RuntimeError("系统 OCR 引擎不可用，请在 Windows 设置中安装中文语言包")
    file = await StorageFile.get_file_from_path_async(os.path.abspath(path))
    stream = await file.open_async(FileAccessMode.READ)
    decoder = await BitmapDecoder.create_async(stream)
    bitmap = await decoder.get_software_bitmap_async(BitmapPixelFormat.BGRA8, 0)
    result = await engine.recognize_async(bitmap)
    lines: List[dict] = []
    for line in result.lines:
        words = [(w.text, w.bounding_rect.x, w.bounding_rect.y,
                  w.bounding_rect.width, w.bounding_rect.height)
                 for w in line.words]
        if not words:
            continue
        lines.append({
            "text": line.text,
            "x0": min(t[1] for t in words),
            "y0": min(t[2] for t in words),
            "x1": max(t[1] + t[3] for t in words),
            "y1": max(t[2] + t[4] for t in words),
        })
    return lines


# WinRT/winsdk 对「每次调用都 asyncio.run 新建-销毁事件循环」非常脆弱，
# 反复建拆会偶发原生崩溃（进程直接消失、无 Python 回溯）。
# 改为进程级常驻循环：一条后台线程 run_forever，OCR 调用经
# run_coroutine_threadsafe 提交，循环与 WinRT 公寓全程存活。
_ocr_loop: Optional[asyncio.AbstractEventLoop] = None
_ocr_loop_lock = threading.Lock()


def _ensure_ocr_loop() -> asyncio.AbstractEventLoop:
    global _ocr_loop
    with _ocr_loop_lock:
        if _ocr_loop is None or _ocr_loop.is_closed():
            _ocr_loop = asyncio.new_event_loop()
            threading.Thread(target=_ocr_loop.run_forever, daemon=True).start()
        return _ocr_loop


def ocr_lines(path: str) -> List[dict]:
    """同步 OCR，返回带坐标的行列表（进程级常驻循环）。"""
    loop = _ensure_ocr_loop()
    future = asyncio.run_coroutine_threadsafe(_ocr_lines_async(path), loop)
    return future.result(timeout=90)


def ocr(path: str) -> str:
    """同步 OCR，仅返回文本（与历史行为完全一致：逐行 line.text 拼接）。"""
    return "\n".join(ln["text"] for ln in ocr_lines(path))


# ============================================================
# 文本归一 + 帖子解析
# ============================================================

def normalize(text: str) -> str:
    """去掉 OCR 特有的字间空格。"""
    text = re.sub(fr"(?<=[{CJK}])[ \t]+(?=[{CJK}A-Za-z0-9])", "", text)
    text = re.sub(fr"(?<=[A-Za-z0-9])[ \t]+(?=[{CJK}])", "", text)
    return text


# 帖子以 "某同学+代号" 开头；"次围观" 在卡片底部，窗口截屏时常被截断 → 作可选。
# 匿名帖作者显示为「某美眉同学XXXX」（美眉=匿名标记），一并识别。
RE_HEAD = re.compile(r"某(?:美眉)?同(?:学)?\s*(?P<author>[A-Za-z0-9'、．.]{2,16})")
# OCR 经常把 "某同学 XXXX" 读成乱码前缀+代号（如「禾《0」'子．J VVCHXLII」），
# 以「行尾 6~12 位代号」兜底识别帖子头（要求行内中文很少，避免正文行尾英文误判）
RE_AUTHOR_CODE = re.compile(r"(?P<author>[A-Za-z0-9]{6,12})\s*$")
# 匿名帖头行：没有「某同学+代号」，只有「匿名」+ 右侧时间戳（刚刚/N分钟前/日期等）。
# 此前不被识别为帖子边界 → 匿名帖整卡被并进上一张帖的截图区域（截屏混入其它帖子），
# 正文也带「匿 名」前缀混进邻帖。行尾只放行时间词/非汉字噪声（⋮ 等），
# 「匿名举报了他」这类正文行不会误判成头行。
RE_ANON_HEAD = re.compile(
    r"^\s*(匿\s*名)\s*(?:"
    r"刚刚|昨天|前天|\d+\s*分钟前|\d+\s*小时前|\d+\s*天前|"
    r"\d{1,2}[-/月:.：]\d{1,2}(?:\s*\d{1,2}:\d{2})?"
    r")?\s*[^一-鿿A-Za-z]{0,6}\s*$"
)
# 围观数 OCR 常见变体：次围观 / 次闱观 / 次雨观 / 次闱呗 / 次雨呗 / 次闱规
RE_VIEWS = re.compile(r"(?P<views>\d+)\s*次(?:围观|[闱雨][观呗规])")
# 模糊版：OCR 常把数字读成字母（8→H/B、0→O、1→l/I、9→g、5→S），
# 数字不可靠但「N次围观」位置可靠——用于正文清洗与帖子边界拆分。
RE_VIEWS_FUZZY = re.compile(r"[\dOoIlSBHgs]{1,4}\s*次(?:围观|[闱雨][观呗规])")
# 忽略大小写：OCR 常把「寻找灵魂cp」读成「寻找灵魂CP」，大小写敏感的
# 过滤会漏掉，导致热门话题条目被并进帖子内容。
# 一〉/〉 是热门话题卡片右侧箭头（>）的 OCR 结果，也一并过滤。
RE_NOISE = re.compile(
    r"(最新|新回|我发|我回|我赞|热门话题|蹲蹲|置顶|全文|"
    r"\d+\s*[条项]讨论|刚\s*刚|刚刚|分配对象|霸王餐|课表查询|选课评价|"
    r"寻找灵魂cp|每天薅羊毛|每天薅年|上课提醒|精准选课|精准选讲|选课评f|"
    r"别藏着掖着|快说说你的看法|一〉|〉)",
    re.IGNORECASE,
)
RE_JUNK_LINE = re.compile(r'^[\d\s@凸蹲赞评论只间转分享收藏·|>\-—_()[\]】〔〕“”"\'。．]*$')
RE_CARD_PREFIX = re.compile(r"^\d+[》《]")   # 卡片装饰序号「6》」「9《」

# 底部导航栏「首页 搜索 发帖 消息 我的」OCR 常并进正文/占满整行 → 过滤
RE_NAV_ONLY = re.compile(r"^[首页搜索发帖消息我的\s]{2,}$")
# 只在行首/行尾剥离 ≥2 个导航词的连跑，避免误伤正文中的「首页搜索」等词组
RE_NAV_EDGE = re.compile(
    r"^(?:[ \t]*(?:首页|搜索|发帖|消息|我的)){2,}[ \t]*"
    r"|[ \t]*(?:[ \t]*(?:首页|搜索|发帖|消息|我的)){2,}$"
)
# 行首时间戳前缀「1天前 」「12小时前 」
RE_TIME_PREFIX = re.compile(r"^\d{1,3}\s*(?:天|小时|分钟|周|月|年)\s*前\s*")


def _cjk_count(s: str) -> int:
    return len(re.findall(fr"[{CJK}]", s))


def _han_count(s: str) -> int:
    """只数汉字（不含中文标点），用于判断行内是否有正文级中文量。"""
    return len(re.findall(r"[一-鿿]", s))


def _body_from_seg(seg: str) -> tuple[str, Optional[int]]:
    """片段（头之后到下一头之前）→ (正文, 围观数)。"""
    views = None
    mv = RE_VIEWS.search(seg)
    if mv:
        views = int(mv.group("views"))
    keep = []
    for ln in seg.splitlines():
        if ln.strip() == "中财树洞":   # 小程序 App 标题行
            continue
        ln = RE_VIEWS_FUZZY.sub(" ", ln)  # 先洗模糊变体（含严格版能匹配的）
        ln = RE_VIEWS.sub(" ", ln)
        ln = RE_NOISE.sub(" ", ln)
        ln = RE_CARD_PREFIX.sub("", ln)
        ln = RE_TIME_PREFIX.sub("", ln)
        ln = re.sub(r"[ \t]+", " ", ln).strip(" ·|>凸@")
        if not ln or RE_JUNK_LINE.match(ln):
            continue
        if RE_NAV_ONLY.match(ln):
            continue
        ln = RE_NAV_EDGE.sub("", ln).strip()
        if not ln or RE_JUNK_LINE.match(ln):
            continue
        if len(re.findall(fr"[{CJK}]|[A-Za-z]", ln)) < 2:
            continue
        keep.append(ln)
    return " ".join(keep).strip(), views


# ============================================================
# 帖子发布时间提取（OCR 文本中的相对时间 → 近似绝对时间）
# ============================================================

# 卡片上的时间样式（OCR 会把「：」读成「：」或全角、字间留空格）：
#   「刚刚」「N 分钟前」「N 小时前」「N 天前」「昨天 23：40」「12-08 14:05」
RE_TIME_YDAY = re.compile(r"昨\s*天\s*(\d{1,2})\s*[:：]\s*(\d{1,2})(?!\d)")
RE_TIME_MINS = re.compile(r"(\d{1,3})\s*分钟\s*前")
RE_TIME_HOURS = re.compile(r"(\d{1,3})\s*小时\s*前")
RE_TIME_DAYS = re.compile(r"(\d{1,3})\s*天\s*前")
RE_TIME_JUST = re.compile(r"刚刚")
RE_TIME_DATE = re.compile(
    r"(\d{1,2})\s*[-/月]\s*(\d{1,2})\s*日?\s*(?:(\d{1,2})\s*[:：]\s*(\d{1,2})(?!\d))?"
)
_TIME_PATTERNS = (
    (RE_TIME_DATE, "date"),
    (RE_TIME_YDAY, "yday"),
    (RE_TIME_DAYS, "days"),
    (RE_TIME_HOURS, "hours"),
    (RE_TIME_MINS, "mins"),
    (RE_TIME_JUST, "just"),
)


def extract_published_at(text: str):
    """从 OCR 片段提取发布时间，返回 (ISO 字符串或 '', 匹配区间或 None)。

    相对时间按当前时刻折算成近似绝对时间（本地时区，无偏移后缀，
    与狐友 published_at 格式一致：2026-12-01T12:25:07）。
    提取失败返回 ('', None)。
    """
    from datetime import datetime, timedelta

    now = datetime.now()
    best = None  # (start, end, iso)
    for regex, kind in _TIME_PATTERNS:
        m = regex.search(text)
        if not m:
            continue
        iso = None
        try:
            if kind == "just":
                iso = now.replace(second=0, microsecond=0)
            elif kind == "mins":
                iso = now - timedelta(minutes=int(m.group(1)))
            elif kind == "hours":
                iso = now - timedelta(hours=int(m.group(1)))
            elif kind == "days":
                iso = now - timedelta(days=int(m.group(1)))
            elif kind == "yday":
                hm = now.replace(hour=int(m.group(1)), minute=int(m.group(2)),
                                 second=0, microsecond=0) - timedelta(days=1)
                iso = hm
            elif kind == "date":
                month, day = int(m.group(1)), int(m.group(2))
                if m.group(3):
                    iso = now.replace(month=month, day=day, hour=int(m.group(3)),
                                      minute=int(m.group(4)), second=0, microsecond=0)
                else:
                    iso = now.replace(month=month, day=day, hour=0, minute=0,
                                      second=0, microsecond=0)
        except ValueError:
            continue
        if iso is None:
            continue
        if best is None or m.start() < best[0]:
            best = (m.start(), m.end(), iso.strftime("%Y-%m-%dT%H:%M:%S"))
    if best is None:
        return "", None
    return best[2], best


def _head_at_line(line: str) -> tuple[str, int] | None:
    """识别帖子头行，返回 (author, 头在行内的结束位置)。"""
    m = RE_HEAD.search(line)
    if m:
        return m.group("author"), m.end()
    m = RE_ANON_HEAD.match(re.sub(r"\s+", "", line))
    if m:
        # 结束位置按原文算（「匿 名」中间可能有 OCR 空格），供切正文用
        m2 = re.match(r"\s*匿\s*名", line)
        return "匿名", (m2.end() if m2 else len(line))
    m = RE_AUTHOR_CODE.search(line)
    if m and _han_count(line) <= 4:   # 只数汉字：OCR 乱码标点不算正文
        return m.group("author"), m.end()
    # 置顶帖边界：置顶帖卡片没有「某同学+代号」作者行（作者常显示为
    # 「lz」等短代号或无作者行），只有「置顶」徽标。以徽标行作为帖子边界，
    # 防止置顶帖内容被并入上一篇帖子（parse_posts 与卡片裁剪共用此判定）。
    compact = re.sub(r"\s+", "", line)
    if compact.startswith("置顶") and len(compact) <= 8:
        return "同学", 0
    return None


def parse_posts(text: str) -> List[dict]:
    """从 OCR 文本解析帖子，返回 [{author, content, views}]。

    帖子边界识别三级兜底：
    1. 「某同学+代号」标准头；
    2. OCR 读歪的头（行尾 6~12 位代号、行内中文很少）；
    3. 首个头之前的无头块（顶部帖子作者行被截断/读丢时仍能收进来）。
    围观数有则取、没有就置 None。
    """
    text = normalize(text)
    lines = text.splitlines()

    # 定位 tab 栏（最新/新回/我发/我回/我赞）：tab 以上是标题、推荐大图帖
    # 与热门话题卡片（不属于最新列表，跳过）；tab 以下才是最新列表，
    # 其中的帖子即使作者行漏识别，也要按围观数边界拆出来。
    TAB_WORDS = {"最新", "新回", "我发", "我回", "我赞"}
    tab_line = None
    for i, ln in enumerate(lines):
        compact = re.sub(r"\s+", "", ln)
        if compact in TAB_WORDS and len(compact) <= 6:
            tab_line = i
            break

    heads: list[tuple[int, str, int]] = []  # (行号, author, 头结束列)
    for i, ln in enumerate(lines):
        if tab_line is not None and i <= tab_line:
            continue  # tab 栏及其以上（标题/推荐帖/热门话题）不参与解析
        hit = _head_at_line(ln)
        if hit:
            heads.append((i, hit[0], hit[1]))
            continue
        # 置顶帖边界：置顶帖卡片没有「某同学+代号」作者行（作者常显示为
        # 「lz」等短代号或无作者行），只有「置顶」徽标。以徽标行作为
        # 帖子边界，防止置顶帖内容被并入上一篇帖子。
        compact = re.sub(r"\s+", "", ln)
        if compact.startswith("置顶") and len(compact) <= 8:
            heads.append((i, "同学", 0))

    posts: List[dict] = []

    def _make_posts(seg: str, author: str) -> List[dict]:
        """一段 OCR 文本 → 帖子列表（含发布时间提取与围观数边界拆分）。

        置顶帖没有可识别的作者行，其徽标又常被 OCR 读成乱码（如「» 、L」），
        内容会被并进上一篇帖子。以「N次围观」行为界：段内第一个围观数
        之后若还有实质内容，说明段内混入了下一篇帖子，就地拆开——
        前半归当前作者（无围观数时围观记 None），后半归「同学」。
        """
        views_hits = list(RE_VIEWS_FUZZY.finditer(seg))
        split_at = None
        if views_hits:
            first = views_hits[0]
            tail = seg[first.end():]
            if len(re.findall(r"[一-鿿A-Za-z]", tail)) >= 2:
                split_at = first

        parts = []
        if split_at is not None:
            seg_a = seg[: split_at.start()]
            seg_b = seg[split_at.end():]
            # 只有一段围观数时，它属于后半（置顶帖）；两段以上则前半
            # 也保留自己的围观数（用严格正则取值，模糊匹配只作边界）
            views_a = None
            if len(views_hits) >= 2:
                mv = RE_VIEWS.search(seg_a)
                views_a = int(mv.group("views")) if mv else None
            parts.append((seg_a, author, views_a))
            parts.append((seg_b, "同学", None))
        else:
            parts.append((seg, author, None))

        out = []
        for part, part_author, part_views in parts:
            published_at, span = extract_published_at(part)
            if span is not None:
                part = part[: span[0]] + " " + part[span[1]:]
            body, views = _body_from_seg(part)
            if part_views is not None:
                views = part_views
            if len(body) < 2:
                continue
            out.append({"author": part_author, "content": body, "views": views,
                        "published_at": published_at})
        return out

    # tab 栏以下、第一个作者行之前的帖子（作者行漏识别的情况）：
    # 作为「同学」段落解析，由围观数边界拆分成独立帖子。
    if tab_line is not None:
        pre_end = heads[0][0] if heads else len(lines)
        for post in _make_posts("\n".join(lines[tab_line + 1:pre_end]), "同学"):
            if _han_count(post["content"]) >= 8:
                posts.append(post)

    for idx, (line_i, author, hend) in enumerate(heads):
        seg_lines = [lines[line_i][hend:]]
        end_i = heads[idx + 1][0] if idx + 1 < len(heads) else len(lines)
        seg_lines.extend(lines[line_i + 1:end_i])
        posts.extend(_make_posts("\n".join(seg_lines), author))
    return posts


# ============================================================
# 滚动
# ============================================================

# PostMessageW 显式签名（wparam/lparam 按无符号指针宽度传，避免有符号截断）
user32.PostMessageW.argtypes = [wt.HWND, ctypes.c_uint, ctypes.c_size_t, ctypes.c_size_t]
user32.PostMessageW.restype = ctypes.c_bool


def scroll(hwnd: int, delta: int = -120, steps: int = 1) -> None:
    """纯后台翻页滚动（不抢焦点、不改窗口 z 序）。

    WM_MOUSEWHEEL 直投树洞窗口即可被 D3D 小程序表面正常处理，
    下翻/回顶均可靠，前台窗口全程不受影响。
    （早期"后台消息会被吞、必须借前台"的结论是误判：单格滚动
    像素变化过小测不出；多格对照实验证实后台直投完全有效。）
    """
    WM_MOUSEWHEEL = 0x020A
    rect = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    cx = (rect.left + rect.right) // 2
    cy = (rect.top + rect.bottom) // 2
    lparam = (cy << 16) | (cx & 0xFFFF)   # 屏幕坐标
    wparam = (delta & 0xFFFF) << 16       # HIWORD = 有符号滚轮增量
    for _ in range(steps):
        user32.PostMessageW(hwnd, WM_MOUSEWHEEL, wparam, lparam)
        time.sleep(0.25)


# ============================================================
# 单屏抓取门面
# ============================================================

def scrape_screen(hwnd: int, tmp_shot: str, background: bool = True) -> Tuple[List[dict], str]:
    """截一屏 → OCR → 解析。返回 (posts, capture_mode)。"""
    mode = capture(hwnd, tmp_shot, background=background)
    text = ocr(tmp_shot)
    return parse_posts(text), mode


def make_external_id(author: str, content: str) -> str:
    """帖子去重 id（作者代号 + 正文前缀的 MD5，跨屏重复自动丢弃）。"""
    return "ui:" + hashlib.md5((author + content[:40]).encode("utf-8")).hexdigest()
