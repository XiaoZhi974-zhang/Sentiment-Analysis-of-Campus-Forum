# -*- coding: utf-8 -*-
"""树洞「最新」列表刷新（解决后台内容不更新，且窗口绝不出现在界面前）。

机制（2026-12-02 实验结论）：
  小程序列表只在页面加载/onShow 时拉新，窗口放在后台时列表是一次性快照，
  「退出再进入」才会重取。等效最小动作 = 切「新回」tab 再切回「最新」
  → 触发数据重取（实测两页首帖内容不同、新帖出现在顶部）。

  同时实测发现两条硬约束：
  1) 窗口被完全遮挡（压底/被全屏窗盖住）后 Chromium 停止绘制，PrintWindow
     一直返回旧帧——「点完 tab 再截屏」会截到冻结画面。因此拉新点击与
     截屏解析必须全程处于「透明置顶」期间完成（绘制才活着）。
  2) 本窗口（D3D 直渲染、无 Chrome_RenderWidgetHostHWND）滚轮/拖拽/方向键
     通道全部失效；但新帖永远出现在「最新」列表顶部，首屏即最新，不依赖翻页。

点击通道（全部实测）：
  - PostMessage/SendMessage 鼠标消息、WM_POINTER、WM_APPCOMMAND、UIA、
    WM_MOUSEWHEEL/拖拽/方向键 → 均无效
  - 真实鼠标（SetCursorPos + mouse_event）点击有效，但要求落点不被遮挡
  - 普通 HWND_TOP 抬不动被全屏窗盖住的树洞；HWND_TOPMOST 能抬上去
  → 方案：WS_EX_LAYERED + alpha=1（1/255 肉眼不可见；注意 alpha=0 会吞点击）
    不激活、不抢焦点）+ WS_EX_TRANSPARENT（平时点击穿透，不挡用户操作）
    + TOPMOST 抬窗 → 真实点击/截屏/解析 → 退出还原：
    先压 z 序（NOTOPMOST→BOTTOM）→ 恢复透明度 → 还原样式 → 光标/焦点归位。
    任何瞬间都不存在「可见且置顶」的缝隙；窗口全程用户不可见、绝不抢前台。

坐标：进程声明 DPI 感知后统一物理像素；图像→屏幕映射以 D3D 子窗 rect 为原点。
"""

from __future__ import annotations

import asyncio
import ctypes
import ctypes.wintypes as wt
import os
import time
from typing import List, Optional, Tuple

from PIL import Image, ImageChops, ImageStat

from ui_scraper import capture, find_window, normalize, ocr

user32 = ctypes.windll.user32

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PER_MONITOR_AWARE
except Exception:
    pass

_p = ctypes.c_void_p
user32.SetWindowPos.argtypes = [_p, _p, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, ctypes.c_uint]
user32.SetWindowPos.restype = ctypes.c_bool
user32.GetWindowLongW.argtypes = [_p, ctypes.c_int]
user32.SetWindowLongW.argtypes = [_p, ctypes.c_int, ctypes.c_long]
user32.SetLayeredWindowAttributes.argtypes = [_p, ctypes.c_uint, ctypes.c_byte, ctypes.c_uint]
user32.GetForegroundWindow.restype = _p
user32.IsWindow.argtypes = [_p]
user32.IsWindow.restype = ctypes.c_bool
user32.SetForegroundWindow.argtypes = [_p]
user32.GetTopWindow.restype = _p
user32.GetWindow.restype = _p
user32.GetWindow.argtypes = [_p, ctypes.c_uint]
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.IsIconic.argtypes = [_p]
user32.ShowWindow.argtypes = [_p, ctypes.c_int]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
user32.WindowFromPoint.restype = _p

HWND_TOP, HWND_TOPMOST, HWND_NOTOPMOST, HWND_BOTTOM = 0, -1, -2, 1
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x0001, 0x0002, 0x0010
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TRANSPARENT = 0x00000020
LWA_ALPHA = 0x2
SW_RESTORE = 9
GW_HWNDNEXT = 2


# ---------------------------------------------------------- OCR 词框

