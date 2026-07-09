from __future__ import annotations

from .execution_store import build_weekly_summary


def rebuild_current_week_summary():
    return build_weekly_summary()

