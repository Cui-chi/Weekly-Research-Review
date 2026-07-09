"""Normalized CSV persistence for US-equity series.

Idempotent merge by date: re-running never duplicates rows, never reorders
history, and an incoming batch can only extend or refresh rows — it never
deletes existing dates that the (windowed) fetch simply didn't cover.
"""
from __future__ import annotations

import csv
import os

from . import config
from .models import Observation, PriceBar


PRICE_FIELDS = ["date", "open", "high", "low", "close", "volume",
                "source", "source_authority", "fetched_at", "validation_status"]
VALUE_FIELDS = ["date", "value", "source", "source_authority", "fetched_at", "validation_status"]


def _write_rows(path, fieldnames, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp.%s" % os.getpid())
    with open(tmp, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    os.replace(tmp, path)
    return path


def _opt_float(raw):
    raw = (raw or "").strip()
    return float(raw) if raw else None


def read_price_csv(indicator):
    path = config.normalized_csv_path(indicator)
    if not path.exists():
        return []
    with open(path, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return [PriceBar(
        date=row["date"], open=float(row["open"]), high=float(row["high"]),
        low=float(row["low"]), close=float(row["close"]), volume=_opt_float(row.get("volume")),
        source=row["source"], source_authority=row["source_authority"],
        fetched_at=row["fetched_at"], validation_status=row["validation_status"],
    ) for row in rows]


def write_price_csv(indicator, bars):
    rows = [{
        "date": bar.date, "open": bar.open, "high": bar.high, "low": bar.low,
        "close": bar.close, "volume": "" if bar.volume is None else bar.volume,
        "source": bar.source, "source_authority": bar.source_authority,
        "fetched_at": bar.fetched_at, "validation_status": bar.validation_status,
    } for bar in sorted(bars, key=lambda b: b.date)]
    return _write_rows(config.normalized_csv_path(indicator), PRICE_FIELDS, rows)


def read_value_csv(indicator):
    path = config.normalized_csv_path(indicator)
    if not path.exists():
        return []
    with open(path, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return [Observation(
        date=row["date"], value=float(row["value"]), source=row["source"],
        source_authority=row["source_authority"], fetched_at=row["fetched_at"],
        validation_status=row["validation_status"],
    ) for row in rows]


def write_value_csv(indicator, observations):
    rows = [{
        "date": obs.date, "value": obs.value, "source": obs.source,
        "source_authority": obs.source_authority, "fetched_at": obs.fetched_at,
        "validation_status": obs.validation_status,
    } for obs in sorted(observations, key=lambda o: o.date)]
    return _write_rows(config.normalized_csv_path(indicator), VALUE_FIELDS, rows)


def merge_by_date(existing, incoming):
    """Upsert incoming records over existing by date. Returns (merged, stats)."""
    by_date = {item.date: item for item in existing}
    stats = {"added_records": 0, "updated_records": 0, "unchanged_records": 0}
    for item in incoming:
        current = by_date.get(item.date)
        if current is None:
            by_date[item.date] = item
            stats["added_records"] += 1
        else:
            same = all(
                getattr(current, field) == getattr(item, field)
                for field in ("date",) + (("open", "high", "low", "close", "volume")
                                          if isinstance(item, PriceBar) else ("value",))
            )
            if same:
                stats["unchanged_records"] += 1
            else:
                by_date[item.date] = item
                stats["updated_records"] += 1
    merged = sorted(by_date.values(), key=lambda entry: entry.date)
    return merged, stats
