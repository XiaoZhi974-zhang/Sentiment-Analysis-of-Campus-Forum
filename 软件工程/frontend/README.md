# 前端网页（frontend）

负责人：成员 1 ｜ 版式：参考 TailAdmin v2.5.1 ｜ 技术栈：原生 HTML + 本地 Tailwind + 本地 ECharts（零构建）

登录前入口：`index.html` 托管同源 `landing.html`，提供樱花背景、落花与自动圆轨道；按钮通过校验后的消息桥打开原有登录/注册表单，认证复用 `/api/auth/*`。退出返回展示页，已有会话恢复原角色主页；轮播为公开演示界面。

## 页面清单

| 页面 | 文件 | 核心内容 |
|---|---|---|
| 总览 | `index.html` | 欢迎区、4 个指标卡、12 小时情绪趋势、风险分布环图、探针控制、最新帖子 |
| 校园墙实时流 | `feed.html` | 情感/风险/来源筛选、搜索、WebSocket 实时插入新帖、关键词与分析依据 |
| 风险预警 | `risk.html` | 高/中风险列表、标记已处理、危机干预指引、高频风险词 |
| 深度分析 | `analysis.html` | 新建/取消任务、SSE 进度与 Agent 时间线、分章节报告与 ECharts 图表、历史回看 |
| AI 心理支持 | `counsel.html` | 流式对话、快捷提问、危机横幅与热线、AI 模式状态 |
| 预约心理老师 | `appointment.html` | 老师卡片、可预约时段、预约表单、我的预约 |

管理员总览新增 `network-monitor.js/css`：10秒间隔检测 `/api/network/ping`，4秒超时，最近5分钟内存趋势；后台/离开工作台停止请求与检测连接。详情复用探针状态与管理员 WebSocket。

网络监测扩展：管理员工作台与中台总览共用 network-monitor.js/css，独立展示论坛数据源采集统计、WebSocket心跳RTT与重连次数。数据源样本仅为本页观测，未启动探针不判为网络故障。

## 公共代码

| 文件 | 职责 |
|---|---|
| `js/app.js` | 注入侧边栏/顶栏壳、暗色模式、Toast、API 封装、WebSocket 重连、探针状态、风险角标 |
| `js/tailwind-config.js` | TailAdmin 品牌色（`brand-500 = #465fff`）、`boxdark` 容器色、字体与阴影 |
| `css/app.css` | 导航项、滚动条、帖子进入动画、聊天样式、时段按钮 |
| `js/home.js` / `feed.js` / `risk.js` / `counsel.js` / `appointment.js` | 各页面逻辑 |
| `js/analysis.js` | 深度分析页：建任务、`EventSource` 订阅进度、时间线与历史列表、断线恢复 |
| `js/report-render.js` | 把报告 IR 渲染为章节 DOM，按白名单映射 ECharts 图表，主题切换与窗口缩放重绘 |

`vendor/` 内置 `tailwind.js` 与 `echarts.min.js`，不依赖外网 CDN，断网也能演示。

## 与后端通信

- REST：同源 `/api/...`（后端同时托管本目录）
- WebSocket：`ws://<host>/ws/feed`
- 事件：`post`（新帖子）、`status`（探针轮询状态）、`probe`（启停）、`error`（抓取异常）
- SSE：`POST /api/ai/chat`（对话流）、`GET /api/analysis/{id}/stream`（分析进度，命名事件 + `Last-Event-ID` 回放）

## 启动

```bash
cd 软件工程/backend
uvicorn main:app --host 127.0.0.1 --port 8000
# 浏览器打开 http://127.0.0.1:8000/
```

> 与 v3.1 的差异：原规划的前端 `js/agents/` 目录不再使用。实时探针的帖子由后端统一做情感分析；
> 心理对话仍由前端发起，经 `POST /api/ai/chat` 走后端 AI 代理，密钥不出服务器。
> 深度分析页只做展示与事件订阅，Agent 编排与报告生成全部在后端完成；页面明确标注「仅站内数据，非医学诊断」。

## 版本更新记录

| 版本号 | 维护者 | 维护日期 | 维护纪要 |
| V1.0 | Codex | 2026-11-30 | 新增登录前展示与真实认证流程衔接 |

| V1.1 | Codex | 2026-11-30 | 新增管理员网络状态卡片及资源 |

| V1.2 | Codex | 2026-11-30 | 采集与实时推送独立监测卡片和中台入口 |
