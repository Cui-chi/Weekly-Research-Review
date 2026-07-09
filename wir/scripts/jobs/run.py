from __future__ import annotations

import argparse
import os
import sys

from .catch_up import needs_catch_up
from .config import (
    JOB_DAILY,
    JOB_US_DAILY,
    JOB_US_WEEKLY,
    JOB_WEEKLY,
    TRIGGERS,
    latest_json_for,
    lock_file_for,
    module_for_job,
)
from .data_result import latest_trade_key
from .execution_store import latest_successful_execution, save_execution
from .lock import LockBusy, acquire_lock, release_lock
from .models import new_execution
from .retry_policy import finish_execution, make_execution_id, run_with_retry
from .run_daily import run_daily_steps
from .run_daily_us import run_daily_us_steps
from .run_weekly import run_weekly_steps
from .run_weekly_us import run_weekly_us_steps
from .time_utils import isoformat_shanghai


ALL_JOBS = (JOB_DAILY, JOB_WEEKLY, JOB_US_DAILY, JOB_US_WEEKLY)


def _skip_execution(job_name, trigger_type, reason, clock=None):
    module = module_for_job(job_name)
    previous = latest_successful_execution(job_prefix=module, latest_path=latest_json_for(module))
    execution_id = make_execution_id(job_name, trigger_type, clock=clock)
    execution = new_execution(
        execution_id, job_name, trigger_type, os.getcwd(),
        previous_successful_execution_id=(previous or {}).get("execution_id"),
        module=module,
    )
    execution["warnings"].append(reason)
    execution["steps"].append({
        "step": "PRECHECK", "status": "SKIPPED",
        "started_at": execution["started_at"], "finished_at": isoformat_shanghai(),
        "duration_ms": 0, "message": reason, "error_code": None, "retry_count": 0,
        "input_dates": {}, "output_dates": {}, "output_files": [],
        "warnings": [reason], "errors": [],
    })
    return finish_execution(execution, module, status="SKIPPED")


def _run_single_attempt(job_name, trigger_type, module, run_steps_fn, previous_id, clock=None):
    """No network precheck, no retry: used only for --dry-run, which never
    touches the network (see run_weekly[_us]_steps' dry_run branch)."""
    execution_id = make_execution_id(job_name, trigger_type, clock=clock)
    lock_file = lock_file_for(module)
    try:
        acquire_lock(execution_id, lock_file=lock_file)
    except LockBusy as exc:
        return _skip_execution(job_name, trigger_type, str(exc), clock=clock)
    execution = new_execution(execution_id, job_name, trigger_type, os.getcwd(),
                              previous_successful_execution_id=previous_id, module=module)
    save_execution(execution)
    try:
        run_steps_fn(execution, module=module)
        final = finish_execution(execution, module)
    except Exception as exc:
        execution["errors"].append(str(exc))
        final = finish_execution(execution, module, status="FAILED")
    finally:
        release_lock(execution_id, lock_file=lock_file)
    return final


def run_job(job_name, trigger_type, allow_partial_archive=False,
           new_version=False, validate_only=False, dry_run=False,
           sleeper=None, clock=None, policy=None):
    if job_name not in ALL_JOBS:
        raise ValueError("unsupported job: %s" % job_name)
    if trigger_type not in TRIGGERS:
        raise ValueError("unsupported trigger: %s" % trigger_type)
    module = module_for_job(job_name)

    if trigger_type == "CATCH_UP":
        # CATCH_UP never re-triggers its own gap check inside retries — only
        # this outer, one-time call decides whether there is a gap at all.
        needed, reason = needs_catch_up(module)
        if not needed:
            return _skip_execution(job_name, trigger_type, reason, clock=clock)

    if validate_only:
        return _skip_execution(job_name, trigger_type,
                               "validate-only requested; no pipeline mutation", clock=clock)

    previous = latest_successful_execution(job_prefix=module, latest_path=latest_json_for(module))
    previous_id = (previous or {}).get("execution_id")

    if job_name == JOB_DAILY:
        run_steps_fn = lambda execution, module: run_daily_steps(execution, module=module)
    elif job_name == JOB_US_DAILY:
        run_steps_fn = lambda execution, module: run_daily_us_steps(execution, module=module)
    elif job_name == JOB_WEEKLY:
        if dry_run:
            return _run_single_attempt(
                job_name, trigger_type, module,
                lambda execution, module: run_weekly_steps(
                    execution, module=module, allow_partial_archive=allow_partial_archive,
                    new_version=new_version, dry_run=True),
                previous_id, clock=clock)
        run_steps_fn = lambda execution, module: run_weekly_steps(
            execution, module=module, allow_partial_archive=allow_partial_archive,
            new_version=new_version, dry_run=False)
    else:  # JOB_US_WEEKLY
        if dry_run:
            return _run_single_attempt(
                job_name, trigger_type, module,
                lambda execution, module: run_weekly_us_steps(
                    execution, module=module, allow_partial_archive=allow_partial_archive,
                    new_version=new_version, dry_run=True),
                previous_id, clock=clock)
        run_steps_fn = lambda execution, module: run_weekly_us_steps(
            execution, module=module, allow_partial_archive=allow_partial_archive,
            new_version=new_version, dry_run=False)

    return run_with_retry(job_name, trigger_type, module, run_steps_fn, policy=policy,
                          sleeper=sleeper, clock=clock, previous_successful_execution_id=previous_id)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run local WIR jobs")
    parser.add_argument("--job", required=True, choices=list(ALL_JOBS))
    parser.add_argument("--trigger", required=True, choices=list(TRIGGERS))
    parser.add_argument("--allow-partial-archive", action="store_true")
    parser.add_argument("--new-version", action="store_true")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    execution = run_job(
        args.job,
        args.trigger,
        allow_partial_archive=args.allow_partial_archive,
        new_version=args.new_version,
        validate_only=args.validate_only,
        dry_run=args.dry_run,
    )
    module = module_for_job(args.job)
    print("execution_id=%s" % execution["execution_id"])
    print("job_name=%s" % execution["job_name"])
    print("trigger_type=%s" % execution["trigger_type"])
    print("status=%s" % execution["status"])
    print("exit_code=%s" % execution["exit_code"])
    key = latest_trade_key(module)
    print("%s=%s" % (key, (execution.get("data_result") or {}).get(key)))
    retry_info = execution.get("retry_info") or {}
    print("retry_count=%s/%s" % (retry_info.get("retry_count"), retry_info.get("max_retries")))
    print("waiting_for_network=%s" % retry_info.get("waiting_for_network"))
    print("waiting_for_catch_up=%s" % retry_info.get("waiting_for_catch_up"))
    return execution["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
