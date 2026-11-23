# 网络实验材料

负责人：A

| 目录 | 内容 |
|---|---|
| `captures/` | Wireshark 抓包文件（TCP 三次握手/四次挥手、HTTP 请求响应、UDP RDT 数据帧） |
| `throughput/` | 停等 / GBN / SR 三协议的吞吐量与重传次数对比实验数据 |

## 实验计划

1. 正常网络下三协议传输同一数据集，记录耗时与重传次数
2. 故障注入（丢包率 10% / 30% / 50%）下重复实验，对比吞吐量
3. 对 SR 模式抓包，验证"仅重传缺失帧"的行为
4. 抓包分析 TCP 握手/挥手与 HTTP 缓存（304）过程

## 文件命名约定

```text
captures/tcp-handshake-2026MMDD.pcapng
captures/rdt-sr-loss30-2026MMDD.pcapng
throughput/compare-loss{rate}-2026MMDD.csv
```
