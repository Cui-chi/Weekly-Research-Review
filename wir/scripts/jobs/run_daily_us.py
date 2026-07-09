from __future__ import annotations

import time

from .data_result import extract_data_result, output_dates_from_result
from .execution_store import save_execution
from .step_runner import run_step


def _with_retry(func, attempts=3, delay_seconds=3):
    last_exc = None
    for attempt in range(1, attempts + 1):
        try:
            return func()
        except Exception as exc:
            last_exc = exc
            if attempt < attempts:
                time.sleep(delay_seconds)
    raise last_exc


def run_daily_us_steps(execution, module="US_EQUITY"):
    from wir.scripts.us_equity import config as us_config
    from wir.scripts.us_equity import run as us_run
    from wir.scripts.module_facts import config as mf_config
    from wir.scripts.pipeline.run import stage_build_module, stage_web_data
    from wir.web.data_adapter.builder import WEB_DATA_JSON

    state = {"records": {}}

    def store(payload):
        save_execution(payload)

    run_step(execution, "PRECHECK", lambda: {"message": "precheck ok"}, store_callback=store)

    def fetch_group(indicators):
        def _do():
            for indicator in indicators:
                result = _with_retry(lambda i=indicator: us_run.run_fetch_indicator(i))
                state["records"][indicator] = result["records"]
            return {"message": "%s fetch complete" % "/".join(indicators),
                    "output_files": [us_config.normalized_csv_path(i) for i in indicators]}
        return _do

    run_step(execution, "INDEX_FETCH", fetch_group(["NASDAQ100", "SP500"]), store_callback=store)
    run_step(execution, "YIELD_FETCH",
             fetch_group(["US10Y_NOMINAL_YIELD", "US10Y_REAL_YIELD", "US5Y_REAL_YIELD"]),
             store_callback=store)
    run_step(execution, "DOLLAR_FETCH", fetch_group(["DOLLAR_INDEX"]), store_callback=store)
    run_step(execution, "VIX_FETCH", fetch_group(["VIX"]), store_callback=store)

    # Valuation has no reliable programmatic source in V1 (see the source
    # validation report); the step is recorded as an explicit skip, not success.
    run_step(execution, "VALUATION_FETCH", lambda: None, store_callback=store,
             skip=True, skip_message="估值暂未接入（无可靠指数级PE来源）")

    def facts_build():
        for indicator in sorted(us_config.INDICATORS):
            validation = us_run.run_validate_indicator(indicator, state["records"].get(indicator))
            us_run.run_facts_indicator(indicator, validation)
        return {"message": "facts build complete",
                "output_files": [us_config.weekly_fact_path(i) for i in sorted(us_config.INDICATORS)]}

    run_step(execution, "FACTS_BUILD", facts_build, store_callback=store)

    def module_build():
        stage_build_module(module)
        data_result = extract_data_result(module)
        execution["data_result"].update(data_result)
        return {
            "message": "module build complete",
            "output_files": [mf_config.module_fact_path(module)],
            "output_dates": output_dates_from_result(data_result, module),
        }

    run_step(execution, "MODULE_BUILD", module_build, store_callback=store)

    run_step(execution, "ARCHIVE", lambda: None, store_callback=store,
             skip=True, skip_message="daily refresh does not archive")

    def web_data():
        stage_web_data(module)
        return {"message": "web data built", "output_files": [WEB_DATA_JSON]}

    run_step(execution, "WEB_DATA_BUILD", web_data, store_callback=store)

    def post_validation():
        from wir.web.data_adapter.builder import build_web_data

        data = build_web_data(module)
        if not data.get("current", {}).get("ok"):
            return {"status": "FAILED", "message": data.get("current", {}).get("error"),
                    "error_code": "WEB_DATA_INVALID"}
        return {"message": "post validation ok",
                "output_dates": output_dates_from_result(execution.get("data_result") or {}, module)}

    run_step(execution, "POST_VALIDATION", post_validation, store_callback=store)
    return execution
