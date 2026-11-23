# 软件工程部分

本目录承载系统的后端、前端、测试与项目文档。对应知识点：软件工程方法（需求分析、结构化设计、UML、设计模式）、Web 开发、WebSocket 实时通信、前端 AI agent 集成。

## 模块划分

| 目录 | 职责 | 负责人 |
|---|---|---|
| `backend/` | FastAPI 后端：REST API、WebSocket、任务编排、AI API 代理、SQLAlchemy | 成员 4 |
| `frontend/` | 六个网页页面（Tailwind + ECharts，CDN 引入） | 成员 1 |
| `frontend/js/agents/` | 心理状态分析 agent、心理咨询 agent（前端实现） | 成员 1 |
| `tests/` | pytest 单元测试与集成测试 | 各模块作者，成员 4 统筹 |
| `docs/` | 需求、架构、详细设计、测试、使用/安装文档 | 成员 4 统筹 |

## 页面规划

| 页面 | 文件 | 内容 |
|---|---|---|
| 情感总览 | `frontend/index.html` | 情感趋势折线、正/中/负分布、词云、负面热帖 Top10 |
| 采集控制台 | `frontend/console.html` | 任务操作、协议模式切换（停等/GBN/SR）、丢包率滑杆、实时进度 |
| 协议可视化 | `frontend/protocol.html` | 滑动窗口动画、seq/ACK/重传时间线、本次传输统计 |
| 帖子详情 | `frontend/post.html` | 原文、情感分数、关键词高亮 |
| 心理监督看板 | `frontend/risk.html` | 风险用户列表、预警详情、处置状态 |
| 心理咨询 | `frontend/counsel.html` | 对话 UI、流式输出、危机关键词转介提示 |

## 运行

```text
cd 软件工程/backend
uvicorn main:app --host 0.0.0.0 --port 8000
```

（待实现）
