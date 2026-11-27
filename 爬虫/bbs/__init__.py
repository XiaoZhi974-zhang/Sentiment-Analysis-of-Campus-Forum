"""bbs：高校 BBS 爬虫（水木社区 newsmth.net + 北邮人论坛 bbs.byr.cn）。

通过两站公开的 RSS 主题索引采集主题帖（标题+作者+时间+正文），写入 SQLite。
入口：bbs/crawl_bbs.py（py bbs/crawl_bbs.py --site byr --stats 查看概况）。
"""
