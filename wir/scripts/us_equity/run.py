"""US-equity collector CLI: fetch → validate → weekly facts, per indicator.

Usage:
    python3 -m wir.scripts.us_equity.run --all
    python3 -m wir.scripts.us_equity.run --indicator VIX --fetch --facts
"""
from __future__ import annotations

import argparse
import sys

from . import config, storage
from .fetchers import (
    fetch_cboe_vix,
    fetch_fred_backup_closes,
    fetch_fred_series,
    fetch_yahoo_index,
)
from .validation import cross_validate_index, evaluate_freshness, validate_series
from .weekly import (
    generate_index_fact,
    generate_market_indicator_fact,
    generate_yield_fact,
    write_fact,
)


def run_fetch_indicator(indicator):
    """Fetch primary data, merge into the normalized CSV idempotently."""
    cfg = config.indicator_config(indicator)
    if cfg["type"] == "index_return":
        existing = storage.read_price_csv(indicator)
        incoming = fetch_yahoo_index(indicator)
        merged, stats = storage.merge_by_date(existing, incoming)
        storage.write_price_csv(indicator, merged)
    else:
        existing = storage.read_value_csv(indicator)
        source = cfg["primary"]["source"]
        if source == "fred":
            incoming = fetch_fred_series(indicator, cfg["primary"]["series"])
        elif source == "cboe_vix":
            incoming = fetch_cboe_vix(indicator)
        else:
            raise ValueError("unknown primary source %r for %s" % (source, indicator))
        merged, stats = storage.merge_by_date(existing, incoming)
        storage.write_value_csv(indicator, merged)
    print("[us_equity] %s fetch: +%s new, %s updated, latest=%s"
          % (indicator, stats["added_records"], stats["updated_records"],
             merged[-1].date if merged else None))
    return {"records": merged, "stats": stats}


def run_validate_indicator(indicator, records=None):
    cfg = config.indicator_config(indicator)
    if records is None:
        records = (storage.read_price_csv(indicator) if cfg["type"] == "index_return"
                   else storage.read_value_csv(indicator))
    if not records:
        raise ValueError("%s has no normalized records; fetch first" % indicator)
    series_result = validate_series(records, indicator)
    if series_result["errors"]:
        raise ValueError("%s validation failed: %s" % (indicator, series_result["errors"][:5]))
    for warning in series_result["warnings"]:
        print("[us_equity] %s 警告：%s" % (indicator, warning))
    freshness = evaluate_freshness(records[-1].date, indicator)

    cross_status = "PRIMARY_ONLY"
    cross_detail = None
    if cfg["type"] == "index_return":
        try:
            backup = fetch_fred_backup_closes(indicator)
        except Exception as exc:
            backup = None
            cross_detail = "backup fetch failed: %s" % exc
        cross = cross_validate_index(records, backup)
        cross_status = cross["status"]
        cross_detail = cross_detail or cross.get("detail")
        if cross_status == "FAIL":
            raise ValueError("%s cross-source validation FAIL: %s"
                             % (indicator, cross.get("mismatches")))
    print("[us_equity] %s validate: freshness=%s cross=%s (%s)"
          % (indicator, freshness["freshness_status"], cross_status, cross_detail or "-"))
    return {"records": records, "freshness": freshness,
            "cross_status": cross_status, "cross_detail": cross_detail}


def run_facts_indicator(indicator, validation=None):
    cfg = config.indicator_config(indicator)
    validation = validation or run_validate_indicator(indicator)
    records = validation["records"]
    freshness = validation["freshness"]
    if cfg["type"] == "index_return":
        fact = generate_index_fact(indicator, records, freshness, validation["cross_status"])
    elif cfg["type"] == "yield":
        fact = generate_yield_fact(indicator, records, freshness)
    else:
        fact = generate_market_indicator_fact(indicator, records, freshness)
    path = write_fact(indicator, fact)
    print("[us_equity] %s fact: week=%s partial=%s -> %s"
          % (indicator, fact["week_id"], fact["partial_week"], path.name))
    return fact


def run_indicator(indicator, do_fetch, do_validate, do_facts):
    records = run_fetch_indicator(indicator)["records"] if do_fetch else None
    validation = None
    if do_validate or do_facts:
        validation = run_validate_indicator(indicator, records)
    if do_facts:
        run_facts_indicator(indicator, validation)


def main(argv=None):
    parser = argparse.ArgumentParser(description="US equity WIR collector")
    parser.add_argument("--indicator", choices=sorted(config.INDICATORS))
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--validate", action="store_true")
    parser.add_argument("--facts", action="store_true")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args(argv)
    indicators = [args.indicator] if args.indicator else sorted(config.INDICATORS)
    do_fetch = args.all or args.fetch
    do_validate = args.all or args.validate
    do_facts = args.all or args.facts
    if not (do_fetch or do_validate or do_facts):
        parser.error("pass --fetch/--validate/--facts or --all")
    for indicator in indicators:
        run_indicator(indicator, do_fetch, do_validate, do_facts)
    print("[us_equity] 完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
