# 后端服务（backend）

负责人：B ｜ 技术栈：FastAPI + SQLAlchemy + SQLite

## 规划接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/tasks` | 创建采集任务（协议模式、故障参数） |
| GET | `/api/tasks` | 任务列表与状态 |
| POST | `/api/tasks/{id}/pause`、`/resume` | 暂停 / 恢复任务 |
| GET | `/api/posts?page=&size=&label=` | 帖子查询（支持情感标签过滤） |
| GET | `/api/stats/sentiment` | 情感统计聚合 |
| GET | `/api/risk/users` | 心理风险用户列表（供线上心理系统接入） |
| WS | `/ws/progress` | 任务进度与协议事件实时推送 |

## 目录约定

| 文件 | 职责 |
|---|---|
| `main.py` | FastAPI 应用、路由、静态页托管 |
| `models.py` | SQLAlchemy 数据模型（posts、sentiment_results、crawl_tasks、transfer_events、risk_profiles） |
| `ws.py` | WebSocket 连接管理与事件广播 |
| `services/task_manager.py` | 任务编排：以子进程调用 `计算机网络/collector/cli.py`，解析 JSON Lines 事件 |
| `services/sentiment.py` | 情感分析 |
| `services/risk_monitor.py` | 心理风险监测与预警 |

与计算机网络部分的解耦方式：子进程 + JSON Lines 标准输出，不跨目录 import。

（待实现）
