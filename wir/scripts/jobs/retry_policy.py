"""Network- and source-aware retry orchestration for scheduled jobs.

Each attempt (first run + each retry) gets its own execution record, linked
via parent_execution_id/root_execution_id. This keeps every attempt's full
step history intact instead of overwriting one growing record, and lets the
page show "此前因无网跳过，已于09:15自动补偿成功" style summaries by walking
the chain (see catch_up.apply_catch_up_linkage).

Two kinds of retry share the same delay schedule and retry budget but differ
in what they redo:
  - network-level (NETWORK_UNAVAILABLE / DNS_RESOLUTION_FAILED /
    GENERAL_HTTPS_UNAVAILABLE): the network precheck itself failed, before any
    collector ran. The next attempt just redoes the precheck.
  - step-level (SOURCE_TIMEOUT / SOURCE_HTTP_ERROR / SOURCE_EMPTY_RESPONSE):
    network is confirmed up but a collector step failed transiently. This
    codebase has no per-step resume, so the retry re-runs the whole task —
    safe because every collector step is idempotent (CSV merge-by-date, fact
    files always rewritten from current normalized data, module builder
    re-reads fresh files each time). This is a documented limitation, not an
    oversight: see the implementation report.

Codes outside both sets (SOURCE_PARSE_ERROR, SOURCE_VALIDATION_FAILED,
SOURCE_UNREACHABLE) are not retried: the network is up and the data itself is
malformed/rejected, so retrying would just reproduce the same failure. The
attempt finalizes FAILED immediately, exactly as before this feature existed.

Retries happen as an in-process bounded wait (`sleeper`), not new launchd
triggers — this is what "重试逻辑应放在Python任务层，不通过重复plist实现"
calls for. The per-module lock is released between attempts (not held across
the sleep), so a MANUAL invocation of the same job is never locked out for
the full retry window, and other modules are never affected (locks are
per-module already).
"""
from __future__ import annotations

import os
import re
import time
from datetime import timedelta

from . import retry_config
from .config import lock_file_for, steps_for_module
from .errors import NETWORK_LEVEL_CODES, RETRYABLE_CODES, classify_exception
from .execution_store import build_weekly_summary, save_execution, update_latest
from .lock import LockBusy, acquire_lock, release_lock
from .models import ensure_pending_steps, new_execution
from .network import run_network_precheck
from .status_rules import exit_code_for, status_from_steps
from .time_utils import duration_ms, isoformat_shanghai, now_shanghai, week_id_for


def _slug(value):
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def make_execution_id(job_name, trigger_type, clock=None):
    clock = clock or now_shanghai
    stamp = clock().strftime("%Y%m%dT%H%M%S%z")
    return "%s-%s-%s" % (stamp, _slug(job_name), _slug(trigger_type))


def _future_iso(clock, minutes):
    return isoformat_shanghai(clock() + timedelta(minutes=minutes))


def finish_execution(execution, module, status=None, latest_json_for=None, catch_up_link_fn=None):
    from .config import latest_json_for as default_latest_json_for

    latest_json_for = latest_json_for or default_latest_json_for
    now = isoformat_shanghai()
    execution["finished_at"] = now
    execution["duration_ms"] = duration_ms(execution["started_at"], now)
    execution["status"] = status or status_from_steps(execution.get("steps", []))
    execution["exit_code"] = exit_code_for(execution["status"])
    ensure_pending_steps(execution, steps=steps_for_module(module))
    save_execution(execution)
    update_latest(execution, latest_path=latest_json_for(module))
    build_weekly_summary(week_id_for(), job_prefix=module)
    if catch_up_link_fn is None:
        from .catch_up import apply_catch_up_linkage as catch_up_link_fn
    catch_up_link_fn(execution, module)
    try:
        from wir.web.data_adapter.builder import write_web_data
        write_web_data(module)
    except Exception:
        # WEB_DATA_BUILD step failures are already captured inside the job
        # flow; this late refresh only keeps automation metadata in sync.
        pass
    return execution


def _skip_step_record(execution_id, started_at, message, error_code, retry_count):
    return {
        "step": "PRECHECK", "status": "SKIPPED",
        "started_at": started_at, "finished_at": isoformat_shanghai(),
        "duration_ms": 0, "message": message, "error_code": error_code,
        "retry_count": retry_count, "input_dates": {}, "output_dates": {},
        "output_files": [], "warnings": [message], "errors": [],
    }


