# 计算机网络部分

本目录承载"网络通信与可靠数据获取"的全部实现与实验，对应知识点：应用层协议设计、可靠数据传输（停等/GBN/SR）、滑动窗口、超时重传、流量控制、UDP、HTTP 缓存与断点续传、差错校验、Wireshark 抓包分析。

## 模块划分

| 目录/文件 | 职责 | 负责人 |
|---|---|---|
| `forum_server/` | 模拟校园论坛服务器：分页 API、ETag/304、gzip、故障注入、种子数据 | B |
| `collector/http_client.py` | HTTP 可靠获取：分页增量、断点续传、指数退避、连接复用 | D |
| `collector/rdt/` | UDP 之上的自定义可靠传输协议（停等/GBN/SR、CRC32、滑动窗口） | A |
| `collector/cli.py` | 采集器命令行入口，供后端以子进程方式调用 | A / D |
| `experiments/` | Wireshark 抓包、三协议吞吐量对比实验数据 | A |
| `docs/` | 协议规格说明书、网络实验报告 | A |

## 与其他部分的关系

- 数据流向：`forum_server` → `collector` → 输出结果 → `软件工程/backend` 入库与分析
- 通过 HTTP API / 文件 / 标准输出解耦，不跨目录直接 import

## 端口约定

| 服务 | 端口 | 协议 |
|---|---|---|
| 模拟论坛服务器 | 8001 | HTTP/1.1 |
| RDT 传输 | 9000 | UDP |
