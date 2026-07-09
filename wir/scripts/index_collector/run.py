from __future__ import annotations

import argparse
import json
import sys

from .config import (
    enabled_indicators,
    get_index_config,
    module_fact_path,
    normalized_csv_path,
    validation_json_path,
    weekly_fact_path,
)
from .eastmoney_client import fetch_eastmoney
from .normalizer import drop_dates, latest_date, merge_bars, read_daily_csv, write_daily_csv
from .report import generate_implementation_report
from .time_utils import is_after_close, now_shanghai, parse_date
from .validator import evaluate_freshness, mark_validation_status, validate_against_backup, validate_series
from .weekly_return import generate_weekly_fact
from .yahoo_client import fetch_yahoo


def _write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")


def run_fetch_indicator(config):
    existing = read_daily_csv(config.indicator)
    local_latest = latest_date(existing)
    start_date = parse_date(local_latest) if local_latest else None
    fetched = fetch_eastmoney(config, start_date=start_date)
    current_time = now_shanghai()
    today_text = current_time.strftime("%Y-%m-%d")
    dropped_dates = []
    if current_time.weekday() < 5 and not is_after_close(current_time):
        dropped_dates.append(today_text)
    existing = drop_dates(existing, dropped_dates)
    bars = drop_dates(mark_validation_status(fetched["bars"]), dropped_dates)
    series_result = validate_series(bars, previous_latest_date=local_latest)
    if series_result["errors"]:
        raise RuntimeError("%s primary series validation failed: %s" % (config.indicator, "; ".join(series_result["errors"])))
    merged, stats = merge_bars(existing, bars)
    merged_result = validate_series(merged)
    if merged_result["errors"]:
        raise RuntimeError("%s merged series validation failed: %s" % (config.indicator, "; ".join(merged_result["errors"])))
    write_daily_csv(config.indicator, merged)
    return {
        "fetch": fetched,
        "bars": merged,
        "stats": stats,
        "warnings": series_result["warnings"] + merged_result["warnings"],
        "dropped_unclosed_dates": dropped_dates,
    }


def run_validate_indicator(config, primary_bars=None):
    primary_bars = primary_bars or read_daily_csv(config.indicator)
    backup_bars = []
    backup_error = None
    primary_only = config.validation_mode == "PRIMARY_ONLY" or not config.backup_source
    if not primary_only and config.backup_source == "yahoo":
        try:
            backup_result = fetch_yahoo(config, days=60)
            backup_bars = mark_validation_status(backup_result["bars"])
            current_time = now_shanghai()
            if current_time.weekday() < 5 and not is_after_close(current_time):
                backup_bars = drop_dates(backup_bars, [current_time.strftime("%Y-%m-%d")])
        except Exception as exc:
            backup_error = str(exc)
    cross = validate_against_backup(primary_bars, backup_bars, primary_only=primary_only)
    if backup_error:
        cross["backup_error"] = backup_error
    freshness = evaluate_freshness(primary_bars, backup_bars)
    sequence = validate_series(primary_bars)
    payload = {
        "indicator": config.indicator,
        "name": config.name,
        "code": config.code,
        "asset_module": config.asset_module,
        "primary_sequence": sequence,
        "freshness": freshness,
        "cross_source": cross,
    }
    _write_json(validation_json_path(config.indicator), payload)
    return payload


def run_weekly_indicator(config, primary_bars=None, validation=None):
    primary_bars = primary_bars or read_daily_csv(config.indicator)
    if validation is None:
        validation = json.loads(validation_json_path(config.indicator).read_text(encoding="utf-8"))
    weekly = generate_weekly_fact(config, primary_bars, validation["freshness"], validation["cross_source"])
    _write_json(weekly_fact_path(config.indicator), weekly)
    return weekly


def run_indicator(config, do_fetch, do_validate, do_weekly):
    fetch_result = None
    validation = None
    weekly = None
    if do_fetch:
        fetch_result = run_fetch_indicator(config)
    bars = fetch_result["bars"] if fetch_result else read_daily_csv(config.indicator)
    if do_validate:
        validation = run_validate_indicator(config, bars)
    if do_weekly:
        weekly = run_weekly_indicator(config, bars, validation)
    return fetch_result, validation, weekly


