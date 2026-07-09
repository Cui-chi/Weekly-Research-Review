from __future__ import annotations

from datetime import datetime

from .time_utils import SHANGHAI_TZ, is_after_close, parse_date, previous_weekday


def validate_bar(bar):
    errors = []
    for field_name in ("open", "high", "low", "close"):
        value = getattr(bar, field_name)
        if value is None:
            errors.append("%s is empty" % field_name)
        elif value <= 0:
            errors.append("%s <= 0" % field_name)
    if not errors:
        if bar.high < bar.open:
            errors.append("high < open")
        if bar.high < bar.close:
            errors.append("high < close")
        if bar.low > bar.open:
            errors.append("low > open")
        if bar.low > bar.close:
            errors.append("low > close")
        if bar.high < bar.low:
            errors.append("high < low")
    return errors


def mark_validation_status(bars):
    for bar in bars:
        bar.validation_status = "PASS" if not validate_bar(bar) else "FAIL"
    return bars


def validate_series(bars, previous_latest_date=None, extreme_threshold=0.12):
    errors = []
    warnings = []
    dates = [bar.date for bar in bars]
    if len(set(dates)) != len(dates):
        errors.append("date is duplicated")
    if dates != sorted(dates):
        errors.append("date is not strictly ascending")
    if previous_latest_date and dates and max(dates) < previous_latest_date:
        errors.append("latest fetched date is earlier than local latest date")
    sorted_bars = sorted(bars, key=lambda item: item.date)
    for bar in sorted_bars:
        bar_errors = validate_bar(bar)
        if bar_errors:
            errors.append("%s: %s" % (bar.date, "; ".join(bar_errors)))
    for idx in range(1, len(sorted_bars)):
        prev = sorted_bars[idx - 1]
        current = sorted_bars[idx]
        if prev.close:
            change = abs(current.close / prev.close - 1)
            if change > extreme_threshold:
                warnings.append("%s daily close change %.4f exceeds %.4f" % (current.date, change, extreme_threshold))
    return {"errors": errors, "warnings": warnings}


def evaluate_freshness(primary_bars, backup_bars=None, checked_at=None):
    checked_at = checked_at or datetime.now(SHANGHAI_TZ)
    backup_bars = backup_bars or []
    latest_primary = max([bar.date for bar in primary_bars]) if primary_bars else None
    latest_backup = max([bar.date for bar in backup_bars]) if backup_bars else None
    if not latest_primary:
        return {
            "latest_primary_date": None,
            "latest_backup_date": latest_backup,
            "freshness_status": "UNKNOWN",
            "freshness_reason": "primary source has no usable data",
            "checked_at": checked_at.isoformat(),
        }
    if latest_backup and latest_backup > latest_primary:
        return {
            "latest_primary_date": latest_primary,
            "latest_backup_date": latest_backup,
            "freshness_status": "STALE",
            "freshness_reason": "backup source has a later trading date than primary source",
            "checked_at": checked_at.isoformat(),
        }
    latest_date = parse_date(latest_primary)
    today = checked_at.date()
    weekday = today.weekday()
    status = "UNKNOWN"
    reason = "calendar is not available for a definitive trading-day decision"
    if weekday >= 5:
        expected = previous_weekday(today)
        if latest_date >= expected:
            status = "FRESH"
            reason = "weekend; latest primary date is the prior weekday or later"
        else:
            status = "STALE"
            reason = "weekend; latest primary date is earlier than the prior weekday"
    else:
        if latest_date == today:
            status = "FRESH"
            reason = "weekday; latest primary date is today"
        elif latest_date == previous_weekday(today) and not is_after_close(checked_at):
            status = "FRESH"
            reason = "weekday before close; latest primary date is previous weekday"
        elif latest_date < previous_weekday(today):
            status = "STALE"
            reason = "weekday; latest primary date is earlier than previous weekday"
    return {
        "latest_primary_date": latest_primary,
        "latest_backup_date": latest_backup,
        "freshness_status": status,
        "freshness_reason": reason,
        "checked_at": checked_at.isoformat(),
    }


def validate_against_backup(primary_bars, backup_bars, threshold=0.0005, max_dates=20, primary_only=False):
    if primary_only:
        return {
            "common_dates_count": 0,
            "max_close_diff_pct": None,
            "avg_close_diff_pct": None,
            "failed_dates": [],
            "backup_latest_date": None,
            "backup_is_stale": True,
            "validation_status": "PRIMARY_ONLY",
            "rows": [],
        }
    if not backup_bars:
        return {
            "common_dates_count": 0,
            "max_close_diff_pct": None,
            "avg_close_diff_pct": None,
            "failed_dates": [],
            "backup_latest_date": None,
            "backup_is_stale": True,
            "validation_status": "UNAVAILABLE",
            "rows": [],
        }
    primary_by_date = {bar.date: bar for bar in primary_bars}
    backup_by_date = {bar.date: bar for bar in backup_bars}
    common_dates = sorted(set(primary_by_date).intersection(backup_by_date))[-max_dates:]
    rows = []
    failed = []
    for date_value in common_dates:
        primary = primary_by_date[date_value]
        backup = backup_by_date[date_value]
        diff = abs(primary.close - backup.close) / primary.close
        status = "PASS" if diff <= threshold else "FAIL"
        if status == "FAIL":
            failed.append(date_value)
        rows.append(
            {
                "date": date_value,
                "primary_close": primary.close,
                "backup_close": backup.close,
                "close_diff_pct": diff,
                "validation_status": status,
            }
        )
    latest_primary = max(primary_by_date.keys()) if primary_by_date else None
    latest_backup = max(backup_by_date.keys()) if backup_by_date else None
    backup_is_stale = bool(latest_primary and latest_backup and latest_backup < latest_primary)
    if failed:
        status = "FAIL"
    elif len(rows) < max_dates:
        status = "UNAVAILABLE"
    elif backup_is_stale:
        status = "PASS_WITH_STALE_BACKUP"
    else:
        status = "PASS"
    diffs = [row["close_diff_pct"] for row in rows]
    return {
        "common_dates_count": len(rows),
        "max_close_diff_pct": max(diffs) if diffs else None,
        "avg_close_diff_pct": sum(diffs) / len(diffs) if diffs else None,
        "failed_dates": failed,
        "backup_latest_date": latest_backup,
        "backup_is_stale": backup_is_stale,
        "validation_status": status,
        "rows": rows,
    }

