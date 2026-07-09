from __future__ import annotations

import argparse
import json
import sys
from datetime import timedelta

from . import config
from .aggregate import combine_daily
from .fetchers import fetch_sse_amount, fetch_szse_amount
from .report import generate_implementation_report
from .source_validation import run_source_validation
from .storage import latest_date, merge_records, read_daily_csv, write_daily_csv
from .time_utils import is_after_close, isoformat_shanghai, now_shanghai
from .validation import (
    derive_validation_status,
    evaluate_freshness,
    mark_validation_status,
    validate_series,
)
from .weekly import generate_weekly_fact


def _write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")


def _business_days(start, end):
    days = []
    current = start
    while current <= end:
        if current.weekday() < 5:
            days.append(current)
        current += timedelta(days=1)
    return days


def run_fetch(days=45):
    current_time = now_shanghai()
    today = current_time.date()
    start = today - timedelta(days=days)
    existing = read_daily_csv()
    local_latest = latest_date(existing)

    candidate_dates = _business_days(start, today)
    # Avoid pulling an unsettled 'today' before the market has closed.
    if candidate_dates and candidate_dates[-1] == today:
        if today.weekday() < 5 and not is_after_close(current_time):
            candidate_dates = candidate_dates[:-1]

    fetched_at = isoformat_shanghai(current_time)
    sse_amounts = []
    szse_amounts = []
    errors = []
    for d in candidate_dates:
        iso = d.strftime("%Y-%m-%d")
        try:
            sse = fetch_sse_amount(iso)
        except Exception as exc:
            sse = None
            errors.append("sse %s: %s" % (iso, exc))
        try:
            szse = fetch_szse_amount(iso)
        except Exception as exc:
            szse = None
            errors.append("szse %s: %s" % (iso, exc))
        if sse is not None:
            sse_amounts.append(sse)
        if szse is not None:
            szse_amounts.append(szse)

    fresh_records = mark_validation_status(combine_daily(sse_amounts, szse_amounts, fetched_at))
    series_result = validate_series(fresh_records, previous_latest_date=local_latest)
    if series_result["errors"]:
        raise RuntimeError("fetched series validation failed: %s" % "; ".join(series_result["errors"]))

    merged, stats = merge_records(existing, fresh_records)
    merged = mark_validation_status(merged)
    merged_result = validate_series(merged)
    if merged_result["errors"]:
        raise RuntimeError("merged series validation failed: %s" % "; ".join(merged_result["errors"]))
    write_daily_csv(merged)
    return {
        "records": merged,
        "stats": stats,
        "warnings": series_result["warnings"] + merged_result["warnings"],
        "fetch_errors": errors,
        "requested_dates": len(candidate_dates),
    }


def run_validate(records=None):
    records = records if records is not None else read_daily_csv()
    freshness = evaluate_freshness(records)
    sequence = validate_series(records)
    validation_status = derive_validation_status(records, backup_available=False)
    payload = {
        "indicator": config.INDICATOR,
        "name": config.INDICATOR_NAME,
        "asset_module": config.ASSET_MODULE,
        "record_count": len(records),
        "sequence": sequence,
        "freshness": freshness,
        "validation_status": validation_status,
        "checked_at": isoformat_shanghai(),
    }
    _write_json(config.VALIDATION_JSON, payload)
    return payload


def run_generate_weekly(records=None, validation=None):
    records = records if records is not None else read_daily_csv()
    if validation is None:
        validation = json.loads(config.VALIDATION_JSON.read_text(encoding="utf-8"))
    weekly = generate_weekly_fact(records, validation["freshness"], validation["validation_status"])
    _write_json(config.WEEKLY_FACT_JSON, weekly)
    return weekly


def run_update_module_facts(weekly=None):
    # The turnover collector no longer writes the module file directly. It only
    # maintains its own single-indicator fact (a_share_turnover_weekly.json).
    # The unified builder reads all single-indicator facts and writes the module.
    from wir.scripts.module_facts.a_share_builder import assemble as _assemble_module
    from wir.scripts.module_facts.storage import write_module_facts_atomic

    module, _meta = _assemble_module(config.ASSET_MODULE)
    path = write_module_facts_atomic(module, module=config.ASSET_MODULE)
    return module, path


