from __future__ import annotations

import json

from .config import (
    EASTMONEY_PARAMS,
    EASTMONEY_URL,
    IMPLEMENTATION_REPORT,
    NORMALIZED_CSV,
    TEST_RESULTS_JSON,
    VALIDATION_JSON,
    WEEKLY_FACT_JSON,
    YAHOO_URL,
)


def load_test_results():
    if not TEST_RESULTS_JSON.exists():
        return {"status": "NOT_RECORDED", "details": "test results file not found"}
    return json.loads(TEST_RESULTS_JSON.read_text(encoding="utf-8"))


def generate_implementation_report(summary, path=IMPLEMENTATION_REPORT):
    path.parent.mkdir(parents=True, exist_ok=True)
    test_results = load_test_results()
    date_range = summary.get("local_date_range") or {}
    weekly = summary.get("weekly_fact") or {}
    validation = summary.get("validation") or {}
    cross = validation.get("cross_source") or {}
    freshness = validation.get("freshness") or {}
    conclusion = summary.get("final_conclusion", "CONDITIONAL_READY")
    lines = [
        "# CSI300 Formal Collector Implementation Report",
        "",
        "## 1. 新增和修改的文件",
        "",
        "- `wir/scripts/csi300/*`",
        "- `wir/data/raw/csi300/*`",
        "- `wir/data/normalized/csi300_daily.csv`",
        "- `wir/data/validation/csi300_validation.json`",
        "- `wir/data/facts/csi300_weekly.json`",
        "- `tests/csi300/*`",
        "",
        "## 2. 使用的数据源和参数",
        "",
        "- 东方财富主源: `%s`" % EASTMONEY_URL,
        "- 东方财富固定参数: `%s`" % json.dumps(EASTMONEY_PARAMS, ensure_ascii=False, sort_keys=True),
        "- Yahoo历史校验源: `%s`" % YAHOO_URL,
        "- Yahoo用途: 仅校验共同交易日收盘价，不作为最新行情自动备用源。",
        "",
        "## 3. 本地数据日期范围",
        "",
        "- 开始日期: `%s`" % date_range.get("start"),
        "- 结束日期: `%s`" % date_range.get("end"),
        "- 本地记录数: `%s`" % summary.get("local_records"),
        "",
        "## 4. 本次新增记录数",
        "",
        "- 新增记录数: `%s`" % summary.get("added_records"),
        "- 更新记录数: `%s`" % summary.get("updated_records"),
        "",
        "## 5. 最新主源日期",
        "",
        "- `%s`" % freshness.get("latest_primary_date"),
        "",
        "## 6. Yahoo最新日期",
        "",
        "- `%s`" % cross.get("backup_latest_date"),
        "",
        "## 7. 主源新鲜度",
        "",
        "- 状态: `%s`" % freshness.get("freshness_status"),
        "- 原因: %s" % freshness.get("freshness_reason"),
        "",
        "## 8. 双源校验状态",
        "",
        "- 状态: `%s`" % cross.get("validation_status"),
        "- 共同交易日数量: `%s`" % cross.get("common_dates_count"),
        "- 最大收盘价差异: `%s`" % cross.get("max_close_diff_pct"),
        "- 平均收盘价差异: `%s`" % cross.get("avg_close_diff_pct"),
        "- 失败日期: `%s`" % cross.get("failed_dates"),
        "",
        "## 9. 周涨跌幅结果",
        "",
        "- 周ID: `%s`" % weekly.get("week_id"),
        "- 本周使用日期: `%s`" % weekly.get("current_week_last_trade_date"),
        "- 上周使用日期: `%s`" % weekly.get("previous_week_last_trade_date"),
        "- 周涨跌幅: `%s`" % weekly.get("weekly_return"),
        "- partial_week: `%s`" % weekly.get("partial_week"),
        "",
        "## 10. 所有测试执行结果",
        "",
        "- 状态: `%s`" % test_results.get("status"),
        "- 命令: `%s`" % test_results.get("command"),
        "- 详情: `%s`" % test_results.get("details"),
        "",
        "## 11. 已知风险",
        "",
        "- 东方财富与 Yahoo 都不是官方权威源。",
        "- 第一版未接入完整中国交易日历，节假日新鲜度判断保持保守。",
        "- Yahoo 可能滞后、限频或地区不可用，仅作为历史共同交易日校验源。",
        "- 东方财富接口结构或字段位置变化会导致采集失败，需要生产监控。",
        "- 极端行情告警只标记风险，不自动修正数据。",
        "",
        "## 12. 是否满足下一阶段条件",
        "",
        "- 最终结论: `%s`" % conclusion,
        "",
        "## 输出文件",
        "",
        "- 标准化数据: `%s`" % NORMALIZED_CSV,
        "- 校验结果: `%s`" % VALIDATION_JSON,
        "- 周度事实: `%s`" % WEEKLY_FACT_JSON,
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path

