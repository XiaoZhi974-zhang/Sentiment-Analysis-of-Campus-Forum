#!/usr/bin/env python3
"""生成《校园论坛爬虫实现指南.docx》——给组内同学的上手与实现讲解文档。

用法：py gen_word_doc.py
"""

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

OUT = "校园论坛爬虫实现指南.docx"

doc = Document()
style = doc.styles["Normal"]
style.font.name = "Calibri"
style.font.size = Pt(10.5)
style.element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")


def set_cn(run, size=None, bold=None):
    run.font.name = "微软雅黑"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold


def title(text):
    p = doc.add_heading(text, level=0)
    for r in p.runs:
        set_cn(r, 22, True)


def h1(text):
    p = doc.add_heading(text, level=1)
    for r in p.runs:
        set_cn(r, 16, True)


def h2(text):
    p = doc.add_heading(text, level=2)
    for r in p.runs:
        set_cn(r, 13, True)


def para(text, bold=False):
    p = doc.add_paragraph()
    r = p.add_run(text)
    set_cn(r, 10.5, bold)
    return p


def bullet(text):
    p = doc.add_paragraph(style="List Bullet")
    r = p.add_run(text)
    set_cn(r, 10.5)
    return p


def code(text):
    for line in text.rstrip("\n").split("\n"):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.left_indent = Inches(0.12)
        run = p.add_run(line if line else " ")
        run.font.name = "Consolas"
        run.font.size = Pt(8.5)
        run.font.color.rgb = RGBColor(0x1F, 0x1F, 0x1F)
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:fill"), "F2F2F2")
        p._p.get_or_add_pPr().append(shd)


def table(headers, rows):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    for i, h in enumerate(headers):
        cell = t.rows[0].cells[i]
        cell.text = ""
        r = cell.paragraphs[0].add_run(h)
        set_cn(r, 9.5, True)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            r = cells[i].paragraphs[0].add_run(str(v))
            set_cn(r, 9.5)
    return t


# ================= 文档正文 =================

title("校园论坛爬虫实现指南")
p = doc.add_paragraph()
r = p.add_run("软件工程大作业 · 数据采集模块 · 组内文档")
set_cn(r, 11, True)
para("本文档面向组内同学：第一部分讲三个爬虫怎么用，第二部分讲实现原理和关键代码，"
     "第三部分是常见问题。代码都在项目目录里，本文档配合代码阅读。")

h1("一、项目概览")

h2("1.1 三个数据源")
table(
    ["数据源", "采集内容", "脚本", "数据库", "已采规模"],
    [
        ["百度贴吧「中央财经大学吧」", "帖子 + 楼层回复（含正文）", "crawl_tieba.py", "data\\tieba.db", "87 帖 / 505 回复"],
        ["北邮人论坛 bbs.byr.cn", "主题帖（标题+作者+时间+正文）", "crawl_bbs.py --site byr", "data\\bbs_byr.db", "56 帖"],
        ["水木社区 newsmth.net", "主题帖（标题+作者+时间+正文）", "crawl_bbs.py --site newsmth", "data\\bbs_newsmth.db", "100 帖"],
    ],
)
para("三个爬虫写入同一套 SQLite 表结构（posts 表存帖子、comments 表存楼层/评论），"
     "后续清洗、分析、可视化代码可以共用。")

h2("1.2 文件清单")
table(
    ["文件", "作用"],
    [
        ["crawl_tieba.py", "贴吧采集主程序（含 --stats 查看概况）"],
        ["crawl_bbs.py", "高校 BBS 采集主程序（北邮人论坛 + 水木社区）"],
        ["probe.py", "调试探针：下载页面 HTML 存到 probe/ 目录，排查解析问题"],
        ["shudong\\storage.py", "SQLite 入库：三张表、去重、字段提取、统计"],
        ["shudong\\sanitize.py", "落盘前删除手机号等身份字段"],
        ["shudong\\winssl.py", "让 requests 信任 Windows 证书库（解决 Charles 代理下 SSL 报错）"],
        ["requirements.txt", "依赖：requests / beautifulsoup4 / lxml"],
    ],
)

