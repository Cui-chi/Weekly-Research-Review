from __future__ import annotations

import unittest

import wir.scripts.index_collector.module_facts as idx_mf
import wir.scripts.market_turnover.module_facts as mt_mf
import wir.scripts.index_collector.run as idx_run
import wir.scripts.market_turnover.run as mt_run


class CollectorDeprecationTests(unittest.TestCase):
    """Guards: single-indicator collectors must no longer aggregate/write the
    module file. Their module_facts modules are thin wrappers that only delegate.
    """

    def test_index_collector_module_facts_is_thin_wrapper(self):
        self.assertTrue(hasattr(idx_mf, "build_and_write_module"))
        # Old self-aggregation entry points must be gone.
        self.assertFalse(hasattr(idx_mf, "build_module_facts"))
        self.assertFalse(hasattr(idx_mf, "write_module_facts"))

    def test_turnover_module_facts_is_thin_wrapper(self):
        self.assertTrue(hasattr(mt_mf, "build_and_write_module"))
        self.assertFalse(hasattr(mt_mf, "upsert_module_fact"))
        self.assertFalse(hasattr(mt_mf, "compute_module_status"))

    def test_collector_runs_do_not_import_local_aggregators(self):
        # index_collector.run must not pull build_module_facts/write_module_facts
        # into its namespace (it delegates to the unified builder instead).
        self.assertFalse(hasattr(idx_run, "build_module_facts"))
        self.assertFalse(hasattr(idx_run, "write_module_facts"))
        self.assertFalse(hasattr(mt_run, "upsert_module_fact"))


if __name__ == "__main__":
    unittest.main()
