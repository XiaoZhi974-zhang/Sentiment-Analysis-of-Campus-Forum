# 业务服务层

| 文件 | 职责 | 负责人 |
|---|---|---|
| `task_manager.py` | 采集任务编排：子进程调用采集器、解析 JSON Lines 事件、写入数据库、推送 WebSocket | 成员 4 |
| `ai_proxy.py` | AI API 代理：接收前端 agent 请求，转发至 LLM 服务，支持流式响应；API Key 仅存服务端环境变量 | 成员 4 |

## AI 接口约定（草案）

- 请求：`POST /api/ai/chat`，字段 `{scene, messages, model?}`，`scene` 区分"心理咨询"与"心理状态分析"
- 响应：非流式返回 JSON；流式返回 `text/event-stream`
- 心理状态分析输出结构（契约）：`{sentiment, risk_level, keywords, reason}`
- 聊天记录与风险标记由后端存入 `chat_logs`、`risk_flags`，供心理监督看板与线上心理系统查询

## 说明

情感分析与心理状态判定由前端 agent 调用本代理完成，后端不实现分析算法。
