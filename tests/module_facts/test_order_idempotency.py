from __future__ import annotations

import copy
import unittest

from wir.scripts.module_facts.a_share_builder import assemble
from tests.module_facts.helpers import build_fixture, current_three


def _business(module):
    clone = copy.deepcopy(module)
    clone.pop("generated_at", None)
    return clone


class OrderIdempotencyTests(unittest.TestCase):
    def test_repeated_build_is_identical(self):
        data_dir, req_path = build_fixture(current_three())
        first, _ = assemble("A_SHARE", requirements_path=req_path, data_dir=data_dir)
        second, _ = assemble("A_SHARE", requirements_path=req_path, data_dir=data_dir)
        self.assertEqual(_business(first), _business(second))

    def test_result_depends_only_on_file_contents(self):
        # Two fixtures with identical fact contents (simulating index-first vs
        # turnover-first collector runs) must yield identical business fields.
        data_dir_a, req_a = build_fixture(current_three())
        data_dir_b, req_b = build_fixture(current_three())
        result_a, _ = assemble("A_SHARE", requirements_path=req_a, data_dir=data_dir_a)
        result_b, _ = assemble("A_SHARE", requirements_path=req_b, data_dir=data_dir_b)
        self.assertEqual(_business(result_a), _business(result_b))

    def test_builder_does_not_modify_single_indicator_files(self):
        indicators = current_three()
        data_dir, req_path = build_fixture(indicators)
        before = {}
        for rel in ("facts/CSI300.json", "facts/CSI_A500.json", "facts/A_SHARE_TURNOVER.json"):
            before[rel] = (data_dir / rel).read_bytes()
        assemble("A_SHARE", requirements_path=req_path, data_dir=data_dir)
        for rel, content in before.items():
            self.assertEqual((data_dir / rel).read_bytes(), content, "%s was modified" % rel)


if __name__ == "__main__":
    unittest.main()
