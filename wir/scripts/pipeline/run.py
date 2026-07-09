"""Unified WIR pipeline (A_SHARE / US_EQUITY).

远程源 → 采集器 → 标准化 → Facts → Module Builder → Archive → 页面数据。
Each stage delegates to the already-tested per-module entry points; the page
never fetches remote data itself.
"""
from __future__ import annotations

import argparse
import sys
import time


def _with_retry(label, func, attempts=3, delay_seconds=3):
    """Retry transient remote failures; the final failure is raised loudly."""
    for attempt in range(1, attempts + 1):
        try:
            return func()
        except Exception as exc:
            if attempt == attempts:
                raise
            print("[pipeline] %s 第%s次尝试失败（%s），%ss后重试"
                  % (label, attempt, exc, delay_seconds))
            time.sleep(delay_seconds)


def stage_fetch_and_facts(do_fetch, do_validate, do_facts):
    """Run index, turnover and valuation collectors (single-indicator facts only)."""
    from wir.scripts.index_collector.config import enabled_indicators, get_index_config
    from wir.scripts.index_collector.run import run_indicator as run_index_indicator
    from wir.scripts.market_turnover import run as turnover_run
    from wir.scripts.valuation import run as valuation_run
    from wir.scripts.valuation import config as valuation_config

    # 指数（沪深300 / 中证A500）
    for indicator in enabled_indicators("A_SHARE"):
        config = get_index_config(indicator)
        _with_retry("指数 %s" % indicator,
                    lambda c=config: run_index_indicator(c, do_fetch, do_validate or do_facts, do_facts))
        print("[pipeline] 指数 %s 完成" % indicator)

    # 成交额
    turnover_records = None
    if do_fetch:
        fetch_result = _with_retry("成交额采集", turnover_run.run_fetch)
        turnover_records = fetch_result["records"]
    validation = turnover_run.run_validate(turnover_records) if (do_validate or do_facts) else None
    if do_facts:
        turnover_run.run_generate_weekly(turnover_records, validation)
    print("[pipeline] 成交额完成")

    # 估值
    for indicator in valuation_config.INDEXES:
        bars = None
        if do_fetch:
            bars = _with_retry("估值 %s" % indicator,
                               lambda i=indicator: valuation_run.run_fetch_indicator(i))["bars"]
        val = valuation_run.run_validate_indicator(indicator, bars) if (do_validate or do_facts) else None
        if do_facts:
            valuation_run.run_weekly_indicator(indicator, bars, val)
        print("[pipeline] 估值 %s 完成" % indicator)


def stage_fetch_and_facts_us(do_fetch, do_validate, do_facts):
    """Run all US-equity collectors (single-indicator facts only)."""
    from wir.scripts.us_equity import config as us_config
    from wir.scripts.us_equity import run as us_run

    for indicator in sorted(us_config.INDICATORS):
        records = None
        if do_fetch:
            records = _with_retry("美股 %s" % indicator,
                                  lambda i=indicator: us_run.run_fetch_indicator(i))["records"]
        validation = None
        if do_validate or do_facts:
            validation = us_run.run_validate_indicator(indicator, records)
        if do_facts:
            us_run.run_facts_indicator(indicator, validation)
        print("[pipeline] 美股 %s 完成" % indicator)


def stage_build_module(module):
    from wir.scripts.module_facts.a_share_builder import assemble
    from wir.scripts.module_facts.storage import write_module_facts_atomic

    module_dict, meta = assemble(module)
    write_module_facts_atomic(module_dict, module=module)
    print("[pipeline] 模块事实：completeness=%s confidence=%s week=%s"
          % (module_dict["module_completeness"]["status"],
             module_dict["module_confidence"]["level"], module_dict["week_id"]))
    if meta["conflicts"]:
        print("[pipeline] 警告：week_id 冲突 %s" % meta["conflicts"])
    return module_dict


def stage_archive(module, allow_partial, new_version):
    import json

    from wir.scripts.module_facts import config as mf_config
    from wir.scripts.module_facts.archive import ArchiveError, archive_module

    path = mf_config.module_fact_path(module)
    module_dict = json.loads(path.read_text(encoding="utf-8"))
    if module_dict.get("partial_week") and not allow_partial:
        # 不得默认归档未完成周
        print("[pipeline] 跳过归档：当前为部分周（partial_week=true），"
              "如确需归档请传 --allow-partial-archive")
        return None
    try:
        payload, target = archive_module(module, module_dict=module_dict,
                                         allow_partial=allow_partial, new_version=new_version)
    except ArchiveError as exc:
        print("[pipeline] 归档被拒绝：%s" % exc)
        return None
    print("[pipeline] 已归档：%s" % target)
    return target


def stage_web_data(module):
    from wir.web.data_adapter.builder import write_web_data

    data, paths = write_web_data(module)
    module_data = data["modules"][module]
    current = module_data["current"]
    print("[pipeline] 页面数据（%s）：current_ok=%s 历史周次=%s -> %s"
          % (module, current["ok"], len(module_data["history"]),
             "; ".join(str(p) for p in paths)))
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description="A-share WIR unified pipeline")
    parser.add_argument("--module", default="A_SHARE")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--validate", action="store_true")
    parser.add_argument("--build-facts", action="store_true")
    parser.add_argument("--build-module", action="store_true")
    parser.add_argument("--archive", action="store_true")
    parser.add_argument("--allow-partial-archive", action="store_true")
    parser.add_argument("--new-version", action="store_true")
    parser.add_argument("--build-web-data", action="store_true")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args(argv)
    if not any([args.fetch, args.validate, args.build_facts, args.build_module,
                args.archive, args.build_web_data, args.all]):
        parser.error("at least one stage flag is required")
    if args.module not in ("A_SHARE", "US_EQUITY"):
        parser.error("supported modules: A_SHARE, US_EQUITY")

    do_fetch = args.all or args.fetch
    do_validate = args.all or args.validate
    do_facts = args.all or args.build_facts
    if do_fetch or do_validate or do_facts:
        if args.module == "US_EQUITY":
            stage_fetch_and_facts_us(do_fetch, do_validate, do_facts)
        else:
            stage_fetch_and_facts(do_fetch, do_validate, do_facts)
    if args.all or args.build_module:
        stage_build_module(args.module)
    if args.archive:
        # 归档永远不包含在 --all 中，必须显式请求
        stage_archive(args.module, args.allow_partial_archive, args.new_version)
    if args.all or args.build_web_data:
        stage_web_data(args.module)
    print("[pipeline] 完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
