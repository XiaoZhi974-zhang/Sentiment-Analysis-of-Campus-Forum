# 校园论坛数据采集（软件工程大作业）

采集校园社群公开数据，存入 SQLite，作为课程项目的数据来源：

- **百度贴吧「中央财经大学吧」**：[crawl_tieba.py](crawl_tieba.py) — 帖子 + 楼层回复
- **高校 BBS（北邮人论坛 / 水木社区）**：[crawl_bbs.py](crawl_bbs.py) — 主题帖（标题+作者+时间+正文）

（原目标「中财树洞」小程序需要抓包才能拿到接口，因不可行改用以上替代数据源。）

## 文件说明

| 文件 | 作用 |
| --- | --- |
| [crawl_tieba.py](crawl_tieba.py) | 贴吧采集：帖子列表 + 楼层回复 -> SQLite |
| [crawl_bbs.py](crawl_bbs.py) | 高校 BBS 采集：公开 RSS 主题索引 -> SQLite |
| [probe.py](probe.py) | 调试探针：下载页面 HTML 存到 `probe/`，用于排查解析问题 |
| [shudong/](shudong/) | 工具包：SQLite 入库、身份字段脱敏、Windows 证书库适配 |
| [requirements.txt](requirements.txt) | 依赖清单 |
| `data/*.db` | 采集数据（SQLite），由脚本自动创建 |

## 安装

```powershell
py -m pip install -r requirements.txt
```

## 使用

```powershell
# 试采 10 个帖子
py .\crawl_tieba.py --kw 中央财经大学 --max-threads 10

# 正式采集（默认 2 个列表页、最多 20 个帖子）
py .\crawl_tieba.py --kw 中央财经大学 --max-pages 5 --max-threads 100

# 查看已入库数据概况（不发网络请求）
py .\crawl_tieba.py --stats --db data\tieba.db

# 换其他校园贴吧
py .\crawl_tieba.py --kw 北京大学 --max-threads 50 --db data\pku.db
```

### 参数

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `--kw` | 中央财经大学 | 贴吧名 |
| `--max-pages` | 2 | 列表页数，每页约 30 个帖子 |
| `--max-threads` | 20 | 最多采集多少个帖子（断点续采按新增计数） |
| `--thread-pages` | 1 | 每个帖子最多翻几页楼层 |
| `--delay` | 1.5 | 请求间隔秒数（带随机抖动），请保持克制 |
| `--db` | data/tieba.db | 数据库路径 |
| `--keep-sensitive` | 关 | 默认删除手机号等身份字段 |
| `--stats` | - | 只看数据库概况，不采集 |

## 实现要点

- 贴吧网页版已改成 JS 渲染，直接抓取拿不到数据；本脚本使用 **WAP 版页面**（`tieba.baidu.com/mo/q/...`），服务器直接渲染 HTML，无需登录。
- 列表分页参数 `pn` 是**偏移量**：每页 30 条，第 N 页 = `1 + (N-1)*30`（例如第 3 页 pn=61）。
- 数据映射：主题帖 -> `posts` 表（content=主楼内容，raw_json 含标题等原始字段）；楼层 -> `comments` 表（comment_id="帖子id:楼层号"）。原始 JSON 整条保存，字段提取失败不丢数据。

## 限流与断点续采

贴吧对短时间大量请求会临时 403 限流：

- 脚本遇到 403 会自动退避重试（10~60 秒）；连续失败会停下来并提示。
- **等 5~10 分钟直接重跑即可**：已入库的帖子自动跳过，从断点继续，不会重复采集。
- 想显著降低被限流的概率：浏览器登录贴吧后 F12 → Network → 任意请求 → 复制 `Cookie` 请求头的值：

```powershell
$env:TIEBA_COOKIE = "把复制的 Cookie 粘贴到这里"
```

带上登录 Cookie 后，个别被登录墙挡住的回复楼层也能采到。

## 数据查看

```sql
-- 用任意 SQLite 工具打开 data\tieba.db，例如：
SELECT content, author, post_time, reply_num FROM posts ORDER BY reply_num DESC LIMIT 10;
SELECT COUNT(*) FROM comments WHERE post_id = '10977946138';
```

也可以直接读 `posts.raw_json`（含标题、回复数等全部原始字段，默认已删除手机号等身份字段）。

## 解析失败时

脚本会把疑似异常的页面自动保存到 `probe/` 目录；也可以手动：

```powershell
py .\probe.py "https://tieba.baidu.com/mo/q/m?kw=中央财经大学&pn=1" list
py .\probe.py "https://tieba.baidu.com/mo/q/m?kz=帖子id" thread
```

打开 `probe/` 里的 HTML 核对页面结构是否变化。

## 高校 BBS 采集（crawl_bbs.py）

北邮人论坛和水木社区同用 nForum 系统，公开提供 RSS 主题索引（description 里含主帖正文）。**楼层回复无法匿名获取**（水木帖子页有游客验证码、北邮人页面是登录墙），只采主题帖。

```powershell
# 北邮人论坛（默认采全部 7 个 feed：十大热门/工作/推荐/焦点/失物招领/公告/祝福）
py .\crawl_bbs.py --site byr

# 北邮人论坛：只采部分 feed
py .\crawl_bbs.py --site byr --feeds topten,job,recommend

# 水木社区：按版面（默认大学生活 CampusLife）
py .\crawl_bbs.py --site newsmth --boards CampusLife,AdvancedEdu,Single,PieLove,FamilyLife

# 查看概况
py .\crawl_bbs.py --site byr --stats
py .\crawl_bbs.py --site newsmth --stats
```

**支持站点**（2026-11-25 可用性实测）：

| 站点 | 状态 |
| --- | --- |
| 北邮人论坛 bbs.byr.cn | ✅ 可采（RSS 7 个 feed，已采 56 帖含正文） |
| 水木社区 newsmth.net | ✅ 可采（版面 RSS，已采 100 帖含正文） |

## 合规声明

- 本工具**只用于课程作业（软件工程大作业）**，仅采集公开可见内容，不做任何绕过登录、验证码、签名校验或访问控制的事。
- 默认限速 1.5 秒/请求并带随机抖动，请只采集完成作业所需的数据量，避免给服务器造成压力。
- 贴吧内容属于用户生成内容：只用于课程学习分析，不要公开传播、不要用于识别发帖人。
- 落盘时默认删除手机号等直接身份字段；只有在明确获授权且确有必要时才使用 `--keep-sensitive`。