h1("二、环境准备")
code(
    "pip install -r requirements.txt\n"
    "# 或（Windows 用 py 启动器）\n"
    "py -m pip install -r requirements.txt"
)
para("要求 Python 3.9+。依赖很少：requests（发请求）、beautifulsoup4 + lxml（解析 HTML）。"
     "解析 RSS 用的是标准库 xml.etree，无需额外安装。")

h1("三、百度贴吧爬虫（crawl_tieba.py）")

h2("3.1 怎么用")
code(
    "py crawl_tieba.py --kw 中央财经大学 --max-threads 10        # 先小规模试采\n"
    "py crawl_tieba.py --kw 中央财经大学 --max-pages 5 --max-threads 100   # 正式采集\n"
    "py crawl_tieba.py --kw 北京大学 --db data\\pku.db            # 换贴吧、换库\n"
    "py crawl_tieba.py --stats --db data\\tieba.db               # 只看概况，不发请求"
)
table(
    ["参数", "默认", "说明"],
    [
        ["--kw", "中央财经大学", "贴吧名"],
        ["--max-pages", "2", "列表页数，每页约 30 个帖子"],
        ["--max-threads", "20", "最多采集多少个帖子（按新增计数，支持断点续采）"],
        ["--thread-pages", "1", "每个帖子最多翻几页楼层"],
        ["--delay", "1.5", "请求间隔秒数（带随机抖动），请保持克制"],
        ["--db", "data\\tieba.db", "数据库路径"],
        ["--stats", "-", "只查看数据库概况"],
    ],
)

h2("3.2 实现原理：为什么用 WAP 版")
bullet("贴吧网页版（tieba.baidu.com/f、/p/...）已改成 JS 渲染的单页应用：直接 GET 只拿到 11KB 的"
       "空壳 HTML，帖子数据由 JS 后续调内部接口加载，而内部接口需要签名参数，难以稳定调用。")
bullet("贴吧 WAP 版（tieba.baidu.com/mo/q/m）是服务器直接渲染 HTML 的老版本，无需登录即可拿到"
       "帖子列表和楼层，解析稳定。")
bullet("列表页分页参数 pn 是偏移量而非页码：每页 30 条，第 N 页 = 1 + (N-1)*30（第 2 页 pn=31）。"
       "这是最容易踩的坑——按页码 1、2、3 传参，每页几乎全是重复内容。")

h2("3.3 请求与解析核心代码")
para("① 建 Session + 预热 Cookie（没有 BAIDUID 直接访问贴吧会 403）：", bold=True)
code(
    "session = requests.Session()\n"
    "trust_windows_ca(session)          # 见 5.3 节，信任 Windows 证书库\n"
    "session.headers.update({'User-Agent': UA, ...})\n"
    "# 预热：先访问百度首页拿到 BAIDUID 等基础 Cookie\n"
    "session.get('https://www.baidu.com/', timeout=15)"
)
para("② 列表页解析（每页约 30 个 li，data-tid 是帖子 id）：", bold=True)
code(
    "def parse_thread_list(html):\n"
    "    soup = BeautifulSoup(html, 'lxml')\n"
    "    for li in soup.select('ul#frslistcontent li[data-tid]'):\n"
    "        tid = li.get('data-tid')\n"
    "        title = li.select_one('.ti_title').get_text(' ', strip=True)\n"
    "        author = li.select_one('.ti_author').get_text(strip=True)\n"
    "        time_  = li.select_one('.ti_time').get_text(strip=True)\n"
    "        reply  = li.select_one('.btn_reply .btn_icon').get_text(strip=True)"
)
para("③ 帖子页解析（li 的 data-info 属性里是 JSON：楼层号、作者等；正文在 div.content）：", bold=True)
code(
    "def parse_thread_page(html):\n"
    "    soup = BeautifulSoup(html, 'lxml')\n"
    "    for li in soup.select('ul#pblist li[data-info]'):\n"
    "        info = json.loads(li.get('data-info'))     # {un:作者, floor_num:楼层号, pid}\n"
    "        content = li.select_one('div.content').get_text('\\n', strip=True)\n"
    "        floors.append({'floor': info.get('floor_num'), 'author': info.get('un'),\n"
    "                       'content': content, ...})"
)

