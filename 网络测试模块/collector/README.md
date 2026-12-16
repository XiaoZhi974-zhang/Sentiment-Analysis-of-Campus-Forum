# 数据采集器（collector）

两条可靠获取链路：

## 1. HTTP 可靠获取（`http_client.py`，负责人：成员 3）

- 分页增量采集：`If-None-Match` 条件请求，未变化数据收到 304 跳过
- 断点续传：检查点文件记录 `{task_id, next_page, last_etag}`
- 指数退避重试（1s → 2s → 4s … + 随机抖动）
- 连接超时 / 读超时分别配置，连接复用（keep-alive）

## 2. 自定义可靠传输协议 RDT（`rdt/`，负责人：成员 2）

在 UDP 之上实现停等 / GBN / SR 三种模式，详见 [rdt/README.md](rdt/README.md) 与 [../docs/协议规格说明书.md](../docs/协议规格说明书.md)。

## 3. 命令行入口（`cli.py`，负责人：成员 3）

后端通过子进程调用采集器，采集器以 JSON Lines 向标准输出推送事件：

```text
{"type":"progress","task_id":1,"page":12,"total":50}
{"type":"transfer","seq":12,"event":"ACK"}
{"type":"done","task_id":1,"checksum":"sha256:..."}
```

该输出格式属于接口契约，变更需同步更新文档并通知后端负责人。
