from __future__ import annotations

from .models import Completeness


def compute_completeness(facts_by_indicator, required):
    """Completeness reflects presence + validity of required indicators only.

    A valid-but-primary-only or stale-backup indicator (data still valid) counts
    as available. Missing files or absent core fields are 'missing'; present but
    invalid (stale data, FAIL/UNAVAILABLE validation, week_id conflict, failed
    computation) are 'failed'.
    """
    missing = []
    failed = []
    available = 0
    for indicator in required:
        fact = facts_by_indicator.get(indicator)
        if fact is None or not fact.exists or not fact.core_present:
            missing.append(indicator)
            continue
        if fact.is_valid():
            available += 1
        else:
            failed.append(indicator)

    if available == len(required) and not missing and not failed:
        status = "COMPLETE"
    elif available >= 1:
        status = "PARTIAL"
    else:
        status = "FAILED"

    return Completeness(
        status=status,
        required_count=len(required),
        available_count=available,
        missing_indicators=missing,
        failed_indicators=failed,
    )
