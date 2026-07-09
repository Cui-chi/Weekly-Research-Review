from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from wir.scripts.module_facts.storage import read_module_facts, write_module_facts_atomic


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.path = self.dir / "a_share_weekly.json"

    def test_write_then_read(self):
        payload = {"module": "A_SHARE", "module_status": "COMPLETE"}
        write_module_facts_atomic(payload, path=self.path)
        self.assertEqual(read_module_facts(self.path), payload)

    def test_atomic_failure_preserves_old_file(self):
        good = {"module": "A_SHARE", "value": 1}
        write_module_facts_atomic(good, path=self.path)
        # A set is not JSON-serializable -> serialization fails before replace.
        with self.assertRaises(TypeError):
            write_module_facts_atomic({"bad": {1, 2, 3}}, path=self.path)
        # Old file intact, no leftover temp files.
        self.assertEqual(read_module_facts(self.path), good)
        leftovers = [p for p in self.dir.iterdir() if p.name.endswith(".tmp")]
        self.assertEqual(leftovers, [])

    def test_written_json_is_valid(self):
        write_module_facts_atomic({"a": 1, "b": [1, 2]}, path=self.path)
        json.loads(self.path.read_text(encoding="utf-8"))  # must not raise


if __name__ == "__main__":
    unittest.main()
