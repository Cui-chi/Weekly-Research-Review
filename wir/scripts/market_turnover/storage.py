from __future__ import annotations

import csv
from collections import OrderedDict

from . import config
from .models import DailyTurnover


CSV_FIELDS = [
    "date",
    "sse_stock_amount_cny",
    "szse_stock_amount_cny",
    "total_a_share_amount_cny",
    "sse_source",
    "szse_source",
    "fetched_at",
    "validation_status",
]


def _opt_float(value):
    if value in (None, ""):
        return None
    return float(value)


def read_daily_csv(path=config.NORMALIZED_CSV):
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = []
        for row in reader:
            rows.append(
                DailyTurnover(
                    date=row["date"],
                    sse_stock_amount_cny=_opt_float(row.get("sse_stock_amount_cny")),
                    szse_stock_amount_cny=_opt_float(row.get("szse_stock_amount_cny")),
                    total_a_share_amount_cny=_opt_float(row.get("total_a_share_amount_cny")),
                    sse_source=row.get("sse_source") or "",
                    szse_source=row.get("szse_source") or "",
                    fetched_at=row.get("fetched_at") or "",
                    validation_status=row.get("validation_status") or "UNVALIDATED",
                )
            )
        return rows


def write_daily_csv(records, path=config.NORMALIZED_CSV):
    path.parent.mkdir(parents=True, exist_ok=True)
    sorted_records = sorted(records, key=lambda item: item.date)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for record in sorted_records:
            row = record.to_dict()
            for key in ("sse_stock_amount_cny", "szse_stock_amount_cny", "total_a_share_amount_cny"):
                if row[key] is None:
                    row[key] = ""
            writer.writerow(row)


def latest_date(records):
    if not records:
        return None
    return max(record.date for record in records)


def merge_records(existing_records, fetched_records):
    """Idempotent upsert of fetched records into existing, keyed by date."""
    merged = OrderedDict()
    for record in sorted(existing_records, key=lambda item: item.date):
        merged[record.date] = record
    existing_dates = set(merged.keys())
    added = 0
    updated = 0
    unchanged = 0
    for record in sorted(fetched_records, key=lambda item: item.date):
        if record.date not in merged:
            added += 1
        else:
            old = merged[record.date]
            old_tuple = (
                old.sse_stock_amount_cny,
                old.szse_stock_amount_cny,
                old.total_a_share_amount_cny,
                old.validation_status,
            )
            new_tuple = (
                record.sse_stock_amount_cny,
                record.szse_stock_amount_cny,
                record.total_a_share_amount_cny,
                record.validation_status,
            )
            if old_tuple != new_tuple:
                updated += 1
            else:
                unchanged += 1
        merged[record.date] = record
    return list(merged.values()), {
        "added_records": added,
        "updated_records": updated,
        "unchanged_records": unchanged,
        "existing_records_before": len(existing_dates),
        "total_records_after": len(merged),
    }
