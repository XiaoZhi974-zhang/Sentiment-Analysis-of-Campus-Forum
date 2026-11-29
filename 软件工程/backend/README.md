# 后端服务（backend）

负责人：成员 4 ｜ 技术栈：FastAPI + Python 标准库 `sqlite3` + `httpx`

## 启动

```bash
cd 软件工程/backend
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
uvicorn main:app --host 127.0.0.1 --port 8000
```

首次启动会自动建表并写入 20 条演示帖子，同时按环境变量自动拉起探针。
浏览器访问 `http://127.0.0.1:8000/` 即进入前端首页（后端同时托管 `../frontend`）。

## 环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `PROBE_AUTOSTART` | `1` | 启动时自动拉起探针；设为 `0` 可关闭 |
| `PROBE_SOURCE` | `smth` | 探针数据源：`smth` / `baidu` / `mock` |
| `PROBE_INTERVAL` | `20` | 探针轮询间隔（秒） |
| `AI_API_KEY` | 空 | 配置后启用真实大模型，否则使用本地规则回复 |
| `AI_BASE_URL` | `https://api.deepseek.com/v1` | OpenAI 兼容接口地址 |
| `AI_MODEL` | `deepseek-chat` | 模型名称 |

## 目录

| 文件 | 职责 |
|---|---|
| `main.py` | FastAPI 应用、REST 路由、SSE、WebSocket、lifespan（分析引擎启停）、静态页托管 |
| `db.py` | SQLite 存取：帖子、预约、分析报告、情感统计 |
| `services/sentiment.py` | 中文关键词情感分析、风险分级、危机识别 |
| `services/probe_manager.py` | 探针子进程管理：读取 JSON Lines、分析、入库、广播 |
| `services/ws.py` | WebSocket 连接管理与广播 |
| `services/ai_proxy.py` | AI 代理：OpenAI 兼容流式对话 + 非流式补全（`complete`）+ 本地规则兜底 |
| `services/analysis_data.py` | 分析窗口快照、情绪/风险统计、关键词热度与趋势 |
| `services/analysis_agents.py` | 三角色 Agent（情绪/话题/行动）+ 主持人章节生成、规则降级 |
| `services/analysis_engine.py` | 分析任务状态机、SSE 事件缓冲、单任务并发、取消与超时 |
| `services/analysis_ir.py` / `llm_json.py` | 报告 IR 校验与 Markdown 渲染、LLM JSON 鲁棒解析 |
| `services/analysis_prompts.py` | 角色提示词与 JSON schema（含防注入声明） |
| `services/doctors.py` | 心理老师名录与可预约时段（模拟） |
| `services/seed.py` | 首次启动写入演示帖子 |
| `data/app.db` | SQLite 数据库（已 gitignore，运行时生成） |

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 服务健康、帖子数、WS 连接数、AI 是否启用、探针状态 |
| GET | `/api/probe/status` | 探针运行状态 |
| POST | `/api/probe/start` | 启动探针，body `{source, interval}` |
| POST | `/api/probe/stop` | 停止探针 |
| GET | `/api/posts?limit=&sentiment=&risk=&source=` | 帖子查询与筛选 |
| POST | `/api/posts/{id}/risk` | 标记风险等级，body `{risk_level}` |
| GET | `/api/stats/sentiment?hours=12` | 情感/风险统计与按小时序列 |
| GET | `/api/doctors` | 心理老师与可预约时段 |
| GET | `/api/appointments?student_name=&limit=` | 预约查询 |
| POST | `/api/appointments` | 创建预约（校验时段冲突，重复返回 409） |
| POST | `/api/ai/check` | 文本情感分析 + 危机识别 |
| POST | `/api/ai/chat` | AI 对话，`text/event-stream` 流式输出 |
| POST | `/api/analysis` | 创建深度分析，body `{hours: 12\|24\|72}`；已有任务返回 409 |
| GET | `/api/analysis?limit=` | 历史报告摘要列表 |
| GET | `/api/analysis/{id}` | 报告详情（含报告 IR） |
| GET | `/api/analysis/{id}/stream?after=` | 分析进度 SSE，支持 `Last-Event-ID` 回放 |
| POST | `/api/analysis/{id}/cancel` | 取消运行中的分析任务 |
| WS | `/ws/feed` | 帖子、探针状态、错误事件实时推送 |

## 数据表

- `posts`：`id, source, external_id, author, title, content, url, published_at, sentiment, score, keywords(JSON), risk_level, reason, created_at`，`UNIQUE(source, external_id)` 用于去重。
- `appointments`：`id, doctor_id, doctor_name, student_name, contact, slot, reason, status, created_at`。
- `analysis_reports`：`id, window_hours, title, status, phase, progress, mode, degraded, ir_json, error, created_at, updated_at`；`status` 取 `queued/running/done/failed/cancelled`。

## 深度分析

- 由 `AnalysisEngine` 在进程内持有任务，HTTP 请求结束不影响执行；全局同时只允许 1 个运行中任务。
- `/api/analysis/{id}/stream` 以命名事件推送 `progress / agent / section / done / error / heartbeat`，每条带自增 `id`。
- 无 `AI_API_KEY` 时全部走规则实现，输出 `mode=rule`、`degraded=true` 的完整 6 章节报告；单节 LLM 失败只回退该节。
- 取消或超时会保存已完成部分并以 `cancelled` / `failed` 落库；服务重启把遗留任务标记为 `interrupted`。

## 测试

```bash
python -m unittest discover -s 软件工程/tests -v
```

## 安全约定

- AI API Key 只从后端环境变量读取，前端永远拿不到密钥。
- 未配置 Key 或调用失败时自动切换本地规则回复，保证演示可用。
- 报告 IR 渲染走图表类型白名单，不执行 IR 中的任意脚本。
- 探针与后端通过子进程 + JSON Lines 解耦，不跨目录 import。
