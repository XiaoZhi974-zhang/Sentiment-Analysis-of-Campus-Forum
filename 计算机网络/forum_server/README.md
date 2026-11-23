# 模拟校园论坛服务器（forum_server）

用于替代真实校园论坛，接口行为按真实 HTTP 服务器设计，并提供故障注入能力，作为可靠性实验的数据源。

## 规划接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/posts?page=&size=` | 分页帖子，支持 `ETag` / `Last-Modified` 条件请求（未变化返回 `304`） |
| GET | `/api/dataset/export` | 导出完整数据集（大文件，用于 RDT 传输实验） |
| GET | `/admin/fault?mode=&rate=` | 故障注入开关：丢包 / 损坏 / 延迟 / 断连 |

## 特性

- 响应支持 `gzip`（`Accept-Encoding` 协商）
- 种子数据：2000+ 条校园话题帖子与评论（`data/seed_posts.json`）
- 故障注入用于演示"不可靠网络条件"

## 运行

```text
python app.py   # 监听 8001
```

（待实现）
