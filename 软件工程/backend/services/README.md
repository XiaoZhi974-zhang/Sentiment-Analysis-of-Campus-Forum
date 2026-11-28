# 业务服务层

| 文件 | 职责 | 负责人 |
|---|---|---|
| `sentiment.py` | 中文情感分析：正向/负向/危机词典，输出 `{sentiment, score, keywords, risk_level, reason}`；`crisis_check` 识别高风险表达并给出转介建议 | 成员 4 |
| `probe_manager.py` | 探针子进程管理：启动 `计算机网络/probe/probe.py`，逐行读取 JSON Lines，分析入库并广播 | 成员 3 / 4 |
| `ws.py` | WebSocket 连接集合与广播，单个连接异常不影响其他连接 | 成员 4 |
| `ai_proxy.py` | AI 代理：OpenAI 兼容接口流式调用；无 Key 或网络异常时走本地规则回复 | 成员 4 |
| `doctors.py` | 心理老师名录与未来数日可预约时段（模拟数据） | 成员 1 |
| `seed.py` | 首次启动写入 20 条演示帖子，时间分布在近 6 小时 | 成员 4 |

## AI 接口约定（已实现）

- `POST /api/ai/chat`
  - 请求：`{messages: [{role: "user"|"assistant", content: "..."}]}`
  - 响应：`text/event-stream`，每帧 `data: {"delta": "..."}`，结束帧 `data: [DONE]`
  - 后端统一注入系统提示词，前端不保存任何密钥。
- `POST /api/ai/check`
  - 请求：`{text}`
  - 响应：`{analysis: {sentiment, score, keywords, risk_level, reason}, crisis: {crisis, matches, advice}}`

## 说明

- 实时探针抓到的帖子由后端统一做情感分析并入库；前端不再承担批量分析职责。
- 心理咨询对话仍由前端发起，经后端 AI 代理转发至大模型；本地规则兜底用于离线演示。
