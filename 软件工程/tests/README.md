# 测试（tests）

负责人：D 统筹，各模块作者编写本模块测试用例。

| 文件（规划） | 覆盖内容 |
|---|---|
| `test_sentiment.py` | 情感分析打分、标签、关键词 |
| `test_risk_monitor.py` | 心理风险评分规则、预警生成 |
| `test_api.py` | REST 接口功能与参数校验 |
| `test_http_client.py`（放计算机网络部分） | 断点续传、ETag/304、退避重试 |
| `test_rdt.py`（放计算机网络部分） | 三协议可靠性、CRC、窗口、重传 |

## 运行

```text
pytest -v
```

## 测试记录要求

测试用例与结果同步登记到 `软件工程/docs/05-测试报告.md` 的功能/性能/接口测试记录表。
