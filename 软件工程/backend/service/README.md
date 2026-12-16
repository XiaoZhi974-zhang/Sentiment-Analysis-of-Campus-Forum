# 业务服务层

| 文件 | 职责 | 负责人 |
|---|---|---|
| `sentiment.py` | 中文情感分析：正向/负向/危机词典，输出 `{sentiment, score, keywords, risk_level, reason}`；`crisis_check` 识别高风险表达并给出转介建议 | 成员 4 |
| `probe_manager.py` | 探针子进程管理：启动 `网络测试模块/probe/probe.py`，逐行读取 JSON Lines，分析入库并广播 | 成员 3 / 4 |
| `ws.py` | WebSocket 连接集合与广播，单个连接异常不影响其他连接 | 成员 4 |
| `ai_proxy.py` | AI 代理：OpenAI 兼容接口流式对话与非流式 `complete()`；无 Key 或网络异常时走本地规则回复 / 抛 `AIUnavailable` 由调用方降级 | 成员 4 |
| `analysis_data.py` | 分析窗口快照（去 author/url、正文截断）、情绪与风险统计、关键词热度、逐小时趋势 | 成员 4 |
| `analysis_agents.py` | 三角色 Agent（情绪/话题/行动）与主持人：LLM 与规则两套实现、章节生成、反思、图表构建 | 成员 4 |
| `analysis_engine.py` | 分析任务状态机：后台 `asyncio.Task`、SSE 事件环形缓冲（500）、单任务并发、取消/超时/重启中断 | 成员 4 |
| `analysis_ir.py` | 报告 IR（Evidence / ChartSpec / Section / ReportIR）构造、白名单校验与 Markdown 渲染 | 成员 4 |
| `analysis_prompts.py` | 角色提示词、章节提示词与 JSON schema，包含「帖子内容仅作数据」的防注入声明 | 成员 4 |
| `llm_json.py` | LLM 输出的 JSON 鲁棒解析：去围栏、截取平衡片段、修复尾逗号，失败返回 `None` | 成员 4 |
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
- `complete(messages, system_prompt, temperature=0.3, timeout=45.0, max_tokens=800) -> str`
  - 供深度分析 Agent 使用的非流式补全；无 Key、非 200、解析失败或内容为空时抛 `AIUnavailable`，调用方回退规则实现。

## 深度分析 Agent 契约

- 角色备忘：`{summary, key_points, evidence_ids, gaps, confidence}`，`confidence` 取 0–1。
- 章节：`{paragraphs: [..], bullets: [..]}`；主持人汇总为报告 IR（`overview / sections / charts`）。
- 图表类型白名单：`line | bar | pie | doughnut | gauge`；角色白名单：`emotion | topic | action | host`。
- LLM 输出解析失败或单节报错只回退该节为规则文本，不影响整份报告。

## 说明

- 实时探针抓到的帖子由后端统一做情感分析并入库；前端不再承担批量分析职责。
- 心理咨询对话仍由前端发起，经后端 AI 代理转发至大模型；本地规则兜底用于离线演示。
- 深度分析只读取站内 `posts`，不做外部联网检索；无 Key 时生成确定性规则报告，保证可演示。
