from __future__ import annotations

import json
import os
from pathlib import Path

from .config import EXECUTIONS_DIR, LATEST_JSON, SUMMARIES_DIR
from .time_utils import isoformat_shanghai, parse_iso, week_id_for


def atomic_write_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    json.loads(text)
    tmp = path.with_name(path.name + ".tmp.%s" % os.getpid())
    tmp.write_text(text, encoding="utf-8")
    os.replace(str(tmp), str(path))
    return path


def execution_path(execution_id):
    return EXECUTIONS_DIR / ("%s.json" % execution_id)


def save_execution(execution):
    return atomic_write_json(execution_path(execution["execution_id"]), execution)


def load_execution(execution_id):
    return json.loads(execution_path(execution_id).read_text(encoding="utf-8"))


def safe_load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception as exc:
        return {"_load_error": str(exc), "_path": str(path)}


def list_executions(limit=None, job_prefix=None):
    EXECUTIONS_DIR.mkdir(parents=True, exist_ok=True)
    items = []
    for path in EXECUTIONS_DIR.glob("*.json"):
        payload = safe_load_json(path)
        if "_load_error" in payload:
            continue
        if job_prefix and not (payload.get("job_name") or "").startswith(job_prefix):
            continue
        items.append(payload)
    items.sort(key=lambda item: item.get("started_at") or "", reverse=True)
    return items[:limit] if limit else items


def load_latest(latest_path=None):
    latest_path = latest_path or LATEST_JSON
    if not latest_path.exists():
        return None
    return safe_load_json(latest_path)


def latest_successful_execution(job_prefix=None, latest_path=None):
    latest = load_latest(latest_path)
    if latest and latest.get("latest_successful_execution_id"):
        try:
            return load_execution(latest["latest_successful_execution_id"])
        except Exception:
            return None
    for item in list_executions(job_prefix=job_prefix):
        if item.get("status") in ("SUCCESS", "PARTIAL_SUCCESS"):
            return item
    return None


def update_latest(execution, latest_path=None):
    latest_path = latest_path or LATEST_JSON
    current = load_latest(latest_path) or {}
    latest_success_id = current.get("latest_successful_execution_id")
    latest_success_finished = current.get("latest_successful_finished_at")
    if execution.get("status") in ("SUCCESS", "PARTIAL_SUCCESS"):
        latest_success_id = execution["execution_id"]
        latest_success_finished = execution.get("finished_at")
    latest_failed_id = current.get("latest_failed_execution_id")
    if execution.get("status") == "FAILED":
        latest_failed_id = execution["execution_id"]
    payload = {
        "latest_execution_id": execution["execution_id"],
        "latest_status": execution.get("status"),
        "latest_job_name": execution.get("job_name"),
        "latest_trigger_type": execution.get("trigger_type"),
        "latest_started_at": execution.get("started_at"),
        "latest_finished_at": execution.get("finished_at"),
        "latest_successful_execution_id": latest_success_id,
        "latest_successful_finished_at": latest_success_finished,
        "latest_failed_execution_id": latest_failed_id,
        "latest_data_result": execution.get("data_result") or {},
        "updated_at": isoformat_shanghai(),
    }
    return atomic_write_json(latest_path, payload)


def build_weekly_summary(week_id=None, job_prefix="A_SHARE"):
    week_id = week_id or week_id_for()
    executions = [item for item in list_executions(job_prefix=job_prefix)
                  if item.get("started_at", "").startswith(week_id[:4])]
    week_executions = []
    for item in executions:
        try:
            if week_id_for(parse_iso(item.get("started_at"))) == week_id:
                week_executions.append(item)
        except Exception:
            continue
    counts = {"SUCCESS": 0, "PARTIAL_SUCCESS": 0, "FAILED": 0, "SKIPPED": 0}
    failure_steps = {}
    durations = []
    latest_success = None
    latest_failure = None
    archive_file = None
    archive_done = False
    for item in week_executions:
        status = item.get("status")
        if status in counts:
            counts[status] += 1
        if status in ("SUCCESS", "PARTIAL_SUCCESS"):
            latest_success = max(latest_success or "", item.get("finished_at") or "")
        if status == "FAILED":
            latest_failure = max(latest_failure or "", item.get("finished_at") or "")
        if item.get("duration_ms") is not None:
            durations.append(item["duration_ms"])
        data_result = item.get("data_result") or {}
        if data_result.get("archive_created"):
            archive_done = True
            archive_file = data_result.get("archive_file")
        for step in item.get("steps", []):
            if step.get("status") == "FAILED":
                failure_steps[step["step"]] = failure_steps.get(step["step"], 0) + 1
    payload = {
        "week_id": week_id,
        "execution_count": len(week_executions),
        "success_count": counts["SUCCESS"],
        "partial_success_count": counts["PARTIAL_SUCCESS"],
        "failed_count": counts["FAILED"],
        "skipped_count": counts["SKIPPED"],
        "latest_success_finished_at": latest_success,
        "latest_failed_finished_at": latest_failure,
        "failed_step_counts": failure_steps,
        "avg_duration_ms": int(sum(durations) / len(durations)) if durations else None,
        "archive_completed": archive_done,
        "archive_file": archive_file,
        "job_prefix": job_prefix,
        "updated_at": isoformat_shanghai(),
    }
    # A_SHARE keeps the original filename; other modules get a suffixed file.
    name = "%s.json" % week_id if job_prefix == "A_SHARE" else "%s_%s.json" % (week_id, job_prefix.lower())
    atomic_write_json(SUMMARIES_DIR / name, payload)
    return payload