h2("3.4 反爬与应对")
bullet("无 Cookie 访问直接 403：用预热解决（见 3.3 ①）。")
bullet("连续约 100 个请求会触发临时 403 限流：脚本对 403 做 10/20/40/60 秒退避重试；仍失败就停止并提示。"
       "等 5~10 分钟重跑即可——已入库的帖子按 id 去重跳过，天然断点续采。")
bullet("请求间隔默认 1.5 秒并乘以 0.9~1.4 的随机抖动，模拟人工节奏。")
bullet("进阶：浏览器登录贴吧后把 Cookie 放入环境变量 TIEBA_COOKIE，被限流概率大减，"
       "且能解锁个别被登录墙挡住的楼层。")
code(
    "# PowerShell:\n"
    "$env:TIEBA_COOKIE = \"浏览器 F12 里复制的 Cookie 值\"\n"
    "py crawl_tieba.py --max-pages 5 --max-threads 100"
)

h1("四、高校 BBS 爬虫（crawl_bbs.py：北邮人论坛 + 水木社区）")

h2("4.1 怎么用")
code(
    "# 北邮人论坛（默认采全部 7 个 RSS：十大热门/工作/推荐/焦点/失物招领/公告/祝福）\n"
    "py crawl_bbs.py --site byr\n"
    "py crawl_bbs.py --site byr --feeds topten,job        # 只采部分 feed\n"
    "# 水木社区（按版面，默认大学生活 CampusLife）\n"
    "py crawl_bbs.py --site newsmth --boards CampusLife,AdvancedEdu,Single\n"
    "py crawl_bbs.py --site byr --stats                   # 只看概况"
)
para("两个站用同一套 nForum 论坛系统，RSS 格式完全一致，所以一个脚本两种配置就都覆盖了。", bold=True)

h2("4.2 实现原理：从网页到 RSS")
bullet("北邮人论坛网页版是 AngularJS 单页应用（数据走内部 JSON 接口），水木社区的帖子详情页"
       "对未登录用户要求输入验证码。直接解析网页两条路都走不通。")
bullet("实测发现两站都提供公开 RSS（nForum 系统自带的主题索引）："
       "北邮人是 /rss/topten 等 7 个 feed；水木是 /nForum/rss/board-版面名（注意是横线不是斜杠）。")
bullet("RSS 每个 item 的 description 里带有完整主帖正文（格式：发信人/信区/标题/发信站 头部 + 正文 + 签名尾巴），"
       "所以只靠 RSS 就能拿到标题、作者、时间和正文，完全不需要解析网页。")

h2("4.3 解析与清洗核心代码")
code(
    "def parse_rss(text, source, board):\n"
    "    root = ET.fromstring(text)          # 标准库 xml.etree\n"
    "    for item in root.iter('item'):\n"
    "        link = item.find('link').text\n"
    "        m = re.search(r'/article/(?:[^/]+/)?(\\d+)$', link)   # 帖子 id\n"
    "        ...  # title / author / pubDate / description 同理\n"
    "\n"
    "def clean_body(description):\n"
    "    text = html.unescape(description)              # &nbsp; 等实体还原\n"
    "    text = re.sub(r'<br\\s*/?>', '\\n', text)       # 换行\n"
    "    text = re.sub(r'<[^>]+>', '', text)            # 去残留标签\n"
    "    text = HEADER_RE.sub('', text, count=1)        # 去头部(发信人...站内)\n"
    "    text = re.split(r'\\n\\s*--\\s*\\n|\\n※ 来源|\\n※ 修改', text)[0]  # 去签名尾巴\n"
    "    return text.strip()"
)
para("每个 feed 独立 try/except：某个 feed 挂了只跳过它，不影响其它 feed。")

h2("4.4 已知限制")
para("楼层回复无法通过匿名渠道获取（水木帖子页有游客验证码、北邮人页面是登录墙），"
     "所以 BBS 数据只有主题帖、没有评论。课程分析环节注意这一点，报告里如实说明即可。", bold=True)

h1("五、公共底座（shudong/ 包）")