def _indicator_summary(config, fetch_result, validation, weekly):
    bars = fetch_result["bars"] if fetch_result else read_daily_csv(config.indicator)
    stats = fetch_result.get("stats", {}) if fetch_result else {}
    dates = [bar.date for bar in bars]
    fetch_meta = fetch_result.get("fetch", {}) if fetch_result else {}
    cross = validation["cross_source"] if validation else {}
    freshness = validation["freshness"] if validation else {}
    source_validation = "PASS"
    if config.indicator == "CSI_A500":
        source_validation = "CONDITIONAL_PASS" if cross.get("validation_status") == "PRIMARY_ONLY" else "PASS"
    return {
        "status": "OK" if weekly else "NOT_RUN",
        "name": config.name,
        "code": config.code,
        "eastmoney_secid": config.eastmoney_secid,
        "remote_name": fetch_meta.get("remote_name"),
        "remote_code": fetch_meta.get("remote_code"),
        "source_validation_result": source_validation,
        "backup_note": config.source_notes,
        "added_records": stats.get("added_records", 0),
        "updated_records": stats.get("updated_records", 0),
        "record_count": len(bars),
        "date_start": min(dates) if dates else None,
        "date_end": max(dates) if dates else None,
        "latest_primary_date": freshness.get("latest_primary_date"),
        "freshness_status": freshness.get("freshness_status"),
        "validation_status": cross.get("validation_status"),
        "weekly_return": weekly.get("weekly_return") if weekly else None,
        "partial_week": weekly.get("partial_week") if weekly else None,
        "normalized_path": str(normalized_csv_path(config.indicator)),
        "validation_path": str(validation_json_path(config.indicator)),
        "weekly_path": str(weekly_fact_path(config.indicator)),
    }


def _final_conclusion(indicator_summaries, module_fact):
    if not indicator_summaries or module_fact.get("module_status") == "FAILED":
        return "NOT_READY"
    if module_fact.get("module_status") == "PARTIAL":
        return "CONDITIONAL_READY"
    return "READY_FOR_A_SHARE_FACT_LAYER"


def print_indicator_line(indicator, summary):
    print("指标：%s" % indicator)
    print("最新交易日：%s" % summary.get("latest_primary_date"))
    print("主源新鲜度：%s" % summary.get("freshness_status"))
    print("双源校验状态：%s" % summary.get("validation_status"))
    print("周涨跌幅：%s" % summary.get("weekly_return"))
    print("partial_week：%s" % summary.get("partial_week"))
    print("输出文件路径：%s" % summary.get("weekly_path"))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generic WIR index collector")
    parser.add_argument("--indicator", action="append")
    parser.add_argument("--module")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--validate", action="store_true")
    parser.add_argument("--generate-weekly", action="store_true")
    parser.add_argument("--generate-module-facts", action="store_true")
    args = parser.parse_args(argv)
    if not any([args.all, args.fetch, args.validate, args.generate_weekly, args.generate_module_facts]):
        parser.error("one of --all, --fetch, --validate, --generate-weekly, --generate-module-facts is required")
    indicators = args.indicator or enabled_indicators(args.module)
    if not indicators:
        parser.error("no enabled indicators matched")
    do_fetch = args.all or args.fetch
    do_validate = args.all or args.validate
    do_weekly = args.all or args.generate_weekly
    indicator_summaries = {}
    weekly_facts = []
    for indicator in indicators:
        config = get_index_config(indicator)
        fetch_result, validation, weekly = run_indicator(config, do_fetch, do_validate, do_weekly)
        if weekly:
            weekly_facts.append(weekly)
        summary = _indicator_summary(config, fetch_result, validation, weekly)
        indicator_summaries[indicator] = summary
        print_indicator_line(indicator, summary)
    module_fact = None
    module_path = None
    if args.all or args.generate_module_facts:
        module = args.module or "A_SHARE"
        # The index collector no longer aggregates or writes the module file.
        # It only produces its single-indicator fact files above; the unified
        # builder reads all single-indicator facts and writes a_share_weekly.json.
        from wir.scripts.module_facts.a_share_builder import assemble as _assemble_module
        from wir.scripts.module_facts.storage import write_module_facts_atomic

        module_fact, _module_meta = _assemble_module(module)
        module_path = write_module_facts_atomic(module_fact, module=module)
        print("模块事实文件路径（统一构建器）：%s" % module_path)
    if args.all:
        run_summary = {
            "indicators": indicator_summaries,
            "module_fact": module_fact,
            "module_fact_path": str(module_path) if module_path else str(module_fact_path(args.module or "A_SHARE")),
            "final_conclusion": _final_conclusion(indicator_summaries, module_fact or {}),
        }
        generate_implementation_report(run_summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
