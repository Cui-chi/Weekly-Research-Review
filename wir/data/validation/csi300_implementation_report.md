# CSI300 Formal Collector Implementation Report

## 1. 新增和修改的文件

- `wir/scripts/csi300/*`
- `wir/data/raw/csi300/*`
- `wir/data/normalized/csi300_daily.csv`
- `wir/data/validation/csi300_validation.json`
- `wir/data/facts/csi300_weekly.json`
- `tests/csi300/*`

## 2. 使用的数据源和参数

- 东方财富主源: `https://push2his.eastmoney.com/api/qt/stock/kline/get`
- 东方财富固定参数: `{"end": "20500101", "fields1": "f1,f2,f3,f4,f5,f6", "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61", "fqt": "0", "iscca": "1", "klt": "101", "secid": "1.000300"}`
- Yahoo历史校验源: `https://query1.finance.yahoo.com/v8/finance/chart/000300.SS`
- Yahoo用途: 仅校验共同交易日收盘价，不作为最新行情自动备用源。

## 3. 本地数据日期范围

- 开始日期: `2025-12-01`
- 结束日期: `2026-07-08`
- 本地记录数: `145`

## 4. 本次新增记录数

- 新增记录数: `0`
- 更新记录数: `0`

## 5. 最新主源日期

- `2026-07-08`

## 6. Yahoo最新日期

- `2026-07-03`

## 7. 主源新鲜度

- 状态: `FRESH`
- 原因: weekday; latest primary date is today

## 8. 双源校验状态

- 状态: `PASS_WITH_STALE_BACKUP`
- 共同交易日数量: `20`
- 最大收盘价差异: `4.4131890043042726e-08`
- 平均收盘价差异: `2.2885494203768064e-08`
- 失败日期: `[]`

## 9. 周涨跌幅结果

- 周ID: `2026-W28`
- 本周使用日期: `2026-07-08`
- 上周使用日期: `2026-07-03`
- 周涨跌幅: `-0.0077837002831375735`
- partial_week: `True`

## 10. 所有测试执行结果

- 状态: `PASS`
- 命令: `python3 -m unittest discover tests/csi300`
- 详情: `Ran 25 tests in 0.011s; OK`

## 11. 已知风险

- 东方财富与 Yahoo 都不是官方权威源。
- 第一版未接入完整中国交易日历，节假日新鲜度判断保持保守。
- Yahoo 可能滞后、限频或地区不可用，仅作为历史共同交易日校验源。
- 东方财富接口结构或字段位置变化会导致采集失败，需要生产监控。
- 极端行情告警只标记风险，不自动修正数据。

## 12. 是否满足下一阶段条件

- 最终结论: `READY_FOR_WIR_FACT_LAYER`

## 输出文件

- 标准化数据: `/Users/cuichi/Documents/WIR/wir/data/normalized/csi300_daily.csv`
- 校验结果: `/Users/cuichi/Documents/WIR/wir/data/validation/csi300_validation.json`
- 周度事实: `/Users/cuichi/Documents/WIR/wir/data/facts/csi300_weekly.json`
