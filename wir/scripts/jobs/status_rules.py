from __future__ import annotations

from .config import EXIT_CODES


def status_from_steps(steps):
    statuses = [step.get("status") for step in steps]
    if any(status == "FAILED" for status in statuses):
        return "FAILED"
    if statuses and all(status == "SKIPPED" for status in statuses):
        return "SKIPPED"
    if any(status == "WARNING" for status in statuses):
        return "PARTIAL_SUCCESS"
    if any(status == "RUNNING" for status in statuses):
        return "RUNNING"
    return "SUCCESS"


def exit_code_for(status):
    return EXIT_CODES[status]


def weekly_archive_status(module_fact, archive_created, allow_partial_archive=False):
    if not module_fact:
        return False, "module fact is missing"
    if module_fact.get("partial_week") and not allow_partial_archive:
        return False, "partial_week=true; archive skipped"
    completeness = module_fact.get("module_completeness") or {}
    if completeness.get("status") != "COMPLETE":
        return False, "module completeness is not COMPLETE"
    for fact in module_fact.get("facts", []):
        if fact.get("data_status") == "STALE" or fact.get("validation_status") == "FAIL":
            return False, "required fact is stale or failed: %s" % fact.get("indicator")
    return archive_created, "archive created" if archive_created else "archive skipped"

