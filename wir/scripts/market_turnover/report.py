from __future__ import annotations

from . import config
from .time_utils import isoformat_shanghai


def _yi(value):
    if value is None:
        return "N/A"
    return "%.2f亿元" % (value / config.YI_TO_CNY)


def _pct(value):
    if value is None:
        return "N/A"
    return "%.4f%%" % (value * 100)


def generate_implementation_report(summary, path=config.IMPLEMENTATION_REPORT_MD):
    weekly = summary.get("weekly_fact") or {}
    validation = summary.get("validation") or {}
    module = summary.get("module_fact") or {}
    source_validation = summary.get("source_validation") or {}
    fetch = summary.get("fetch") or {}
    freshness = validation.get("freshness") or {}
    sequence = validation.get("sequence") or {}

    lines = []
    lines.append("# A股全市场成交额 实施报告")
    lines.append("")
    lines.append("- 生成时间：%s" % isoformat_shanghai())
    lines.append("")

    lines.append("## 1. 新增和修改文件")
    lines.append("")
    lines.append("新增采集器模块 `wir/scripts/market_turnover/`：")
    for name in ("config.py", "models.py", "time_utils.py", "http_client.py", "parsers.py",
                 "fetchers.py", "aggregate.py", "raw_store.py", "storage.py", "validation.py",
                 "weekly.py", "module_facts.py", "source_validation.py", "report.py", "run.py"):
        lines.append("- `wir/scripts/market_turnover/%s`" % name)
    lines.append("")
    lines.append("新增数据/产物：")
    lines.append("- `%s`（标准化日频数据）" % config.NORMALIZED_CSV)
    lines.append("- `wir/data/raw/market_turnover/sse/`、`wir/data/raw/market_turnover/szse/`（原始响应）")
    lines.append("- `%s`（周度事实）" % config.WEEKLY_FACT_JSON)
    lines.append("- `%s`（数据源验证报告）" % config.SOURCE_VALIDATION_MD)
    lines.append("- `%s`（本报告）" % config.IMPLEMENTATION_REPORT_MD)
    lines.append("- `tests/market_turnover/`（单元测试）")
    lines.append("")
    lines.append("修改：")
    lines.append("- `%s`（新增 market_turnover 事实并重算 module_status）" % config.A_SHARE_MODULE_FACT)
    lines.append("")

    lines.append("## 2. 最终采用的数据源")
    lines.append("")
    lines.append("- 沪市：上海证券交易所「每日股票情况」官方接口（`%s`，`sqlId=%s`）"
                 % (config.SSE_URL, config.SSE_SQL_ID))
    lines.append("- 深市：深圳证券交易所「市场总貌-证券类别统计」官方报表（`%s`，`CATALOGID=%s`）"
                 % (config.SZSE_URL, config.SZSE_CATALOG_ID))
    lines.append("- 数据源验证结论：%s" % source_validation.get("overall", "N/A"))
    lines.append("")

    lines.append("## 3. 沪市和深市字段口径")
    lines.append("")
    lines.append("- 沪市：`PRODUCT_CODE=17` 股票合计 = 主板A股 + 主板B股 + 科创板；`TRADE_AMT` 为成交金额。")
    lines.append("- 深市：顶层 `lbmc=='股票'` = 主板A股 + 主板B股 + 创业板A股；`cjje` 为成交金额。")
    lines.append("- 两市均不含：北交所、港股通、基金、ETF、LOF、债券、可转债、回购、期权。")
    lines.append("- 两市各自含极小额B股；创业板计入深市股票，科创板计入沪市股票。")
    lines.append("")

    lines.append("## 4. 原始单位及转换规则")
    lines.append("")
    lines.append("- 原始单位：亿元。")
    lines.append("- 内部统一单位：人民币元。转换：1亿元 = 100,000,000元。")
    lines.append("- 全链路禁止混用元/万元/亿元；CSV 与事实层均以元存储。")
    lines.append("")

    lines.append("## 5. 数据日期范围与最新交易日")
    lines.append("")
    lines.append("- 本地记录数：%s" % validation.get("record_count", "N/A"))
    lines.append("- 本次请求交易日数：%s；新增：%s；更新：%s"
                 % (fetch.get("requested_dates", "N/A"),
                    fetch.get("stats", {}).get("added_records", "N/A") if fetch.get("stats") else "N/A",
                    fetch.get("stats", {}).get("updated_records", "N/A") if fetch.get("stats") else "N/A"))
    lines.append("- 最新交易日：%s（新鲜度：%s）"
                 % (freshness.get("latest_trade_date", "N/A"), freshness.get("freshness_status", "N/A")))
    lines.append("")

    lines.append("## 6~10. 周度指标")
    lines.append("")
    lines.append("- 周ID：%s（partial_week=%s）" % (weekly.get("week_id", "N/A"), weekly.get("partial_week")))
    lines.append("- 本周有效交易日：%s，本周日均成交额：%s"
                 % (weekly.get("current_week_trade_days", "N/A"), _yi(weekly.get("current_week_avg_amount_cny"))))
    lines.append("- 上周有效交易日：%s，上周日均成交额：%s"
                 % (weekly.get("previous_week_trade_days", "N/A"), _yi(weekly.get("previous_week_avg_amount_cny"))))
    lines.append("- 周环比（日均）：%s" % _pct(weekly.get("wow_change")))
    lines.append("- 最近20交易日均值：%s" % _yi(weekly.get("rolling_20d_avg_amount_cny")))
    lines.append("- 相对20日均值：%s" % _pct(weekly.get("vs_20d_avg")))
    lines.append("")

    lines.append("## 11. 双源或主源校验状态")
    lines.append("")
    lines.append("- 校验状态：%s" % validation.get("validation_status", "N/A"))
    lines.append("- 序列校验错误：%s" % (sequence.get("errors") or "无"))
    warns = sequence.get("warnings") or []
    lines.append("- 序列校验告警：%s" % (warns if warns else "无"))
    lines.append("- 说明：两市均为交易所官方统计（最高权威源），无同级独立第二源可按股票品种交叉校验，故为 `PRIMARY_ONLY`。")
    lines.append("")

    lines.append("## 12. A股模块事实文件状态")
    lines.append("")
    lines.append("- 模块状态：%s" % module.get("module_status", "N/A"))
    lines.append("- 说明：模块状态采用 COMPLETE/PARTIAL/FAILED 规则。有效但仅主源（PRIMARY_ONLY）的指标（如中证A500、"
                 "本成交额指标）判为 **PARTIAL 而非 FAILED**；只有当必需指标全部不可用或核心计算失败才判 FAILED。")
    lines.append("- 关于中证A500 `PRIMARY_ONLY` 是否应永久导致模块 `PARTIAL`：只要其主源数据有效，"
                 "模块应为 PARTIAL（可用但欠独立校验），不应升级为 FAILED，也不建议在无独立同级源前强升为 COMPLETE。")
    lines.append("")

    lines.append("## 13. 测试结果")
    lines.append("")
    lines.append("- 运行命令：`python3 -m unittest discover tests`")
    lines.append("- 结果见 `%s` 或运行输出。" % config.TEST_RESULTS_JSON)
    lines.append("")

    lines.append("## 14. 已知风险")
    lines.append("")
    lines.append("- 单一权威源：沪深两市各仅一个官方源，缺少同级独立交叉校验（PRIMARY_ONLY）。")
    lines.append("- 交易所接口无公开SLA，字段名/CATALOGID 若调整需同步维护；已保存原始响应与哈希以便追溯。")
    lines.append("- 无内置交易日历，新鲜度依赖工作日推断，遇节假日可能出现 UNKNOWN 状态（不误判为失败）。")
    lines.append("- B股微量计入「股票」口径；若严格只取A股需另行剔除，本版按交易所官方「股票」聚合口径。")
    lines.append("- 模块事实文件由指数采集器与本采集器共同写入；重跑指数采集器的整体重建逻辑可能覆盖本指标，"
                 "建议后续将成交额纳入统一 module facts 构建，或在指数采集之后运行本采集器的 `--update-module-facts`。")
    lines.append("")

    lines.append("## 15. 最终结论")
    lines.append("")
    lines.append("**%s**" % summary.get("final_conclusion", "N/A"))
    lines.append("")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
