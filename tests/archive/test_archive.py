from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import wir.scripts.module_facts.archive as archive_mod
from wir.scripts.module_facts.archive import ArchiveError, archive_module, list_archives, read_archive


def module_dict(week_id="2026-W28", partial=False, completeness="COMPLETE", confidence="MEDIUM"):
    return {
        "module": "A_SHARE",
        "week_id": week_id,
        "partial_week": partial,
        "module_completeness": {"status": completeness},
        "module_confidence": {"level": confidence, "reasons": []},
        "facts": [{"indicator": "CSI300", "latest_trade_date": "2026-07-07"}],
        "generated_at": "2026-07-08T15:00:00+08:00",
        "builder_version": "1.0",
    }


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        patcher = mock.patch.object(archive_mod, "ARCHIVE_ROOT", self.tmp)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_first_archive(self):
        payload, path = archive_module("A_SHARE", module_dict=module_dict())
        self.assertTrue(path.exists())
        self.assertEqual(payload["archive_metadata"]["version"], 1)
        self.assertEqual(payload["archive_metadata"]["week_id"], "2026-W28")
        self.assertEqual(payload["archive_metadata"]["data_cutoff"], "2026-07-07")
        self.assertEqual(payload["archive_metadata"]["module_completeness"], "COMPLETE")
        self.assertEqual(read_archive(path)["module_fact"]["week_id"], "2026-W28")

    def test_duplicate_archive_refused(self):
        archive_module("A_SHARE", module_dict=module_dict())
        with self.assertRaises(ArchiveError):
            archive_module("A_SHARE", module_dict=module_dict())

    def test_new_version(self):
        archive_module("A_SHARE", module_dict=module_dict())
        payload, path = archive_module("A_SHARE", module_dict=module_dict(), new_version=True)
        self.assertEqual(payload["archive_metadata"]["version"], 2)
        self.assertEqual(len(list_archives("A_SHARE")), 2)

    def test_partial_week_blocked_by_default(self):
        with self.assertRaises(ArchiveError):
            archive_module("A_SHARE", module_dict=module_dict(partial=True))
        # explicit override allowed
        payload, _ = archive_module("A_SHARE", module_dict=module_dict(partial=True), allow_partial=True)
        self.assertTrue(payload["archive_metadata"]["partial_week"])

    def test_invalid_structure_refused(self):
        broken = module_dict()
        del broken["module_confidence"]
        with self.assertRaises(ArchiveError):
            archive_module("A_SHARE", module_dict=broken)

    def test_archive_file_is_readonly(self):
        _, path = archive_module("A_SHARE", module_dict=module_dict())
        mode = os.stat(path).st_mode & 0o777
        self.assertEqual(mode, 0o444)
        with self.assertRaises(PermissionError):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("overwrite")

    def test_atomic_no_partial_file_on_failure(self):
        bad = module_dict()
        bad["extra"] = {1, 2}  # not JSON-serializable -> serialization fails before replace
        with self.assertRaises(TypeError):
            archive_module("A_SHARE", module_dict=bad)
        directory = self.tmp / "A_SHARE"
        leftovers = [p.name for p in directory.iterdir()] if directory.exists() else []
        self.assertEqual([n for n in leftovers if n.endswith(".tmp")], [])

    def test_missing_week_id_refused(self):
        broken = module_dict(week_id="")
        with self.assertRaises(ArchiveError):
            archive_module("A_SHARE", module_dict=broken)


if __name__ == "__main__":
    unittest.main()
