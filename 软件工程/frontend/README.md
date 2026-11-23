# 前端网页（frontend）

负责人：C ｜ 技术栈：原生 HTML + Tailwind CDN + ECharts CDN（零构建）

## 页面清单

| 页面 | 文件 | 核心内容 |
|---|---|---|
| 情感总览 | `index.html` | 情感趋势折线、正/中/负分布饼图、词云、负面热帖 Top10 |
| 采集控制台 | `console.html` | 任务启动/暂停/恢复、协议模式（HTTP/停等/GBN/SR）、丢包率滑杆、实时进度 |
| 协议可视化 | `protocol.html` | 滑动窗口动画、seq/ACK/超时重传时间线、三协议吞吐量对比 |
| 帖子详情 | `post.html` | 原文、情感分数、关键词高亮 |
| 心理监督看板 | `risk.html` | 风险用户列表、预警详情、处置状态（对接线上心理系统） |

## 依赖约定

- Tailwind：`https://cdn.tailwindcss.com`
- ECharts：`https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js`
- 图标（如需）：`https://cdn.jsdelivr.net/npm/font-awesome@4.7.0/css/font-awesome.min.css`

## 与后端通信

- REST：`http://localhost:8000/api/...`
- WebSocket：`ws://localhost:8000/ws/progress`，消息格式见接口契约

（待实现）
