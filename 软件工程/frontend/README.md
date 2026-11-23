# 前端网页（frontend）

负责人：成员 1 ｜ 技术栈：原生 HTML + Tailwind CDN + ECharts CDN（零构建）

## 页面清单

| 页面 | 文件 | 核心内容 |
|---|---|---|
| 情感总览 | `index.html` | 情感趋势折线、正/中/负分布饼图、词云、负面热帖 Top10 |
| 采集控制台 | `console.html` | 任务启动/暂停/恢复、协议模式（停等/GBN/SR）、丢包率滑杆、实时进度 |
| 协议可视化 | `protocol.html` | 滑动窗口动画、seq/ACK/超时重传/CRC 失败时间线、本次传输统计 |
| 帖子详情 | `post.html` | 原文、情感分数、关键词高亮 |
| 心理监督看板 | `risk.html` | 风险用户列表、预警详情、处置状态 |
| 心理咨询 | `counsel.html` | 对话 UI、流式输出、危机关键词转介提示 |

## Agent（`js/agents/`）

| 文件（规划） | 职责 |
|---|---|
| `state_agent.js` | 心理状态分析：文本 → 调后端 AI 代理 → 输出 `{sentiment, risk_level, keywords, reason}`，并 POST 结果入库 |
| `counsel_agent.js` | 心理咨询：对话上下文、系统提示词、危机关键词识别与转介 |
| `fallback.js` | 本地关键词规则兜底：API 失败或离线时给出基础评分，保证演示不中断 |

所有 agent 请求统一走 `POST /api/ai/chat`，前端不保存 API Key。

## 依赖约定

- Tailwind：`https://cdn.tailwindcss.com`
- ECharts：`https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js`
- 图标（如需）：`https://cdn.jsdelivr.net/npm/font-awesome@4.7.0/css/font-awesome.min.css`

## 与后端通信

- REST：`http://localhost:8000/api/...`
- WebSocket：`ws://localhost:8000/ws/progress`
- AI：`POST http://localhost:8000/api/ai/chat`（流式）

（待实现）
