from __future__ import annotations

from .execution_store import latest_successful_execution
from .data_result import extract_data_result, latest_trade_key


def needs_catch_up(module="A_SHARE"):
    from .config import latest_json_for

    latest_success = latest_successful_execution(job_prefix=module,
                                                 latest_path=latest_json_for(module))
    current = extract_data_result(module)
    if not latest_success:
        return True, "no previous successful execution"
    key = latest_trade_key(module)
    last_result = latest_success.get("data_result") or {}
    if not current.get(key):
        return True, "current facts have no latest trade date"
    if last_result.get(key) != current.get(key):
        return True, "facts latest date differs from latest successful job"
    return False, "no catch-up gap detected"


def find_unresolved_network_executions(module, resolving_execution, limit=100):
    """Executions still marked waiting_for_catch_up that fall strictly between
    the previous success and `resolving_execution` — i.e. not yet linked to
    any success. Excludes `resolving_execution` itself.
    """
    from .execution_store import list_executions

    items = list_executions(limit=limit, job_prefix=module)
    others = [item for item in items if item.get("execution_id") != resolving_execution.get("execution_id")]

    prior_success_started = None
    for item in others:  # newest-first
        if item.get("status") in ("SUCCESS", "PARTIAL_SUCCESS"):
            prior_success_started = item.get("started_at")
            break

    current_started = resolving_execution.get("started_at") or ""
    pending = []
    for item in others:
        retry_info = item.get("retry_info") or {}
        if not retry_info.get("waiting_for_catch_up"):
            continue
        started = item.get("started_at") or ""
        if prior_success_started and started <= prior_success_started:
            continue  # already resolved by an earlier success
        if started >= current_started:
            continue  # not prior to the resolving execution
        pending.append(item["execution_id"])
    return pending


def apply_catch_up_linkage(execution, module):
    """If `execution` succeeded, link any previously-pending network-wait
    executions it resolves. No-op (and idempotent) when there is nothing to
    link — safe to call on every finished execution, not just CATCH_UP ones,
    since a normal SCHEDULED/MANUAL success is just as much a resolution.
    """
    if execution.get("status") not in ("SUCCESS", "PARTIAL_SUCCESS"):
        return execution
    pending_ids = find_unresolved_network_executions(module, execution)
    if not pending_ids:
        return execution
    from .execution_store import save_execution
    from .time_utils import isoformat_shanghai

    execution["catch_up_info"] = {
        "catch_up_for_execution_ids": pending_ids,
        "catch_up_result": "SUCCESS",
        "catch_up_completed_at": isoformat_shanghai(),
    }
    save_execution(execution)
    return execution

