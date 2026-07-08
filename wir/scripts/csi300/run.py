from __future__ import annotations

import argparse
import json
import sys

from .config import NORMALIZED_CSV, VALIDATION_JSON, WEEKLY_FACT_JSON
from .cross_source import validate_against_yahoo
from .fetchers import fetch_eastmoney, fetch_yahoo
from .report import generate_implementation_report
from .storage import latest_date, merge_bars, read_daily_csv, write_daily_csv
from .time_utils import parse_date
from .validation import evaluate_freshness, mark_validation_status, validate_series
from .weekly import generate_weekly_fact


def _write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")


def run_fetch():
    existing = read_daily_csv()
    local_latest = latest_date(existing)
    start_date = parse_date(local_latest) if local_latest else None
    fetched = fetch_eastmoney(start_date=start_date)
    bars = mark_validation_status(fetched["bars"])
    series_result = validate_series(bars, previous_latest_date=local_latest)
    if series_result["errors"]:
        raise RuntimeError("primary series validation failed: %s" % "; ".join(series_result["errors"]))
    merged, stats = merge_bars(existing, bars)
    merged_result = validate_series(merged)
    if merged_result["errors"]:
        raise RuntimeError("merged series validation failed: %s" % "; ".join(merged_result["errors"]))
    write_daily_csv(merged)
    return {
        "fetch": fetched,
        "stats": stats,
        "warnings": series_result["warnings"] + merged_result["warnings"],
        "bars": merged,
    }


def run_validate(primary_bars=None):
    primary_bars = primary_bars or read_daily_csv()
    yahoo_error = None
    yahoo_bars = []
    try:
        yahoo_result = fetch_yahoo(days=60)
        yahoo_bars = mark_validation_status(yahoo_result["bars"])
    except Exception as exc:
        yahoo_error = str(exc)
    cross = validate_against_yahoo(primary_bars, yahoo_bars)
    if yahoo_error:
        cross["yahoo_error"] = yahoo_error
    freshness = evaluate_freshness(primary_bars, yahoo_bars)
    sequence = validate_series(primary_bars)
    payload = {
        "primary_sequence": sequence,
        "freshness": freshness,
        "cross_source": cross,
    }
    _write_json(VALIDATION_JSON, payload)
    return payload


def run_generate_weekly(primary_bars=None, validation=None):
    primary_bars = primary_bars or read_daily_csv()
    validation = validation or json.loads(VALIDATION_JSON.read_text(encoding="utf-8"))
    weekly = generate_weekly_fact(primary_bars, validation["freshness"], validation["cross_source"])
    _write_json(WEEKLY_FACT_JSON, weekly)
    return weekly


def build_summary(fetch_result, validation, weekly):
    bars = fetch_result["bars"] if fetch_result and fetch_result.get("bars") else read_daily_csv()
    stats = fetch_result.get("stats", {}) if fetch_result else {}
    dates = [bar.date for bar in bars]
    cross_status = validation["cross_source"]["validation_status"]
    freshness_status = validation["freshness"]["freshness_status"]
    if cross_status in ("FAIL", "UNAVAILABLE") or freshness_status == "STALE":
        conclusion = "CONDITIONAL_READY"
    else:
        conclusion = "READY_FOR_WIR_FACT_LAYER"
    return {
        "added_records": stats.get("added_records", 0),
        "updated_records": stats.get("updated_records", 0),
        "local_records": len(bars),
        "local_date_range": {"start": min(dates) if dates else None, "end": max(dates) if dates else None},
        "validation": validation,
        "weekly_fact": weekly,
        "final_conclusion": conclusion,
    }


def print_summary(summary):
    validation = summary["validation"]
    weekly = summary["weekly_fact"]
    print("主源采集：成功")
    print("新增记录数：%s" % summary["added_records"])
    print("更新记录数：%s" % summary["updated_records"])
    print("最新交易日：%s" % validation["freshness"]["latest_primary_date"])
    print("主源新鲜度：%s" % validation["freshness"]["freshness_status"])
    print("Yahoo校验状态：%s" % validation["cross_source"]["validation_status"])
    print("周涨跌幅：%.8f" % weekly["weekly_return"])
    print("partial_week：%s" % weekly["partial_week"])
    print("输出文件位置：%s, %s, %s" % (NORMALIZED_CSV, VALIDATION_JSON, WEEKLY_FACT_JSON))


def main(argv=None):
    parser = argparse.ArgumentParser(description="CSI300 formal collector for WIR")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--validate", action="store_true")
    parser.add_argument("--generate-weekly", action="store_true")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args(argv)
    if not any([args.fetch, args.validate, args.generate_weekly, args.all]):
        parser.error("one of --fetch, --validate, --generate-weekly, --all is required")
    fetch_result = None
    validation = None
    weekly = None
    if args.all or args.fetch:
        fetch_result = run_fetch()
    if args.all or args.validate:
        validation = run_validate(fetch_result["bars"] if fetch_result else None)
    if args.all or args.generate_weekly:
        weekly = run_generate_weekly(fetch_result["bars"] if fetch_result else None, validation)
    if args.all:
        summary = build_summary(fetch_result, validation, weekly)
        generate_implementation_report(summary)
        print_summary(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())

