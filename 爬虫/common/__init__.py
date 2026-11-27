"""common：三个爬虫共用的底座。

  storage.py    SQLite 入库（posts/comments/crawl_state 三表、去重、字段提取、统计）
  sanitize.py   落盘前删除手机号、学号等直接身份字段
  winssl.py     让 requests 信任 Windows 系统证书库（解决 Charles/Fiddler 代理下 SSL 报错）
  paths.py      从 JSON 里按路径取值、自动找记录列表
"""

__version__ = "0.4.0"