h2("5.1 SQLite 表结构（storage.py）")
code(
    "posts    (post_id 主键, raw_json 原始数据, detail_json, content, author,\n"
    "          post_time, like_count, comment_count, source_page, fetched_at)\n"
    "comments (comment_id 主键=\"帖子id:楼层号\", post_id, raw_json, content,\n"
    "          author, comment_time, fetched_at)\n"
    "crawl_state (key, value)   # 断点/状态记录"
)
bullet("原始 JSON 整条保存（raw_json），字段提取失败也不丢数据。")
bullet("upsert_post / insert_comment 按主键去重——中断后重跑自动跳过已采集的，这就是断点续采。")

h2("5.2 身份字段脱敏（sanitize.py）")
para("落盘前递归删除 openid、手机号、学号、身份证号等直接身份字段；只有加 --keep-sensitive "
     "且确有必要时才保留。默认开启，组员不需要做任何事。")

h2("5.3 Windows 证书库适配（winssl.py）——组里最常见的报错")
para("如果组员电脑上开着 Charles/Fiddler 抓包代理，requests 会报 "
     "CERTIFICATE_VERIFY_FAILED（自签名证书链）——因为 requests 默认只信自带的证书包，"
     "不信本地代理装的证书。解决：挂载适配器，让 requests 像浏览器一样信任 Windows 系统证书库。")
code(
    "from shudong.winssl import trust_windows_ca\n"
    "session = requests.Session()\n"
    "trust_windows_ca(session)    # 之后所有 HTTPS 请求走 Windows 证书库校验"
)

h1("六、数据查看")

h2("6.1 概况")
code(
    "py crawl_tieba.py --stats --db data\\tieba.db\n"
    "py crawl_bbs.py --site byr --stats\n"
    "py crawl_bbs.py --site newsmth --stats"
)

h2("6.2 SQL 示例（任意 SQLite 工具打开 .db 文件）")
code(
    "-- 贴吧：回复最多的帖子\n"
    "SELECT content, author, reply_num FROM posts ORDER BY reply_num DESC LIMIT 10;\n"
    "-- 贴吧：某帖子的全部楼层\n"
    "SELECT comment_id, author, content FROM comments WHERE post_id='10977946138';\n"
    "-- BBS：按来源统计\n"
    "SELECT source, COUNT(*) FROM posts GROUP BY source;\n"
    "-- 原始数据兜底：posts.raw_json（JSON 字符串，含标题/链接等全部字段）"
)

h1("七、常见问题速查")

table(
    ["现象", "原因", "处理"],
    [
        ["CERTIFICATE_VERIFY_FAILED", "本机开着 Charles/Fiddler 抓包代理", "代码已内置 winssl 适配器；没生效就关掉代理软件"],
        ["贴吧一访问就 403", "请求没带 BAIDUID 等基础 Cookie", "脚本已自动预热；仍 403 则设 TIEBA_COOKIE 或等 10 分钟"],
        ["贴吧列表翻页几乎全是重复帖", "pn 传成页码了", "pn 是偏移量：第 N 页 = 1+(N-1)*30"],
        ["列表页解析出 0 条", "页面结构变化或撞上验证码页", "跑 probe.py 保存 HTML 到 probe/ 目录排查"],
        ["BBS 只有主帖没有回复", "站点限制（验证码/登录墙）", "属已知限制，报告里说明；不强行绕过"],
        ["中文路径下 py .\\脚本名 报找不到文件", "Git Bash 把中文路径转坏了", "不带 .\\ 前缀：py crawl_tieba.py；或加 PYTHONIOENCODING=utf-8"],
        ["中断了担心重复采", "-", "不会：按帖子 id 去重，重跑即续采"],
    ],
)

h1("八、合规与分工建议")
bullet("数据只用于课程作业：仅采集站点公开内容，保持 1.5~2 秒请求间隔，只采需要的量。")
bullet("贴吧和 BBS 内容都是真实用户发言：不得公开传播，不得用于识别发帖人；文档和演示中"
       "引用的内容建议做脱敏处理。")
bullet("建议分工：A 组负责跑采集与入库（本文档）；B 组负责数据清洗（raw_json 转宽表、"
       "去广告/表情/图片占位）；C 组负责分析（词频/活跃度/情感）与可视化。")

doc.save(OUT)
print(f"已生成：{OUT}")
