from __future__ import annotations

import traceback

from .models import finish_step, new_step
from .time_utils import isoformat_shanghai


class StepFailure(Exception):
    pass


def run_step(execution, step_name, func, store_callback=None, retry_count=0, skip=False, skip_message=None):
    step = new_step(step_name)
    step["retry_count"] = retry_count
    step["started_at"] = isoformat_shanghai()
    step["status"] = "RUNNING"
    execution["steps"].append(step)
    if store_callback:
        store_callback(execution)
    if skip:
        finish_step(step, "SKIPPED", message=skip_message or "skipped")
        if store_callback:
            store_callback(execution)
        return None
    try:
        result = func() or {}
        status = result.get("status", "SUCCESS")
        finish_step(
            step,
            status,
            message=result.get("message"),
            error_code=result.get("error_code"),
            warnings=result.get("warnings"),
            errors=result.get("errors"),
            output_files=result.get("output_files"),
            output_dates=result.get("output_dates"),
        )
        if store_callback:
            store_callback(execution)
        if status == "FAILED":
            raise StepFailure(result.get("message") or "%s failed" % step_name)
        return result
    except Exception as exc:
        if step["status"] != "FAILED":
            finish_step(
                step,
                "FAILED",
                message=str(exc),
                error_code=exc.__class__.__name__,
                errors=[traceback.format_exc(limit=5)],
            )
            if store_callback:
                store_callback(execution)
        raise


def skip_remaining(execution, step_names, reason, store_callback=None):
    for step_name in step_names:
        step = new_step(step_name)
        step["started_at"] = isoformat_shanghai()
        finish_step(step, "SKIPPED", message=reason)
        execution["steps"].append(step)
    if store_callback:
        store_callback(execution)

