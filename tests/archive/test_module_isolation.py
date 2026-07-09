from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import wir.scripts.module_facts.archive as archive_mod
from wir.scripts.module_facts.archive import ArchiveError, archive_module, list_archives


def module_dict(module, week_id="2026-W28"):
    return {
        "module": module,
        "week_id": week_id,
        "partial_week": False,
        "module_completeness": {"status": "COMPLETE"},
        "module_confidence": {"level": "MEDIUM", "reasons": []},
        "facts": [{"indicator": "X", "latest_trade_date": "2026-07-08"}],
        "generated_at": "2026-07-09T09:00:00+08:00",
        "builder_version": "1.0",
    }


class ArchiveModuleIsolationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        patcher = mock.patch.object(archive_mod, "ARCHIVE_ROOT", self.tmp)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_us_first_archive(self):
        payload, path = archive_module("US_EQUITY", module_dict=module_dict("US_EQUITY"))
        self.assertIn("US_EQUITY", str(path))
        self.assertEqual(payload["archive_metadata"]["module"], "US_EQUITY")
        self.assertEqual(payload["archive_metadata"]["version"], 1)

    def test_a_share_and_us_archives_are_isolated(self):
        archive_module("A_SHARE", module_dict=module_dict("A_SHARE"))
        archive_module("US_EQUITY", module_dict=module_dict("US_EQUITY"))
        a_entries = list_archives("A_SHARE")
        us_entries = list_archives("US_EQUITY")
        self.assertEqual(len(a_entries), 1)
        self.assertEqual(len(us_entries), 1)
        # 同周次各自 v1，互不占用版本号，目录物理隔离
        self.assertEqual(a_entries[0][1], 1)
        self.assertEqual(us_entries[0][1], 1)
        self.assertNotEqual(a_entries[0][2].parent, us_entries[0][2].parent)

    def test_us_partial_week_refused_by_default(self):
        payload = module_dict("US_EQUITY")
        payload["partial_week"] = True
        with self.assertRaises(ArchiveError):
            archive_module("US_EQUITY", module_dict=payload)

    def test_us_new_version(self):
        archive_module("US_EQUITY", module_dict=module_dict("US_EQUITY"))
        with self.assertRaises(ArchiveError):
            archive_module("US_EQUITY", module_dict=module_dict("US_EQUITY"))
        payload, _ = archive_module("US_EQUITY", module_dict=module_dict("US_EQUITY"),
                                    new_version=True)
        self.assertEqual(payload["archive_metadata"]["version"], 2)
        # A股目录不受美股 v2 影响
        self.assertEqual(list_archives("A_SHARE"), [])


if __name__ == "__main__":
    unittest.main()
