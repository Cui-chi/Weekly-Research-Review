from __future__ import annotations

import os
import socket

from .config import STEPS
from .time_utils import duration_ms, isoformat_shanghai


def empty_data_result(module="A_SHARE"):
    common = {
        "week_id": None,
        "partial_week": None,
        "module_completeness": None,
        "module_confidence": None,
        "archive_created": False,
        "archive_file": None,
    }
    if module == "US_EQUITY":
        common.update({
            "latest_us_trade_date": None,
            "latest_yield_date": None,
            "latest_dollar_index_date": None,
            "latest_vix_date": None,
            "latest_valuation_date": None,
        })
    else:
        common.update({
            "latest_trade_date": None,
            "latest_turnover_date": None,
            "latest_valuation_date": None,
        })
    return common


def empty_retry_info(max_retries=0, delays_minutes=None):
    return {
        "retry_policy": "network_and_source_aware",
        "retry_count": 0,
        "max_retries": max_retries,
        "retry_delays_minutes": delays_minutes or [],
        "last_retry_at": None,
        "next_retry_at": None,
        "retry_reason": None,
        "waiting_for_network": False,
        "waiting_for_catch_up": False,
        "parent_execution_id": None,
        "root_execution_id": None,
    }


def empty_catch_up_info():
    return {
        "catch_up_for_execution_ids": [],
        "catch_up_result": None,
        "catch_up_completed_at": None,
    }


def new_execution(execution_id, job_name, trigger_type, working_directory, previous_successful_execution_id=None, module="A_SHARE"):
    started_at = isoformat_shanghai()
    return {
        "execution_id": execution_id,
        "job_name": job_name,
        "trigger_type": trigger_type,
        "status": "RUNNING",
        "started_at": started_at,
        "finished_at": None,
        "duration_ms": None,
        "exit_code": None,
        "host": socket.gethostname() or "local-mac",
        "pid": os.getpid(),
        "working_directory": str(working_directory),
        "steps": [],
        "data_result": empty_data_result(module),
        "warnings": [],
        "errors": [],
        "previous_successful_execution_id": previous_successful_execution_id,
        "network_check": None,
        "retry_info": empty_retry_info(),
        "catch_up_info": empty_catch_up_info(),
    }


def new_step(step, status="PENDING"):
    return {
        "step": step,
        "status": status,
        "started_at": None,
        "finished_at": None,
        "duration_ms": None,
        "message": None,
        "error_code": None,
        "retry_count": 0,
        "input_dates": {},
        "output_dates": {},
        "output_files": [],
        "warnings": [],
        "errors": [],
    }


def finish_step(step_record, status, message=None, error_code=None, warnings=None, errors=None, output_files=None, output_dates=None):
    now = isoformat_shanghai()
    step_record["status"] = status
    step_record["finished_at"] = now
    step_record["duration_ms"] = duration_ms(step_record.get("started_at"), now)
    step_record["message"] = message
    step_record["error_code"] = error_code
    if warnings:
        step_record["warnings"].extend(warnings)
    if errors:
        step_record["errors"].extend(errors)
    if output_files:
        step_record["output_files"].extend([str(path) for path in output_files])
    if output_dates:
        step_record["output_dates"].update(output_dates)
    return step_record


def ensure_pending_steps(execution, steps=None):
    existing = {step["step"] for step in execution.get("steps", [])}
    for step in (steps or STEPS):
        if step not in existing:
            execution["steps"].append(new_step(step))

