# A股全市场成交额 实施报告

- 生成时间：2026-07-08T13:42:46.301983+08:00

## 1. 新增和修改文件

新增采集器模块 `wir/scripts/market_turnover/`：
- `wir/scripts/market_turnover/config.py`
- `wir/scripts/market_turnover/models.py`
- `wir/scripts/market_turnover/time_utils.py`
- `wir/scripts/market_turnover/http_client.py`
- `wir/scripts/market_turnover/parsers.py`
- `wir/scripts/market_turnover/fetchers.py`
- `wir/scripts/market_turnover/aggregate.py`
- `wir/scripts/market_turnover/raw_store.py`
- `wir/scripts/market_turnover/storage.py`
- `wir/scripts/market_turnover/validation.py`
- `wir/scripts/market_turnover/weekly.py`
- `wir/scripts/market_turnover/module_facts.py`
- `wir/scripts/market_turnover/source_validation.py`
- `wir/scripts/market_turnover/report.py`
- `wir/scripts/market_turnover/run.py`

新增数据/产物：
- `/Users/cuichi/Documents/WIR/wir/data/normalized/market_turnover/a_share_daily.csv`（标准化日频数据）
- `wir/data/raw/market_turnover/sse/`、`wir/data/raw/market_turnover/szse/`（原始响应）
- `/Users/cuichi/Documents/WIR/wir/data/facts/market/a_share_turnover_weekly.json`（周度事实）
- `/Users/cuichi/Documents/WIR/wir/data/validation/turnover/a_share_turnover_source_validation.md`（数据源验证报告）
- `/Users/cuichi/Documents/WIR/wir/data/validation/turnover/a_share_turnover_implementation_report.md`（本报告）
- `tests/market_turnover/`（单元测试）

修改：
- `/Users/cuichi/Documents/WIR/wir/data/facts/modules/a_share_weekly.json`（新增 market_turnover 事实并重算 module_status）

## 2. 最终采用的数据源

- 沪市：上海证券交易所「每日股票情况」官方接口（`http://query.sse.com.cn/commonQuery.do`，`sqlId=COMMON_SSE_SJ_GPSJ_CJGK_MRGK_C`）
- 深市：深圳证券交易所「市场总貌-证券类别统计」官方报表（`http://www.szse.cn/api/report/ShowReport/data`，`CATALOGID=1803_sczm`）
- 数据源验证结论：PASS

## 3. 沪市和深市字段口径

- 沪市：`PRODUCT_CODE=17` 股票合计 = 主板A股 + 主板B股 + 科创板；`TRADE_AMT` 为成交金额。
- 深市：顶层 `lbmc=='股票'` = 主板A股 + 主板B股 + 创业板A股；`cjje` 为成交金额。
- 两市均不含：北交所、港股通、基金、ETF、LOF、债券、可转债、回购、期权。
- 两市各自含极小额B股；创业板计入深市股票，科创板计入沪市股票。

## 4. 原始单位及转换规则

- 原始单位：亿元。
- 内部统一单位：人民币元。转换：1亿元 = 100,000,000元。
- 全链路禁止混用元/万元/亿元；CSV 与事实层均以元存储。

## 5. 数据日期范围与最新交易日

- 本地记录数：31
- 本次请求交易日数：32；新增：31；更新：0
- 最新交易日：2026-07-07（新鲜度：FRESH）

## 6~10. 周度指标

- 周ID：2026-W28（partial_week=True）
- 本周有效交易日：2，本周日均成交额：28398.90亿元
- 上周有效交易日：5，上周日均成交额：34198.76亿元
- 周环比（日均）：-16.9593%
- 最近20交易日均值：31974.16亿元
- 相对20日均值：-11.1817%

## 11. 双源或主源校验状态

- 校验状态：PRIMARY_ONLY
- 序列校验错误：无
- 序列校验告警：无
- 说明：两市均为交易所官方统计（最高权威源），无同级独立第二源可按股票品种交叉校验，故为 `PRIMARY_ONLY`。

## 12. A股模块事实文件状态

- 模块状态：PARTIAL
- 说明：模块状态采用 COMPLETE/PARTIAL/FAILED 规则。有效但仅主源（PRIMARY_ONLY）的指标（如中证A500、本成交额指标）判为 **PARTIAL 而非 FAILED**；只有当必需指标全部不可用或核心计算失败才判 FAILED。
- 关于中证A500 `PRIMARY_ONLY` 是否应永久导致模块 `PARTIAL`：只要其主源数据有效，模块应为 PARTIAL（可用但欠独立校验），不应升级为 FAILED，也不建议在无独立同级源前强升为 COMPLETE。

## 13. 测试结果

- 运行命令：`python3 -m unittest discover tests`
- 结果见 `/Users/cuichi/Documents/WIR/wir/data/validation/turnover/a_share_turnover_test_results.json` 或运行输出。

## 14. 已知风险

- 单一权威源：沪深两市各仅一个官方源，缺少同级独立交叉校验（PRIMARY_ONLY）。
- 交易所接口无公开SLA，字段名/CATALOGID 若调整需同步维护；已保存原始响应与哈希以便追溯。
- 无内置交易日历，新鲜度依赖工作日推断，遇节假日可能出现 UNKNOWN 状态（不误判为失败）。
- B股微量计入「股票」口径；若严格只取A股需另行剔除，本版按交易所官方「股票」聚合口径。
- 模块事实文件由指数采集器与本采集器共同写入；重跑指数采集器的整体重建逻辑可能覆盖本指标，建议后续将成交额纳入统一 module facts 构建，或在指数采集之后运行本采集器的 `--update-module-facts`。

## 15. 最终结论

**CONDITIONAL_READY**

