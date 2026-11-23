# 软件工程部分

本目录承载系统的后端、前端、测试与项目文档。对应知识点：软件工程方法（需求分析、结构化设计、UML、设计模式）、Web 开发、WebSocket 实时通信、情感分析与心理风险监测。

## 模块划分

| 目录 | 职责 | 负责人 |
|---|---|---|
| `backend/` | FastAPI 后端：REST API、WebSocket、任务编排、SQLAlchemy、情感分析服务 | B |
| `backend/services/sentiment.py` | 情感分析：jieba + SnowNLP + 校园词典增强 | D |
| `backend/services/risk_monitor.py` | 心理风险监测：用户维度聚合、危机关键词、预警规则 | D |
| `frontend/` | 五个网页页面（Tailwind + ECharts，CDN 引入） | C |
| `tests/` | pytest 单元测试与集成测试 | D |
| `docs/` | 需求、架构、详细设计、测试、使用/安装文档 | D 统筹 |

## 页面规划

| 页面 | 文件 | 内容 |
|---|---|---|
| 情感总览 | `frontend/index.html` | 情感趋势折线、正/中/负分布、词云、负面热帖 Top10 |
| 采集控制台 | `frontend/console.html` | 启动/暂停/恢复任务、协议模式选择、故障参数、实时进度 |
| 协议可视化 | `frontend/protocol.html` | 滑动窗口动画、seq/ACK/重传时间线、三协议对比图 |
| 帖子详情 | `frontend/post.html` | 原文、情感分数、关键词高亮 |
| 心理监督看板 | `frontend/risk.html` | 心理风险用户列表、预警详情、处置状态（对接线上心理系统） |

## 运行

```text
cd 软件工程/backend
uvicorn main:app --host 0.0.0.0 --port 8000
```

（待实现）
