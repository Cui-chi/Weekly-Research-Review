from __future__ import annotations

import csv
from collections import OrderedDict

from . import config
from .models import ValuationBar


CSV_FIELDS = [
    "date",
    "pe_ttm",
    "pb",
    "source",
    "source_authority",
    "fetched_at",
    "validation_status",
]


def _opt_float(value):
    if value in (None, ""):
        return None
    return float(value)


def read_daily_csv(indicator, path=None):
    path = path or config.normalized_csv_path(indicator)
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = []
        for row in reader:
            rows.append(
                ValuationBar(
                    date=row["date"],
                    pe_ttm=_opt_float(row.get("pe_ttm")),
                    pb=_opt_float(row.get("pb")),
                    source=row.get("source") or "",
                    source_authority=row.get("source_authority") or "",
                    fetched_at=row.get("fetched_at") or "",
                    validation_status=row.get("validation_status") or "UNVALIDATED",
                )
            )
        return rows


def write_daily_csv(indicator, bars, path=None):
    path = path or config.normalized_csv_path(indicator)
    path.parent.mkdir(parents=True, exist_ok=True)
    sorted_bars = sorted(bars, key=lambda item: item.date)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for bar in sorted_bars:
            row = bar.to_dict()
            for key in ("pe_ttm", "pb"):
                if row[key] is None:
                    row[key] = ""   # empty, never 0
            writer.writerow(row)


def latest_date(bars):
    if not bars:
        return None
    return max(bar.date for bar in bars)


def merge_bars(existing_bars, fetched_bars):
    """Field-level upsert keyed by date.

    A fetched bar's None field never clobbers an existing value — e.g. a PE-only
    refetch must not erase a previously collected PB for the same date.
    """
    merged = OrderedDict()
    for bar in sorted(existing_bars, key=lambda item: item.date):
        merged[bar.date] = bar
    added = 0
    updated = 0
    unchanged = 0
    for bar in sorted(fetched_bars, key=lambda item: item.date):
        if bar.date not in merged:
            merged[bar.date] = bar
            added += 1
            continue
        old = merged[bar.date]
        new_pe = bar.pe_ttm if bar.pe_ttm is not None else old.pe_ttm
        new_pb = bar.pb if bar.pb is not None else old.pb
        combined = ValuationBar(
            date=bar.date,
            pe_ttm=new_pe,
            pb=new_pb,
            source=bar.source or old.source,
            source_authority=bar.source_authority or old.source_authority,
            fetched_at=bar.fetched_at or old.fetched_at,
            validation_status=bar.validation_status,
        )
        if (old.pe_ttm, old.pb) != (combined.pe_ttm, combined.pb):
            updated += 1
        else:
            unchanged += 1
            combined = ValuationBar(**{**old.to_dict()})
        merged[bar.date] = combined
    return list(merged.values()), {
        "added_records": added,
        "updated_records": updated,
        "unchanged_records": unchanged,
        "total_records_after": len(merged),
    }
