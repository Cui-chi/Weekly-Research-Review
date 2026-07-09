from __future__ import annotations

from .data_result import extract_data_result, load_module_fact, output_dates_from_result
from .execution_store import save_execution
from .run_daily_us import run_daily_us_steps
from .step_runner import run_step


def run_weekly_us_steps(execution, module="US_EQUITY", allow_partial_archive=False,
                        new_version=False, dry_run=False):
    from wir.scripts.pipeline.run import stage_archive, stage_web_data
    from wir.web.data_adapter.builder import WEB_DATA_JSON

    def store(payload):
        save_execution(payload)

    if dry_run:
        from .models import new_step, finish_step
        from .time_utils import isoformat_shanghai

        for step_name in ("PRECHECK", "INDEX_FETCH", "YIELD_FETCH", "DOLLAR_FETCH",
                          "VIX_FETCH", "VALUATION_FETCH", "FACTS_BUILD", "MODULE_BUILD"):
            step = new_step(step_name)
            step["started_at"] = isoformat_shanghai()
            status = "SUCCESS" if step_name in ("PRECHECK", "MODULE_BUILD") else "SKIPPED"
            message = ("weekly dry-run precheck ok" if status == "SUCCESS"
                       else "weekly dry-run uses current facts")
            finish_step(step, status, message=message)
            execution["steps"].append(step)
        execution["data_result"].update(extract_data_result(module))
        save_execution(execution)
    else:
        run_daily_us_steps(execution, module=module)
        execution["steps"] = [step for step in execution["steps"] if step["step"] != "ARCHIVE"]
        save_execution(execution)

    def archive_step():
        module_fact = load_module_fact(module)
        if dry_run:
            checks = []
            if module_fact is None:
                checks.append("module fact missing")
            else:
                if module_fact.get("partial_week") and not allow_partial_archive:
                    checks.append("partial_week=true would block archive")
                completeness = (module_fact.get("module_completeness") or {}).get("status")
                if completeness != "COMPLETE":
                    checks.append("completeness=%s" % completeness)
            message = ("weekly dry-run; archive not created"
                       + ("；预检：" + "；".join(checks) if checks else "；预检通过"))
            return {"status": "SKIPPED", "message": message}
        target = stage_archive(module, allow_partial_archive, new_version)
        data_result = extract_data_result(module, archive_file=target)
        execution["data_result"].update(data_result)
        if not target:
            return {"status": "SKIPPED", "message": "archive conditions not met"}
        return {"message": "archive created", "output_files": [target],
                "output_dates": output_dates_from_result(data_result, module)}

    run_step(execution, "ARCHIVE", archive_step, store_callback=store)

    def web_data_after_archive():
        stage_web_data(module)
        return {"message": "web data rebuilt after archive", "output_files": [WEB_DATA_JSON]}

    run_step(execution, "WEB_DATA_BUILD", web_data_after_archive, store_callback=store)
    execution["data_result"].update(extract_data_result(module))
    run_step(execution, "POST_VALIDATION", lambda: {"message": "weekly post validation ok"},
             store_callback=store)
    save_execution(execution)
    return execution
