"""Guards US-equity time handling against silently regressing to constructs
that break under Python 3.7 (the project's floor interpreter).

The dev machine's default `python3` is 3.9, so a stray `zoneinfo` top-level
import or `date.fromisocalendar` call would pass locally yet break the
scheduled launchd jobs when they run under the 3.7 interpreter. These checks
run on ANY interpreter because they inspect source via `ast`, not runtime
behaviour.
"""
from __future__ import annotations

import ast
import unittest
from datetime import date, timedelta
from pathlib import Path

US_EQUITY_DIR = Path(__file__).resolve().parents[2] / "wir" / "scripts" / "us_equity"


def _module_level_imports(tree):
    """Import/ImportFrom statements that sit directly in the module body
    (i.e. NOT nested inside a function/try — those are allowed fallbacks)."""
    names = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.append(node.module or "")
    return names


def _all_call_attrs(tree):
    return [node.func.attr for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)]


class Py37CompatTests(unittest.TestCase):
    def _sources(self):
        return sorted(US_EQUITY_DIR.glob("*.py"))

    def test_no_top_level_zoneinfo_import(self):
        # zoneinfo is 3.9+ only; it may appear inside a guarded try/except fallback
        # (nested in a function), but never as a bare module-level import.
        for path in self._sources():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            self.assertNotIn("zoneinfo", _module_level_imports(tree),
                             "%s imports zoneinfo at module level (breaks 3.7)" % path.name)

    def test_no_fromisocalendar_calls(self):
        # date.fromisocalendar is 3.8+; use the local _date_from_isocalendar helper.
        for path in self._sources():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            self.assertNotIn("fromisocalendar", _all_call_attrs(tree),
                             "%s calls date.fromisocalendar (breaks 3.7)" % path.name)

    def test_ny_timezone_resolves_with_correct_dst(self):
        # Whatever tz backend resolved at import, it must apply real US DST.
        from wir.scripts.us_equity.time_utils import NY_TZ
        from datetime import datetime
        july = datetime(2026, 7, 8, 12, 0, tzinfo=NY_TZ).utcoffset()
        january = datetime(2026, 1, 8, 12, 0, tzinfo=NY_TZ).utcoffset()
        self.assertEqual(july, timedelta(hours=-4), "July must be EDT (UTC-4)")
        self.assertEqual(january, timedelta(hours=-5), "January must be EST (UTC-5)")

    def test_iso_week_helper_matches_stdlib_semantics(self):
        # Pin the replacement's correctness on known ISO-week anchors, so a
        # future rewrite can't quietly drift (independent of fromisocalendar).
        from wir.scripts.us_equity.time_utils import friday_of_week, week_period
        # 2026-W28: Monday 2026-07-06 .. Sunday 2026-07-12, Friday 2026-07-10
        self.assertEqual(week_period("2026-W28"),
                         {"start": "2026-07-06", "end": "2026-07-12"})
        self.assertEqual(friday_of_week("2026-W28"), date(2026, 7, 10))
        # 2021-W01 spans the year boundary (Monday 2021-01-04)
        self.assertEqual(week_period("2021-W01")["start"], "2021-01-04")


if __name__ == "__main__":
    unittest.main()