async def _ocr_words_async(path: str) -> List[Tuple[str, float, float, float, float]]:
    from winsdk.windows.media.ocr import OcrEngine
    from winsdk.windows.globalization import Language
    from winsdk.windows.graphics.imaging import BitmapDecoder, BitmapPixelFormat
    from winsdk.windows.storage import StorageFile, FileAccessMode

    engine = (OcrEngine.try_create_from_language(Language("zh-Hans"))
              or OcrEngine.try_create_from_user_profile_languages())
    if engine is None:
        raise RuntimeError("系统 OCR 引擎不可用")
    file = await StorageFile.get_file_from_path_async(os.path.abspath(path))
    stream = await file.open_async(FileAccessMode.READ)
    decoder = await BitmapDecoder.create_async(stream)
    bitmap = await decoder.get_software_bitmap_async(BitmapPixelFormat.BGRA8, 0)
    result = await engine.recognize_async(bitmap)
    words = []
    for line in result.lines:
        for w in line.words:
            r = w.bounding_rect
            words.append((w.text, r.x, r.y, r.width, r.height))
    return words


def ocr_words(path: str) -> List[Tuple[str, float, float, float, float]]:
    # 复用 ui_scraper 的进程级常驻循环，避免反复 asyncio.run 导致 WinRT 原生崩溃
    from ui_scraper import _ensure_ocr_loop
    loop = _ensure_ocr_loop()
    future = asyncio.run_coroutine_threadsafe(_ocr_words_async(path), loop)
    return future.result(timeout=90)


def find_text_center(words, target: str):
    """定位 target 的中心（支持单字 OCR 分词：同行拼接后找子串）。"""
    for text, x, y, w, h in words:
        if target in text.replace(" ", ""):
            return x + w / 2, y + h / 2
    rows = {}
    for text, x, y, w, h in words:
        rows.setdefault(round(y / 10), []).append((x, y, w, h, text))
    for items in rows.values():
        items.sort()
        concat = ""
        spans = []
        for x, y, w, h, text in items:
            spans.append((len(concat), len(concat) + len(text), x, y, w, h))
            concat += text.replace(" ", "")
        idx = concat.find(target)
        if idx < 0:
            continue
        end = idx + len(target)
        hit = [s for s in spans if s[0] < end and s[1] > idx]
        if not hit:
            continue
        x0 = min(s[2] for s in hit)
        x1 = max(s[2] + s[4] for s in hit)
        y0 = min(s[3] for s in hit)
        y1 = max(s[3] + s[5] for s in hit)
        return (x0 + x1) / 2, (y0 + y1) / 2
    return None


# ---------------------------------------------------------- 窗口/点击

def d3d_rect(hwnd: int) -> Tuple[int, Tuple[int, int, int, int]]:
    """返回 (子窗hwnd, (l,t,r,b))，优先 Intermediate D3D Window。"""
    buf = (_p * 32)()

    @ctypes.WINFUNCTYPE(ctypes.c_bool, _p, wt.LPARAM)
    def proc(h, _):
        buf[proc.i] = h
        proc.i += 1
        return True
    proc.i = 0
    user32.EnumChildWindows(hwnd, proc, 0)
    for i in range(proc.i):
        if not buf[i]:
            continue
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(buf[i], cls, 64)
        if "D3D" in cls.value:
            r = wt.RECT()
            user32.GetWindowRect(buf[i], ctypes.byref(r))
            return buf[i], (r.left, r.top, r.right, r.bottom)
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return hwnd, (r.left, r.top, r.right, r.bottom)


def _zpos(hwnd: int) -> int:
    """hwnd 在桌面 Z 序中的位置（0=最顶）。找不到返回 10**6。"""
    h = user32.GetTopWindow(0)
    z = 0
    while h and z < 2000:
        if h == hwnd:
            return z
        h = user32.GetWindow(h, GW_HWNDNEXT)
        z += 1
    return 10 ** 6


