# 校园论坛爬虫（软件工程大作业 · 数据采集模块）

采集校园社群公开数据，写入 SQLite，供课程项目的情感分析使用：

- **百度贴吧「中央财经大学吧」**：帖子 + 楼层回复
- **水木社区 newsmth.net**：版面主题帖（标题+作者+时间+正文）
- **北邮人论坛 bbs.byr.cn**：十大/工作/推荐等主题帖（标题+作者+时间+正文）

## 目录结构（一眼看懂每个文件是干什么的）

```
爬虫/
├── README.md                本说明文档
├── requirements.txt         依赖清单（requests / beautifulsoup4 / lxml）
├── .gitignore               排除数据、缓存（真实用户数据不入库）
│
├── tieba/                   百度贴吧爬虫
│   ├── __init__.py          包说明
│   └── crawl_tieba.py       入口：帖子列表 + 楼层回复 -> SQLite
│
├── bbs/                     高校 BBS 爬虫（水木社区 + 北邮人论坛）
│   ├── __init__.py          包说明
│   └── crawl_bbs.py         入口：公开 RSS 主题帖 -> SQLite
│
├── common/                  三个爬虫共用的底座
│   ├── __init__.py          包说明
│   ├── storage.py           SQLite 入库：三张表、按 id 去重（断点续采）、统计
│   ├── sanitize.py          落盘前删除手机号、学号等身份字段
│   ├── winssl.py            让 requests 信任 Windows 证书库（解决 Charles/Fiddler 代理下 SSL 报错）
│   └── paths.py             从 JSON 里按路径取值、自动找记录列表
│
└── tools/                   调试工具
    ├── __init__.py          包说明
    └── probe.py             探针：下载页面 HTML 到 probe/ 目录，排查解析问题
```

## 环境准备

```powershell
py -m pip install -r requirements.txt
```

## 百度贴吧（tieba/）

```powershell
py .\tieba\crawl_tieba.py --kw 中央财经大学 --max-threads 10        # 先小规模试采
py .\tieba\crawl_tieba.py --kw 中央财经大学 --max-pages 5 --max-threads 100   # 正式采集
py .\tieba\crawl_tieba.py --kw 北京大学 --db data\pku.db           # 换贴吧、换库
py .\tieba\crawl_tieba.py --stats --db data\tieba.db               # 只看概况，不发请求
```

要点：贴吧网页版是 JS 渲染抓不到数据，本脚本用 **WAP 版页面**（服务器渲染 HTML，免登录）；列表分页参数 `pn` 是**偏移量**（第 N 页 = `1+(N-1)*30`，不是页码）。遇到 403 限流等 5~10 分钟重跑即可（按帖子 id 去重，自动断点续采）。可选环境变量 `TIEBA_COOKIE`（浏览器登录贴吧后的 Cookie）可降低限流概率、解锁个别被登录墙挡住的楼层。

## 高校 BBS（bbs/：水木社区 + 北邮人论坛）

```powershell
# 北邮人论坛（默认采全部 7 个 RSS：十大热门/工作/推荐/焦点/失物招领/公告/祝福）
py .\bbs\crawl_bbs.py --site byr

# 北邮人论坛：只采部分 feed
py .\bbs\crawl_bbs.py --site byr --feeds topten,job,recommend

# 水木社区：按版面（默认大学生活 CampusLife）
py .\bbs\crawl_bbs.py --site newsmth --boards CampusLife,AdvancedEdu,Single,PieLove,FamilyLife

# 查看概况
py .\bbs\crawl_bbs.py --site byr --stats
py .\bbs\crawl_bbs.py --site newsmth --stats
```

要点：两站同用 nForum 系统，公开提供 RSS 主题索引，description 里含主帖正文，所以只靠 RSS 就拿到标题/作者/时间/正文。**已知限制**：楼层回复无法匿名获取（水木帖子页有游客验证码、北邮人页面是登录墙），只采主题帖。

## 数据查看

```sql
-- 用任意 SQLite 工具打开 data\ 下的 .db 文件，例如：
SELECT content, author, post_time, reply_num FROM posts ORDER BY reply_num DESC LIMIT 10;
SELECT COUNT(*) FROM comments WHERE post_id = '10977946138';
-- 原始数据兜底：posts.raw_json（JSON 字符串，含标题/链接等全部字段）
```

## 常见问题速查

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| CERTIFICATE_VERIFY_FAILED | 本机开着 Charles/Fiddler 抓包代理 | 代码已内置 winssl 适配器；没生效就关掉代理软件 |
| 贴吧一访问就 403 | 没带 BAIDUID 等基础 Cookie | 脚本已自动预热；仍 403 则设 TIEBA_COOKIE 或等 10 分钟 |
| 贴吧翻页几乎全是重复帖 | pn 传成页码了 | pn 是偏移量：第 N 页 = 1+(N-1)*30 |
| 列表页解析出 0 条 | 页面结构变化或撞上验证码页 | 跑 tools\probe.py 保存 HTML 排查 |
| BBS 只有主帖没有回复 | 站点限制（验证码/登录墙） | 属已知限制，报告里说明；不强行绕过 |
| 中断了担心重复采 | - | 不会：按帖子 id 去重，重跑即续采 |

## 合规声明

- 仅用于课程作业，只采集站点公开内容，保持 1.5~2 秒请求间隔，只采需要的量。
- 贴吧和 BBS 内容都是真实用户发言：不公开传播、不用于识别发帖人，演示中引用建议脱敏。
- 落盘时默认删除手机号、学号等直接身份字段（`--keep-sensitive` 仅在明确获授权时使用）。
