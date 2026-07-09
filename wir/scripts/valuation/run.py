from __future__ import annotations

import argparse
import json
import sys
from datetime import timedelta

from . import config
from .fetchers import fetch_pb_snapshot, fetch_pe_series
from .models import ValuationBar
from .source_validation import run_source_validation
from .storage import latest_date, merge_bars, read_daily_csv, write_daily_csv
from .time_utils import isoformat_shanghai, parse_date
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


def run_fetch_indicator(indicator):
    existing = read_daily_csv(indicator)
    local_latest = latest_date(existing)
    start_date = parse_date(local_latest) - timedelta(days=3) if local_latest else None
    fetched_at = isoformat_shanghai()

    pe_result = fetch_pe_series(indicator, start_date=start_date)
    bars_by_date = {}
    for date_value, pe_ttm in pe_result["observations"]:
        bars_by_date[date_value] = ValuationBar(
            date=date_value, pe_ttm=pe_ttm, pb=None,
            source=config.SOURCE_NAME, source_authority=config.SOURCE_AUTHORITY,
            fetched_at=fetched_at,
        )

    pb_error = None
    try:
        pb_result = fetch_pb_snapshot(indicator)
    except Exception as exc:
        pb_result = None
        pb_error = str(exc)
    if pb_result is not None:
        pb_date, pb_value = pb_result
        if pb_date in bars_by_date:
            bars_by_date[pb_date].pb = pb_value
        else:
            bars_by_date[pb_date] = ValuationBar(
                date=pb_date, pe_ttm=None, pb=pb_value,
                source=config.SOURCE_NAME, source_authority=config.SOURCE_AUTHORITY,
                fetched_at=fetched_at,
            )

    fetched = mark_validation_status(list(bars_by_date.values()))
    series_result = validate_series(fetched, previous_latest_date=local_latest)
    hard_errors = [e for e in series_result["errors"] if "pe_ttm is missing" not in e]
    if hard_errors:
        raise RuntimeError("%s valuation series validation failed: %s" % (indicator, "; ".join(hard_errors)))
    merged, stats = merge_bars(existing, fetched)
    merged = mark_validation_status(merged)
    write_daily_csv(indicator, merged)
    return {
        "bars": merged,
        "stats": stats,
        "warnings": series_result["warnings"],
        "pb_error": pb_error,
    }


def run_validate_indicator(indicator, bars=None):
    bars = bars if bars is not None else read_daily_csv(indicator)
    freshness = evaluate_freshness(bars)
    sequence = validate_series(bars)
    validation_status = derive_validation_status(bars)
    return {
        "indicator": indicator,
        "freshness": freshness,
        "sequence": sequence,
        "validation_status": validation_status,
        "checked_at": isoformat_shanghai(),
    }


def run_weekly_indicator(indicator, bars=None, validation=None):
    bars = bars if bars is not None else read_daily_csv(indicator)
    if validation is None:
        validation = run_validate_indicator(indicator, bars)
    weekly = generate_weekly_fact(indicator, bars, validation["freshness"], validation["validation_status"])
    _write_json(config.weekly_fact_path(config.INDEXES[indicator]["valuation_indicator"]), weekly)
    return weekly


def print_indicator_summary(indicator, validation, weekly):
    print("指标：%s" % config.INDEXES[indicator]["valuation_indicator"])
    print("  最新估值日期：%s（%s）" % (weekly["latest_observation_date"], weekly["data_status"]))
    print("  PE TTM：%s（上周 %s，周变化 %s）" % (weekly["pe_ttm"], weekly["previous_week_pe_ttm"],
                                                weekly["pe_weekly_change"]))
    print("  PB：%s（状态 %s，上周 %s，周变化 %s）" % (weekly["pb"], weekly["pb_status"],
                                                     weekly["previous_week_pb"], weekly["pb_weekly_change"]))
    print("  校验状态：%s | 来源：%s" % (weekly["validation_status"], weekly["source_authority"]))
    print("  输出：%s" % config.weekly_fact_path(config.INDEXES[indicator]["valuation_indicator"]))


def main(argv=None):
    parser = argparse.ArgumentParser(description="A-share index valuation collector for WIR")
    parser.add_argument("--validate-source", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--validate", action="store_true")
    parser.add_argument("--generate-weekly", action="store_true")
    parser.add_argument("--indicator", action="append")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args(argv)
    if not any([args.validate_source, args.fetch, args.validate, args.generate_weekly, args.all]):
        parser.error("at least one action flag is required")

    if args.all or args.validate_source:
        result = run_source_validation()
        print("估值数据源验证：%s -> %s" % (result["verdicts"], config.SOURCE_VALIDATION_MD))

    indicators = args.indicator or list(config.INDEXES.keys())
    validations = {}
    for indicator in indicators:
        bars = None
        if args.all or args.fetch:
            fetch_result = run_fetch_indicator(indicator)
            bars = fetch_result["bars"]
            if fetch_result["warnings"]:
                print("%s 告警：%s" % (indicator, "; ".join(fetch_result["warnings"][:3])))
            if fetch_result["pb_error"]:
                print("%s PB采集告警：%s" % (indicator, fetch_result["pb_error"]))
        validation = None
        if args.all or args.validate or args.generate_weekly:
            validation = run_validate_indicator(indicator, bars)
            validations[indicator] = validation
        if args.all or args.generate_weekly:
            weekly = run_weekly_indicator(indicator, bars, validation)
            print_indicator_summary(indicator, validation, weekly)
    if validations:
        _write_json(config.VALIDATION_JSON, validations)
    return 0


if __name__ == "__main__":
    sys.exit(main())