def _force_not_top(hwnd: int) -> None:
    """取消置顶并压到窗口栈底部（无论之前是否 TOPMOST 都安全）。"""
    user32.SetWindowPos(hwnd, _p(HWND_NOTOPMOST), 0, 0, 0, 0,
                        SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
    user32.SetWindowPos(hwnd, _p(HWND_BOTTOM), 0, 0, 0, 0,
                        SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)


def frame_diff(path_a: str, path_b: str, crop_top: float = 0.3) -> float:
    """两张截屏的平均像素差（RGB 均值），用于诊断参考。

    crop_top：忽略顶部比例区域（热门话题轮播会自动转场，全图 diff 会假阳性）。
    注意：内容 diff 不能作为点击生效的判据——「新回」和「最新」两页可能
    内容完全相同（帖子少时），生效判据请用 tab_state()。
    """
    try:
        a = Image.open(path_a).convert("RGB")
        b = Image.open(path_b).convert("RGB")
    except OSError:
        return 999.0
    if a.size != b.size:
        return 999.0
    if crop_top > 0:
        h = a.size[1]
        box = (0, int(h * crop_top), a.size[0], h)
        a = a.crop(box)
        b = b.crop(box)
    return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3.0


def tab_state(path: str, anchor_y: Optional[float] = None) -> str:
    """检测 tab 蓝色下划线当前在哪个 tab 下，返回 '最新' / '新回' / '?'。

    这是「点击是否真的切了 tab」的可靠判据（不受两页内容相同影响）。
    下划线是选中 tab 文字下方的蓝色细线（实测 3~4px 高、几十像素宽）。
    以 tab 文字为锚点（anchor_y），只扫描文字下方 4~44px 的窄带——
    热门话题卡片的蓝色图标在上方区域，宽范围扫描会被淹没误判。
    """
    try:
        im = Image.open(path).convert("RGB")
    except OSError:
        return "?"
    w, h = im.size
    arr = im.load()
    if anchor_y is None:
        y0, y1 = int(h * 0.34), int(h * 0.40)  # 兜底：tab 常见位置
    else:
        y0, y1 = int(anchor_y + 4), int(anchor_y + 44)

    def blue_score(x0f, x1f):
        n = 0
        for y in range(max(0, y0), min(h, y1)):
            for x in range(int(w * x0f), int(w * x1f)):
                r, g, b = arr[x, y]
                if b > 120 and b - r > 40 and b - g > 20:
                    n += 1
        return n

    s_new = blue_score(0.04, 0.18)   # 「最新」（实测下划线在 9~15% 屏宽）
    s_xh = blue_score(0.35, 0.55)   # 「新回」（实测下划线在 40~47% 屏宽）
    if s_new > 20 and s_new > s_xh * 2:
        return "最新"
    if s_xh > 20 and s_xh > s_new * 2:
        return "新回"
    return "?"


def _heal_style(hwnd: int) -> None:
    """清掉残留的 LAYERED/NOACTIVATE/TRANSPARENT 样式位。

    强杀/中断可能把守卫样式留在窗口上：WS_EX_TRANSPARENT 残留会让真实
    点击直接穿透到下层窗口（表现为「点击永远不生效」）；LAYERED+alpha=0
    残留会让窗口不可见。每次进入守卫前先自愈。
    """
    ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    clean = ex & ~(WS_EX_LAYERED | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT)
    if clean != ex:
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, clean)


def heal_window(hwnd: int) -> None:
    """爬虫启动自愈：清样式残留 + 恢复完全不透明。

    爬虫被强杀时守卫样式可能留在树洞窗口上（点击穿透/隐形/不激活），
    导致用户后续无法点击小程序。启动时调用，残留随下一次拉起自动清除。
    """
    _heal_style(hwnd)
    user32.SetLayeredWindowAttributes(hwnd, 0, 255, LWA_ALPHA)


