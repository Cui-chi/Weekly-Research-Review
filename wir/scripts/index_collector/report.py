from __future__ import annotations

import json

from .config import IMPLEMENTATION_REPORT, TEST_RESULTS_JSON


def load_test_results():
    if not TEST_RESULTS_JSON.exists():
        return {"status": "NOT_RECORDED", "command": None, "details": "test results file not found"}
    return json.loads(TEST_RESULTS_JSON.read_text(encoding="utf-8"))


def generate_implementation_report(run_summary):
    test_results = load_test_results()
    indicator_summaries = run_summary.get("indicators", {})
    module_fact = run_summary.get("module_fact") or {}
    a500 = indicator_summaries.get("CSI_A500", {})
    csi300 = indicator_summaries.get("CSI300", {})
    conclusion = run_summary.get("final_conclusion", "CONDITIONAL_READY")
    lines = [
        "# Index Collector Implementation Report",
        "",
        "## 1. 新增和修改文件",
        "",
        "- `wir/config/index_sources.json`",
        "- `wir/scripts/index_collector/*`",
        "- `wir/data/normalized/index_daily/*.csv`",
        "- `wir/data/facts/index_weekly/*.json`",
        "- `wir/data/facts/modules/a_share_weekly.json`",
        "- `wir/data/validation/index/*.json`",
        "- `tests/index_collector/*`",
        "",
        "## 2. 沪深300是否保持正常",
        "",
        "- 状态: `%s`" % csi300.get("status"),
        "- 最新交易日: `%s`" % csi300.get("latest_primary_date"),
        "- 双源校验: `%s`" % csi300.get("validation_status"),
        "- 周涨跌幅: `%s`" % csi300.get("weekly_return"),
        "",
        "## 3. 中证A500数据源验证结果",
        "",
        "- 验证结论: `%s`" % a500.get("source_validation_result"),
        "- 东方财富返回名称: `%s`" % a500.get("remote_name"),
        "- 东方财富返回代码: `%s`" % a500.get("remote_code"),
        "",
        "## 4. 中证A500主源参数",
        "",
        "- code: `%s`" % a500.get("code"),
        "- eastmoney_secid: `%s`" % a500.get("eastmoney_secid"),
        "",
        "## 5. 中证A500备用源情况",
        "",
        "- historical_validation_status: `%s`" % a500.get("validation_status"),
        "- 说明: `%s`" % a500.get("backup_note"),
        "",
        "## 6. 本地数据日期范围",
        "",
    ]
    for indicator, item in sorted(indicator_summaries.items()):
        lines.append("- `%s`: `%s` 到 `%s`, `%s` 条" % (
            indicator,
            item.get("date_start"),
            item.get("date_end"),
            item.get("record_count"),
        ))
    lines.extend(
        [
            "",
            "## 7. 两个指数的最新交易日",
            "",
        ]
    )
    for indicator, item in sorted(indicator_summaries.items()):
        lines.append("- `%s`: `%s`" % (indicator, item.get("latest_primary_date")))
    lines.extend(["", "## 8. 两个指数的周涨跌幅", ""])
    for indicator, item in sorted(indicator_summaries.items()):
        lines.append("- `%s`: `%s`, partial_week=`%s`" % (
            indicator,
            item.get("weekly_return"),
            item.get("partial_week"),
        ))
    lines.extend(
        [
            "",
            "## 9. A股模块事实文件状态",
            "",
            "- module_status: `%s`" % module_fact.get("module_status"),
            "- week_id: `%s`" % module_fact.get("week_id"),
            "",
            "## 10. 测试执行结果",
            "",
            "- 状态: `%s`" % test_results.get("status"),
            "- 命令: `%s`" % test_results.get("command"),
            "- 详情: `%s`" % test_results.get("details"),
            "",
            "## 11. 已知风险",
            "",
            "- 中证A500当前为 `PRIMARY_ONLY`，未获得可靠历史备用源。",
            "- Yahoo `000510.SS` 可访问但历史样本不足，不用于双源通过判定。",
            "- 第一版仍未接入完整中国交易日历，节假日新鲜度判断保持保守。",
            "- 东方财富接口结构变化、字段位置变化、限频或空响应需要生产监控。",
            "",
            "## 12. 最终结论",
            "",
            "- `%s`" % conclusion,
        ]
    )
    IMPLEMENTATION_REPORT.parent.mkdir(parents=True, exist_ok=True)
    IMPLEMENTATION_REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return IMPLEMENTATION_REPORT

