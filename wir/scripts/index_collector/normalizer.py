from __future__ import annotations

import csv
from collections import OrderedDict

from .config import normalized_csv_path
from .models import DailyBar


CSV_FIELDS = [
    "date",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "amount",
    "source",
    "fetched_at",
    "validation_status",
]


def read_daily_csv(indicator):
    path = normalized_csv_path(indicator)
    if not path.exists():
        return []
    rows = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            rows.append(
                DailyBar(
                    date=row["date"],
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row["volume"]),
                    amount=None if row.get("amount") in (None, "") else float(row["amount"]),
                    source=row["source"],
                    fetched_at=row["fetched_at"],
                    validation_status=row.get("validation_status") or "UNVALIDATED",
                )
            )
    return rows


def write_daily_csv(indicator, bars):
    path = normalized_csv_path(indicator)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for bar in sorted(bars, key=lambda item: item.date):
            row = bar.to_dict()
            if row["amount"] is None:
                row["amount"] = ""
            writer.writerow(row)
    return path


def latest_date(bars):
    if not bars:
        return None
    return max(bar.date for bar in bars)


def drop_dates(bars, dates_to_drop):
    return [bar for bar in bars if bar.date not in dates_to_drop]


def merge_bars(existing_bars, fetched_bars):
    merged = OrderedDict()
    for bar in sorted(existing_bars, key=lambda item: item.date):
        merged[bar.date] = bar
    added = 0
    updated = 0
    unchanged = 0
    for bar in sorted(fetched_bars, key=lambda item: item.date):
        if bar.date not in merged:
            added += 1
        else:
            old = merged[bar.date]
            old_tuple = (old.open, old.high, old.low, old.close, old.volume, old.amount, old.validation_status)
            new_tuple = (bar.open, bar.high, bar.low, bar.close, bar.volume, bar.amount, bar.validation_status)
            if old_tuple != new_tuple:
                updated += 1
            else:
                unchanged += 1
        merged[bar.date] = bar
    return list(merged.values()), {
        "added_records": added,
        "updated_records": updated,
        "unchanged_records": unchanged,
        "existing_records_before": len(existing_bars),
        "total_records_after": len(merged),
    }