class _InvisibleGuard:
    """透明置顶执行期：全程不可见、不抢焦点、默认点击穿透。

    防「树洞跑到界面前面」三重保险：
      1. WS_EX_NOACTIVATE：真实点击不激活窗口——Windows 不因点击把它抬到
         前台，微信端也不会因激活事件二次置顶；
      2. alpha=1（1/255 不透明度）肉眼不可见：抬顶期间用户看不到窗口；
      3. 还原顺序「先压 z 序、后恢复透明度」：不存在既可见又置顶的瞬间；
         退出 0.6s 后复查，被延时重抬就再压回去。
    防「截屏冻结」：绘制只在非遮挡时进行，因此抓取/解析必须在守卫内完成。

    可重入：外层守卫负责抬窗/还原，内层只引用（ensure_home_latest 等
    可与爬虫主循环嵌套，整个回合共享一次抬窗）。
    进入时自动残留自愈：强杀/中断留下的 LAYERED/TRANSPARENT 等样式先清掉。

    ⚠ alpha 必须是 1 而不是 0（2026-12-02 决定性实验，tab 下划线状态判定：
    无透明✅ / alpha=0❌ / alpha=1✅）：alpha=0 的分层窗口会吞掉真实鼠标
    点击（点了没反应、无任何报错，是「拉新不生效」的真正根因）；
    alpha=1（1/255 不透明度）肉眼完全不可见，点击正常命中。
    """

    _active: Optional["_InvisibleGuard"] = None

    def __init__(self, hwnd: int):
        self.hwnd = hwnd
        self.ex: Optional[int] = None
        self._nested = False
        self.prev_fg = user32.GetForegroundWindow()
        self.cur = wt.POINT()
        user32.GetCursorPos(ctypes.byref(self.cur))

    def __enter__(self):
        active = _InvisibleGuard._active
        if active is not None and active.hwnd == self.hwnd:
            self._nested = True
            return active
        hwnd = self.hwnd
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)  # 极少发生：最小化时需先还原
            time.sleep(0.8)
        _heal_style(hwnd)  # 先清残留样式，保证 self.ex 是干净值
        self.ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        new_ex = ((self.ex or 0) | WS_EX_LAYERED | WS_EX_NOACTIVATE
                  | WS_EX_TRANSPARENT)   # 透明期间默认点击穿透，不挡用户
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_ex)
        # alpha=1（不能用 0：全透明分层窗会吞掉真实点击）；1/255 肉眼不可见
        user32.SetLayeredWindowAttributes(hwnd, 0, 1, LWA_ALPHA)
        time.sleep(0.15)
        user32.SetWindowPos(hwnd, _p(HWND_TOPMOST), 0, 0, 0, 0,
                            SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
        # 等 Chromium 恢复绘制（被遮挡时绘制挂起，抬顶后有短暂延迟）
        time.sleep(0.45)
        _InvisibleGuard._active = self
        return self

    def __exit__(self, *exc):
        if self._nested:
            return False
        hwnd = self.hwnd
        _InvisibleGuard._active = None
        # ① 先压 z 序（此刻仍 alpha=1 不可见）
        _force_not_top(hwnd)
        # ② 再恢复透明度（窗口已在底部，恢复可见也不闪现）
        user32.SetLayeredWindowAttributes(hwnd, 0, 255, LWA_ALPHA)
        # ③ 最后还原扩展样式（去掉 LAYERED/NOACTIVATE/TRANSPARENT）
        if self.ex is not None:
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, self.ex)
        # ④ 光标归位
        user32.SetCursorPos(self.cur.x, self.cur.y)
        # ⑤ 焦点保险（NOACTIVATE 下理论上不会被抢，双保险）
        if (self.prev_fg and self.prev_fg != hwnd
                and user32.IsWindow(self.prev_fg)):
            if user32.GetForegroundWindow() != self.prev_fg:
                user32.SetForegroundWindow(self.prev_fg)
        # ⑥ 延时复查：微信等宿主可能在点击后异步二次置顶，0.6s 后再压一次
        time.sleep(0.6)
        if _zpos(hwnd) < _zpos(self.prev_fg or 0) and self.prev_fg != hwnd:
            _force_not_top(hwnd)
        return False

    # --- 点击穿透开关（真实点击前需要关掉 TRANSPARENT 才能命中）---

    def _set_click_through(self, enabled: bool) -> None:
        ex = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
        if enabled:
            user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, ex | WS_EX_TRANSPARENT)
        else:
            user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, ex & ~WS_EX_TRANSPARENT)


def real_click(x: int, y: int, wait: float = 1.2) -> None:
    """真实鼠标点击；若存在活动守卫，点击瞬间关掉穿透、点完恢复。"""
    guard = _InvisibleGuard._active
    if guard is not None:
        guard._set_click_through(False)
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.12)
    user32.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.05)
    user32.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(wait)
    if guard is not None:
        guard._set_click_through(True)


def img_to_screen(hwnd: int, path: str, ix: float, iy: float) -> Tuple[float, float]:
    _, rect = d3d_rect(hwnd)
    im = Image.open(path)
    sx = rect[0] + ix * (rect[2] - rect[0]) / im.size[0]
    sy = rect[1] + iy * (rect[3] - rect[1]) / im.size[1]
    return sx, sy


def snap_ocr(hwnd: int, tag: str) -> str:
    path = snap_path(tag)
    capture(hwnd, path)
    return ocr(path)


def snap_path(tag: str) -> str:
    """临时截图路径：放在爬虫目录 tmp/ 下（系统 TEMP 在部分环境不可写）。"""
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tmp")
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, f"shudong_refresh_{tag}.png")


# ---------------------------------------------------------- 页面导航

def _page_kind(text: str) -> str:
    head = normalize(text)[:500]
    if "详情" in head:
        return "detail"
    if "今日" in head and "本周" in head:
        return "hot"          # 校友圈热榜
    if "匹配" in head and "会员" in head:
        return "match"
    if "最新" in head and "新回" in head:
        return "home"
    return "unknown"