def run_with_retry(job_name, trigger_type, module, run_steps_fn, policy=None,
                   sleeper=None, clock=None, cwd=None,
                   previous_successful_execution_id=None):
    """Run one job to completion, retrying per policy. Returns the final
    (already-finalized) execution record — the last attempt in the chain."""
    policy = policy or retry_config.load_policy()
    sleeper = sleeper or time.sleep
    clock = clock or now_shanghai
    delays = retry_config.retry_delays(policy)
    max_retries = retry_config.max_retries(policy)
    cwd = cwd or os.getcwd()
    lock_file = lock_file_for(module)

    root_execution_id = None
    parent_execution_id = None
    attempt = 0
    last_retry_reason = None  # carried forward so a post-retry SUCCESS record

    while True:
        current_trigger = trigger_type if attempt == 0 else "RETRY"
        execution_id = make_execution_id(job_name, current_trigger, clock=clock)
        if attempt > 0:
            # Guards against same-second collisions between retries (the clock
            # only has second resolution, and a fast retry loop or an injected
            # test clock can otherwise produce two identical ids).
            execution_id = "%s-r%s" % (execution_id, attempt)
        if root_execution_id is None:
            root_execution_id = execution_id

        precheck = run_network_precheck(module=module, policy=policy)

        if not precheck["network_available"]:
            execution = new_execution(execution_id, job_name, current_trigger, cwd,
                                      previous_successful_execution_id=previous_successful_execution_id,
                                      module=module)
            execution["network_check"] = precheck
            exhausted = attempt >= max_retries
            execution["retry_info"].update({
                "retry_count": attempt, "max_retries": max_retries,
                "retry_delays_minutes": delays, "retry_reason": precheck["error_code"],
                "waiting_for_network": True, "waiting_for_catch_up": exhausted,
                "parent_execution_id": parent_execution_id, "root_execution_id": root_execution_id,
            })
            execution["warnings"].append(precheck["message"])
            execution["steps"].append(_skip_step_record(
                execution_id, execution["started_at"], precheck["message"],
                precheck["error_code"], attempt))
            delay_minutes = None
            if not exhausted:
                delay_minutes = delays[min(attempt, len(delays) - 1)]
                execution["retry_info"]["last_retry_at"] = isoformat_shanghai(clock())
                execution["retry_info"]["next_retry_at"] = _future_iso(clock, delay_minutes)
            finished = finish_execution(execution, module, status="SKIPPED")
            if exhausted:
                return finished
            last_retry_reason = precheck["error_code"]
            sleeper(delay_minutes * 60)
            parent_execution_id = execution_id
            attempt += 1
            continue

        # Network is up: attempt the real job.
        try:
            acquire_lock(execution_id, lock_file=lock_file, root_execution_id=root_execution_id)
        except LockBusy as exc:
            execution = new_execution(execution_id, job_name, current_trigger, cwd,
                                      previous_successful_execution_id=previous_successful_execution_id,
                                      module=module)
            execution["network_check"] = precheck
            execution["retry_info"].update({
                "retry_count": attempt, "max_retries": max_retries,
                "retry_delays_minutes": delays,
                "parent_execution_id": parent_execution_id, "root_execution_id": root_execution_id,
            })
            execution["warnings"].append(str(exc))
            execution["steps"].append(_skip_step_record(
                execution_id, execution["started_at"], str(exc), None, attempt))
            return finish_execution(execution, module, status="SKIPPED")

        execution = new_execution(execution_id, job_name, current_trigger, cwd,
                                  previous_successful_execution_id=previous_successful_execution_id,
                                  module=module)
        execution["network_check"] = precheck
        execution["retry_info"].update({
            "retry_count": attempt, "max_retries": max_retries,
            "retry_delays_minutes": delays, "retry_reason": last_retry_reason,
            "parent_execution_id": parent_execution_id, "root_execution_id": root_execution_id,
        })
        save_execution(execution)
        try:
            run_steps_fn(execution, module=module)
        except Exception as exc:
            release_lock(execution_id, lock_file=lock_file)
            error_code = classify_exception(exc)
            execution["errors"].append(str(exc))
            execution["retry_info"]["retry_reason"] = error_code
            retryable = error_code in RETRYABLE_CODES
            exhausted = attempt >= max_retries
            final_status = "SKIPPED" if error_code in NETWORK_LEVEL_CODES else "FAILED"
            if retryable and exhausted:
                execution["retry_info"]["waiting_for_catch_up"] = True
            if retryable and not exhausted:
                delay_minutes = delays[min(attempt, len(delays) - 1)]
                execution["retry_info"]["last_retry_at"] = isoformat_shanghai(clock())
                execution["retry_info"]["next_retry_at"] = _future_iso(clock, delay_minutes)
                finish_execution(execution, module, status=final_status)
                last_retry_reason = error_code
                sleeper(delay_minutes * 60)
                parent_execution_id = execution_id
                attempt += 1
                continue
            return finish_execution(execution, module, status=final_status)
        else:
            release_lock(execution_id, lock_file=lock_file)
            return finish_execution(execution, module)
