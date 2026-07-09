from __future__ import annotations

import unittest

from wir.scripts.module_facts.a_share_builder import assemble, build_module_facts
from tests.module_facts.helpers import build_fixture, current_three, index_payload, turnover_payload


def build(indicators, required=None, week_id=None):
    data_dir, req_path = build_fixture(indicators, required=required)
    return assemble("A_SHARE", week_id=week_id, requirements_path=req_path, data_dir=data_dir)


class AggregationTests(unittest.TestCase):
    def test_all_three_valid(self):
        module, meta = build(current_three())
        self.assertEqual(module["module_completeness"]["status"], "COMPLETE")
        self.assertEqual(len(module["facts"]), 3)
        indicators = {f["indicator"] for f in module["facts"]}
        self.assertEqual(indicators, {"CSI300", "CSI_A500", "A_SHARE_TURNOVER"})

    def test_one_fact_missing(self):
        indicators = current_three()
        indicators["A_SHARE_TURNOVER"]["payload"] = None  # file absent
        module, _ = build(indicators)
        self.assertEqual(module["module_completeness"]["status"], "PARTIAL")
        self.assertIn("A_SHARE_TURNOVER", module["module_completeness"]["missing_indicators"])

    def test_one_fact_validation_failed(self):
        indicators = current_three(turnover_validation="FAIL")
        module, _ = build(indicators)
        self.assertEqual(module["module_completeness"]["status"], "PARTIAL")
        self.assertIn("A_SHARE_TURNOVER", module["module_completeness"]["failed_indicators"])

    def test_all_facts_failed(self):
        indicators = current_three(csi300_validation="FAIL", a500_validation="UNAVAILABLE",
                                   turnover_validation="FAIL")
        module, _ = build(indicators)
        self.assertEqual(module["module_completeness"]["status"], "FAILED")

    def test_week_id_inconsistent_flags_conflict(self):
        indicators = current_three()
        indicators["CSI_A500"]["payload"] = index_payload(week_id="2026-W27", validation="PRIMARY_ONLY",
                                                          name="中证A500")
        module, meta = build(indicators)
        # Latest week (W28) chosen as target; W27 indicator flagged, not silently kept.
        self.assertEqual(module["week_id"], "2026-W28")
        self.assertTrue(any(c["indicator"] == "CSI_A500" for c in meta["conflicts"]))
        self.assertIn("CSI_A500", module["module_completeness"]["failed_indicators"])

    def test_partial_week_inconsistent_warns(self):
        indicators = current_three()
        indicators["CSI300"]["payload"] = index_payload(validation="PASS", partial_week=False, name="沪深300")
        module, meta = build(indicators)
        self.assertTrue(any("partial_week is inconsistent" in w for w in meta["warnings"]))

    def test_core_field_missing_is_not_available(self):
        indicators = current_three()
        indicators["CSI300"]["payload"] = index_payload(validation="PASS", drop_value=True, name="沪深300")
        module, _ = build(indicators)
        self.assertIn("CSI300", module["module_completeness"]["missing_indicators"])
        self.assertEqual(module["module_completeness"]["status"], "PARTIAL")

    def test_period_and_status_compat_field(self):
        module = build_module_facts_via(current_three())
        self.assertEqual(module["period"]["start"], "2026-07-06")
        self.assertEqual(module["period"]["end"], "2026-07-12")
        # Backward-compat: module_status mirrors completeness.status.
        self.assertEqual(module["module_status"], module["module_completeness"]["status"])


def build_module_facts_via(indicators):
    data_dir, req_path = build_fixture(indicators)
    return build_module_facts("A_SHARE", requirements_path=req_path, data_dir=data_dir)


if __name__ == "__main__":
    unittest.main()
