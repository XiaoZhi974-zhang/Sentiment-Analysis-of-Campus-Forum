# 软件工程部分

本目录承载系统的后端、前端、测试与项目文档。对应知识点：软件工程方法（需求分析、结构化设计、数据库设计、测试）、Web 开发、WebSocket 实时通信、AI 代理集成。

## 模块划分

| 目录 | 职责 | 负责人 |
|---|---|---|
| `backend/` | FastAPI 后端：REST API、WebSocket、探针子进程管理、情感分析、AI 代理、预约 | 成员 4 |
| `frontend/` | 五个页面（TailAdmin 版式，本地 Tailwind + ECharts，零构建） | 成员 1 |
| `tests/` | 接口冒烟测试与浏览器验收脚本（pytest 单元测试待补充） | 各模块作者，成员 4 统筹 |
| `docs/` | 需求、架构、详细设计、测试、使用/安装文档 | 成员 4 统筹 |

## 页面规划

| 页面 | 文件 | 内容 |
|---|---|---|
| 总览 | `frontend/index.html` | 指标卡、情绪趋势、风险分布、探针控制、最新帖子 |
| 校园墙实时流 | `frontend/feed.html` | 实时帖子流、筛选与搜索、关键词与分析依据 |
| 风险预警 | `frontend/risk.html` | 风险帖子跟进、危机干预指引、高频风险词 |
| AI 心理支持 | `frontend/counsel.html` | 流式对话、快捷提问、危机转介 |
| 预约心理老师 | `frontend/appointment.html` | 老师名录、时段选择、预约记录 |

基础功能：AI 心理咨询、校园墙情感信息实时监听与分析、心理医生预约（模拟）。

## 运行

```bash
cd 软件工程/backend
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
uvicorn main:app --host 127.0.0.1 --port 8000
```

首次启动自动建库、写入演示数据，并默认拉起 `计算机网络/probe/probe.py`。