def click_back(hwnd: int) -> bool:
    """点迷你程序左上返回箭头（暗像素质心，跳过左缘暗边框）。全程不可见。"""
    path = snap_path("back")
    capture(hwnd, path)
    im = Image.open(path).convert("L")
    arr = im.load()
    w, h = im.size
    x0, x1 = 20, max(40, int(w * 0.16))
    y0, y1 = int(h * 0.03), int(h * 0.10)
    sx = sy = n = 0
    for y in range(y0, y1):
        for x in range(x0, x1):
            if arr[x, y] < 128:
                sx += x
                sy += y
                n += 1
    ix, iy = (sx / n, sy / n) if n >= 8 else (43.0, 70.0)
    scr = img_to_screen(hwnd, path, ix, iy)
    with _InvisibleGuard(hwnd):
        real_click(scr[0], scr[1], wait=1.6)
    time.sleep(0.5)
    return True


def ensure_home_latest(hwnd: int, max_back: int = 3) -> bool:
    """确保停在「中财树洞-最新」主页；不在则逐级返回（全程不可见点击）。

    注意：home 判定依赖「最新/新回」tab 行出现在 OCR 首屏——列表向下滚动后
    tab 行滚出视野会被误判。只适用于已知在子页面/列表顶部的场景
    （如 refresh 前置校验）；列表滚动位置不定时不要用（会误点返回箭头）。
    """
    for _ in range(max_back + 1):
        text = snap_ocr(hwnd, "nav")
        if _page_kind(text) == "home":
            return True
        click_back(hwnd)
    text = snap_ocr(hwnd, "nav2")
    return _page_kind(text) == "home"


def refresh_latest(hwnd: int, log=print) -> bool:
    """切「新回」→「最新」触发列表数据重取，并校验点击真的生效。

    全程透明置顶（alpha=1 + NOACTIVATE + 穿透）：绘制活着、截屏是新帧，
    用户不可见、绝不抢前台/焦点。

    生效判据：tab 蓝色下划线位置（tab_state）——点「新回」后应停在「新回」、
    点「最新」后应停在「最新」，且过程至少发生一次下划线移动。内容像素差
    不能做判据（两页内容可能恰好相同）。失败自动重试一轮。
    """
    with _InvisibleGuard(hwnd):
        if not ensure_home_latest(hwnd):
            log("[refresh] 无法回到「最新」主页，跳过刷新")
            return False

        for attempt in (1, 2):
            path0 = snap_path("rf0")
            capture(hwnd, path0)
            words = ocr_words(path0)
            c_new = find_text_center(words, "新回")
            c_old = find_text_center(words, "最新")
            if not c_new or not c_old:
                log("[refresh] 未找到「新回/最新」tab")
                time.sleep(0.8)
                continue
            s0 = tab_state(path0, c_new[1])

            sx_new, sy_new = img_to_screen(hwnd, path0, c_new[0], c_new[1])
            sx_old, sy_old = img_to_screen(hwnd, path0, c_old[0], c_old[1])

            real_click(sx_new, sy_new, wait=1.6)
            path1 = snap_path("rf1")
            capture(hwnd, path1)
            # 切到「新回」后页面布局会变（热门话题区块高度不同），
            # 重新定位「新回」（作下划线扫描锚点）与「最新」（作点击目标）。
            words1 = ocr_words(path1)
            c_new1 = find_text_center(words1, "新回")
            c_old1 = find_text_center(words1, "最新")
            s1 = tab_state(path1, c_new1[1] if c_new1 else None)
            if c_old1:
                sx_old, sy_old = img_to_screen(hwnd, path1, c_old1[0], c_old1[1])

            real_click(sx_old, sy_old, wait=2.5)   # 这一下触发列表重取
            path2 = snap_path("rf2")
            capture(hwnd, path2)
            words2 = ocr_words(path2)
            c_new2 = find_text_center(words2, "新回")
            s2 = tab_state(path2, c_new2[1] if c_new2 else None)
            if s2 == "?":
                # 页面可能还在切换渲染（tab 栏空白），多等再截一次
                time.sleep(1.2)
                capture(hwnd, path2)
                words2 = ocr_words(path2)
                c_new2 = find_text_center(words2, "新回")
                s2 = tab_state(path2, c_new2[1] if c_new2 else None)

            moved = (s1 != s0) or (s2 != s1)
            if s2 == "最新" and moved:
                log(f"[refresh] 拉新生效（tab: {s0}→{s1}→{s2}）")
                return True
            log(f"[refresh] 第{attempt}次未确认生效（tab: {s0}→{s1}→{s2}）")

    log("[refresh] 重试后仍未确认拉新生效")
    return False
