# 实时探针（probe）

从公开站点抓取校园墙/热榜信息，按 JSON Lines 持续输出事件，交给后端入库并实时推送。
只依赖 Python 标准库，便于单独运行和答辩演示。

## 用法

```bash
python probe.py --source smth --interval 20
python probe.py --source baidu --interval 30 --once
python probe.py --source mock --interval 5
python probe.py --source smth --proxy http://127.0.0.1:7897
```

| 参数 | 默认 | 说明 |
|---|---|---|
| `--source` | `smth` | `smth` 水木社区 RSS / `baidu` 百度热搜 / `mock` 本地模拟 |
| `--interval` | `20` | 轮询间隔（秒），失败时按指数退避自动放大 |
| `--once` | 关 | 只抓取一次即退出，便于调试与测试 |
| `--proxy` | 空 | 可选 HTTP 代理；默认忽略系统代理直连 |

## 事件协议（stdout，每行一个 JSON）

```json
{"type":"status","source":"smth","status":"ok","http":200,"items":10,"new":2,"latency_ms":123,"ts":"..."}
{"type":"post","source":"smth","external_id":"...","author":"...","title":"...","content":"...","url":"...","published_at":"..."}
{"type":"error","source":"smth","message":"...","retry_in":40.0,"ts":"..."}
```

- 304 时输出 `status:"not_modified"`，`items`、`new` 均为 0。
- `post` 事件只会输出本地未见过的 `external_id`（去重）。
- stderr 仅打印运行日志，不影响事件解析。

## 可靠性设计

- **条件请求**：缓存 `ETag` / `Last-Modified`，下次带 `If-None-Match` / `If-Modified-Since`，服务端返回 304 时跳过解析。
- **指数退避**：连续失败时 `delay = min(interval × 2^failures, 300)`，并叠加 0–1 秒随机抖动，避免同步重试风暴。
- **去重状态**：`.probe_state.json` 记录每个 source 最近 800 个 `external_id` 与最近成功时间；文件损坏时自动从空状态开始。
- **编码兼容**：按 XML 声明解码（水木为 `gb2312`，异常时回退 `gb18030`）；百度接口按 UTF-8 解析。
- **正文清洗**：去除 HTML 标签、`发信人 / 标 题 / 来源 / [FROM:]` 等签名行，并截断到 280 字。
- **代理控制**：默认使用空代理直连；代理不可用时可通过 `--proxy` 显式指定。

## 接入后端

后端 `services/probe_manager.py` 以子进程启动本脚本：

```text
sys.executable -u probe.py --source smth --interval 20
```

读取 stdout 的每一行 JSON，命中 `post` 时做情感分析并写库，再通过 WebSocket `/ws/feed` 推送；
`status` / `error` 事件同步给前端探针状态卡片。
