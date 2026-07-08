from __future__ import annotations


def validate_against_yahoo(primary_bars, yahoo_bars, threshold=0.0005, max_dates=20):
    if not yahoo_bars:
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
    yahoo_by_date = {bar.date: bar for bar in yahoo_bars}
    common_dates = sorted(set(primary_by_date).intersection(yahoo_by_date))[-max_dates:]
    rows = []
    failed = []
    for date_value in common_dates:
        primary = primary_by_date[date_value]
        backup = yahoo_by_date[date_value]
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
    latest_backup = max(yahoo_by_date.keys()) if yahoo_by_date else None
    backup_is_stale = bool(latest_primary and latest_backup and latest_backup < latest_primary)
    if failed:
        status = "FAIL"
    elif not rows:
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

