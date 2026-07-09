from __future__ import annotations

from datetime import datetime, timedelta, timezone


SHANGHAI_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")


def now_shanghai():
    return datetime.now(SHANGHAI_TZ)


def isoformat_shanghai(dt=None):
    return (dt or now_shanghai()).astimezone(SHANGHAI_TZ).isoformat()


def parse_iso(value):
    if value is None:
        return None
    return datetime.fromisoformat(value)


def duration_ms(started_at, finished_at):
    start = parse_iso(started_at) if isinstance(started_at, str) else started_at
    end = parse_iso(finished_at) if isinstance(finished_at, str) else finished_at
    if not start or not end:
        return None
    return int((end - start).total_seconds() * 1000)


def week_id_for(dt=None):
    dt = dt or now_shanghai()
    iso = dt.date().isocalendar()
    return "%04d-W%02d" % (iso[0], iso[1])

