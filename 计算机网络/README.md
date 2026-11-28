# 计算机网络部分

本目录承载"网络通信与可靠数据获取"的实现，对应知识点：HTTP 条件请求（ETag / Last-Modified / 304）、字符集协商与解码、超时与指数退避重连、JSON Lines 流式事件、数据去重。

本课程为**实现类**作业，交付可运行系统，不包含实验数据采集与分析报告。

## 模块划分

| 目录/文件 | 职责 | 负责人 |
|---|---|---|
| `probe/probe.py` | 实时探针：抓取校园墙公开数据，按 JSON Lines 输出事件，供后端消费 | 成员 3 |
| `docs/协议规格说明书.md` | 探针 HTTP 交互协议、事件协议与去重/退避策略 | 成员 2 |
| `collector/` | v3.1 规划的 HTTP 采集器与 RDT 传输，本期不启用，保留目录与历史设计 | 成员 2 / 3 |
| `forum_server/` | v3.1 规划的模拟论坛服务器，本期不启用 | 成员 3 |

> 计网交付在 2026-11-28 调整为「实时探针」：直接抓取真实公开站点，实时驱动网站数据更新。
> 原 RDT 设计保留在协议说明书附录中，作为后续可选的可靠性传输演示。

## 数据源

| source | 地址 | 说明 |
|---|---|---|
| `smth` | `https://www.newsmth.net/nForum/rss/topten` | 水木社区十大热门 RSS，GB2312 编码 |
| `baidu` | `https://top.baidu.com/api/board?platform=wise&tab=realtime` | 百度热搜 JSON，UTF-8 |
| `mock` | 内置 20 条校园文案 | 离线演示，随机产生 2–4 条 |

## 运行

```bash
cd 计算机网络/probe
python probe.py --source smth --interval 20          # 持续轮询
python probe.py --source baidu --interval 30 --once  # 只抓一次
python probe.py --source mock --interval 5           # 离线演示
```

事件格式与字段见 [probe/README.md](probe/README.md) 与 [docs/协议规格说明书.md](docs/协议规格说明书.md)。

## 与软件工程部分的关系

- 后端 `services/probe_manager.py` 以子进程方式启动探针，读取其标准输出（JSON Lines）。
- 后端负责情感分析、入库、WebSocket 广播；计网与软工两部分不跨目录 import。
- 探针默认直连（忽略系统代理），必要时使用 `--proxy http://127.0.0.1:7897`。
