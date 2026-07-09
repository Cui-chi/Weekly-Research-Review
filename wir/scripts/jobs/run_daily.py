from __future__ import annotations

import os
import time

from .config import STEPS
from .data_result import extract_data_result, output_dates_from_result
from .execution_store import save_execution
from .step_runner import run_step, skip_remaining


def _paths(*paths):
    return [str(path) for path in paths]


def _with_retry(func, attempts=3, delay_seconds=3):
    last_exc = None
    for attempt in range(1, attempts + 1):
        try:
            return func(), attempt - 1
        except Exception as exc:
            last_exc = exc
            if attempt < attempts:
                time.sleep(delay_seconds)
    raise last_exc


def run_daily_steps(execution, module="A_SHARE"):
    from wir.scripts.index_collector.config import enabled_indicators, get_index_config, normalized_csv_path, weekly_fact_path
    from wir.scripts.index_collector.run import run_indicator
    from wir.scripts.market_turnover import run as turnover_run
    from wir.scripts.market_turnover import config as turnover_config
    from wir.scripts.valuation import run as valuation_run
    from wir.scripts.valuation import config as valuation_config
    from wir.scripts.module_facts import config as mf_config
    from wir.scripts.pipeline.run import stage_build_module, stage_web_data
    from wir.web.data_adapter.builder import WEB_DATA_JSON

    state = {}

    def store(payload):
        save_execution(payload)

    run_step(execution, "PRECHECK", lambda: {"message": "precheck ok"}, store_callback=store)

    def index_fetch():
        for indicator in enabled_indicators(module):
            _with_retry(lambda i=indicator: run_indicator(get_index_config(i), True, False, False))
        return {"message": "index fetch complete", "output_files": [normalized_csv_path(i) for i in enabled_indicators(module)]}

    run_step(execution, "INDEX_FETCH", index_fetch, store_callback=store)

    def turnover_fetch():
        fetch_result, retries = _with_retry(turnover_run.run_fetch)
        state["turnover_records"] = fetch_result["records"]
        state["turnover_retry_count"] = retries
        return {"message": "turnover fetch complete", "output_files": [turnover_config.NORMALIZED_CSV]}

    run_step(execution, "TURNOVER_FETCH", turnover_fetch, store_callback=store, retry_count=state.get("turnover_retry_count", 0))

    def valuation_fetch():
        state["valuation_bars"] = {}
        for indicator in valuation_config.INDEXES:
            fetch_result, _ = _with_retry(lambda i=indicator: valuation_run.run_fetch_indicator(i))
            state["valuation_bars"][indicator] = fetch_result["bars"]
        return {"message": "valuation fetch complete"}

    run_step(execution, "VALUATION_FETCH", valuation_fetch, store_callback=store)

    def index_facts():
        for indicator in enabled_indicators(module):
            run_indicator(get_index_config(indicator), False, True, True)
        return {"message": "index facts complete", "output_files": [weekly_fact_path(i) for i in enabled_indicators(module)]}

    run_step(execution, "INDEX_FACTS", index_facts, store_callback=store)

    def turnover_facts():
        validation = turnover_run.run_validate(state.get("turnover_records"))
        turnover_run.run_generate_weekly(state.get("turnover_records"), validation)
        return {"message": "turnover facts complete", "output_files": [turnover_config.WEEKLY_FACT_JSON]}

    run_step(execution, "TURNOVER_FACTS", turnover_facts, store_callback=store)

    def valuation_facts():
        for indicator in valuation_config.INDEXES:
            bars = (state.get("valuation_bars") or {}).get(indicator)
            validation = valuation_run.run_validate_indicator(indicator, bars)
            valuation_run.run_weekly_indicator(indicator, bars, validation)
        return {"message": "valuation facts complete"}

    run_step(execution, "VALUATION_FACTS", valuation_facts, store_callback=store)

    def module_build():
        module_fact = stage_build_module(module)
        data_result = extract_data_result(module)
        execution["data_result"].update(data_result)
        return {
            "message": "module build complete",
            "output_files": [mf_config.module_fact_path(module)],
            "output_dates": output_dates_from_result(data_result),
        }

    run_step(execution, "MODULE_BUILD", module_build, store_callback=store)

    run_step(execution, "ARCHIVE", lambda: {"message": "daily refresh does not archive"}, store_callback=store, skip=True)

    def web_data():
        stage_web_data(module)
        return {"message": "web data built", "output_files": [WEB_DATA_JSON]}

    run_step(execution, "WEB_DATA_BUILD", web_data, store_callback=store)

    def post_validation():
        from wir.web.data_adapter.builder import build_web_data

        data = build_web_data(module)
        if not data.get("current", {}).get("ok"):
            return {"status": "FAILED", "message": data.get("current", {}).get("error"), "error_code": "WEB_DATA_INVALID"}
        return {"message": "post validation ok", "output_dates": output_dates_from_result(execution.get("data_result") or {})}

    run_step(execution, "POST_VALIDATION", post_validation, store_callback=store)
    return execution