def _yi(value):
    if value is None:
        return "None"
    return "%.2f亿元" % (value / config.YI_TO_CNY)


def print_summary(records, validation, weekly, module):
    latest = weekly["latest_trade_date"]
    latest_record = next((r for r in records if r.date == latest), None)
    print("沪市最新日期：%s" % latest)
    print("深市最新日期：%s" % latest)
    print("沪市成交额：%s" % _yi(latest_record.sse_stock_amount_cny if latest_record else None))
    print("深市成交额：%s" % _yi(latest_record.szse_stock_amount_cny if latest_record else None))
    print("合计成交额：%s" % _yi(latest_record.total_a_share_amount_cny if latest_record else None))
    print("本周日均成交额：%s" % _yi(weekly["current_week_avg_amount_cny"]))
    print("上周日均成交额：%s" % _yi(weekly["previous_week_avg_amount_cny"]))
    wow = weekly["wow_change"]
    print("周环比：%s" % ("%.4f%%" % (wow * 100) if wow is not None else "None"))
    print("20日均值：%s" % _yi(weekly["rolling_20d_avg_amount_cny"]))
    vs20 = weekly["vs_20d_avg"]
    print("相对20日均值：%s" % ("%.4f%%" % (vs20 * 100) if vs20 is not None else "None"))
    print("partial_week：%s" % weekly["partial_week"])
    print("数据状态：%s" % weekly["data_status"])
    print("校验状态：%s" % weekly["historical_validation_status"])
    print("模块状态：%s" % (module.get("module_status") if module else "N/A"))
    print("输出文件路径：%s" % config.NORMALIZED_CSV)
    print("             %s" % config.WEEKLY_FACT_JSON)
    print("             %s" % config.A_SHARE_MODULE_FACT)


def build_run_summary(fetch_result, validation, weekly, module, source_validation):
    validation_status = weekly["historical_validation_status"] if weekly else None
    module_status = module.get("module_status") if module else None
    if source_validation and source_validation.get("overall") == "FAIL":
        conclusion = "NOT_READY"
    elif validation_status in ("FAIL", "UNAVAILABLE") or module_status == "FAILED":
        conclusion = "NOT_READY"
    elif validation_status == "PRIMARY_ONLY" or module_status == "PARTIAL":
        conclusion = "CONDITIONAL_READY"
    else:
        conclusion = "READY_FOR_A_SHARE_FACT_LAYER"
    return {
        "fetch": {k: v for k, v in (fetch_result or {}).items() if k != "records"},
        "validation": validation,
        "weekly_fact": weekly,
        "module_fact": module,
        "source_validation": source_validation,
        "final_conclusion": conclusion,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="A-share market turnover collector for WIR")
    parser.add_argument("--validate-source", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--validate", action="store_true")
    parser.add_argument("--generate-weekly", action="store_true")
    parser.add_argument("--update-module-facts", action="store_true")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--days", type=int, default=45)
    args = parser.parse_args(argv)
    if not any([args.validate_source, args.fetch, args.validate, args.generate_weekly,
                args.update_module_facts, args.all]):
        parser.error("at least one action flag is required")

    source_validation = None
    fetch_result = None
    validation = None
    weekly = None
    module = None

    if args.all or args.validate_source:
        source_validation = run_source_validation()
        print("数据源验证结论：%s -> %s" % (source_validation["overall"], config.SOURCE_VALIDATION_MD))

    if args.all or args.fetch:
        fetch_result = run_fetch(days=args.days)
        if fetch_result["fetch_errors"]:
            print("采集告警：%s" % "; ".join(fetch_result["fetch_errors"][:5]))

    records = fetch_result["records"] if fetch_result else None
    if args.all or args.validate:
        validation = run_validate(records)
    if args.all or args.generate_weekly:
        weekly = run_generate_weekly(records, validation)
    if args.all or args.update_module_facts:
        module, _ = run_update_module_facts(weekly)

    if args.all:
        summary = build_run_summary(fetch_result, validation, weekly, module, source_validation)
        generate_implementation_report(summary)
        print_summary(read_daily_csv() if records is None else records, validation, weekly, module)
        print("最终判定：%s" % summary["final_conclusion"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
