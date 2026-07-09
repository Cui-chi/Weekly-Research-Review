from __future__ import annotations

import unittest

from wir.scripts.module_facts.a_share_builder import assemble
from tests.module_facts.helpers import build_fixture, current_five, valuation_payload


def build(indicators, required=None, optional=None):
    data_dir, req_path = build_fixture(indicators, required=required, optional=optional)
    return assemble("A_SHARE", requirements_path=req_path, data_dir=data_dir)


class FiveIndicatorTests(unittest.TestCase):
    def test_all_five_valid_is_complete(self):
        module, _ = build(current_five())
        comp = module["module_completeness"]
        self.assertEqual(comp["status"], "COMPLETE")
        self.assertEqual(comp["required_count"], 5)
        self.assertEqual(comp["available_count"], 5)
        indicators = {f["indicator"] for f in module["facts"]}
        self.assertIn("CSI300_VALUATION", indicators)
        self.assertIn("CSI_A500_VALUATION", indicators)

    def test_valuation_fact_fields_pass_through(self):
        module, _ = build(current_five())
        fact = next(f for f in module["facts"] if f["indicator"] == "CSI300_VALUATION")
        self.assertEqual(fact["pe_ttm"], 14.45)
        self.assertEqual(fact["pb"], 1.42)
        self.assertEqual(fact["pb_status"], "NO_HISTORY")
        self.assertEqual(fact["source_authority"], "OFFICIAL_INDEX_PROVIDER")

    def test_a500_valuation_pb_null_not_zero(self):
        module, _ = build(current_five())
        fact = next(f for f in module["facts"] if f["indicator"] == "CSI_A500_VALUATION")
        self.assertIsNone(fact["pb"])
        self.assertEqual(fact["pb_status"], "NOT_AVAILABLE")
        # pb暂未接入不影响该指标有效性（核心字段为pe_ttm）
        self.assertEqual(module["module_completeness"]["status"], "COMPLETE")

    def test_one_valuation_missing_is_partial(self):
        indicators = current_five()
        indicators["CSI_A500_VALUATION"]["payload"] = None
        module, _ = build(indicators)
        comp = module["module_completeness"]
        self.assertEqual(comp["status"], "PARTIAL")
        self.assertIn("CSI_A500_VALUATION", comp["missing_indicators"])

    def test_one_valuation_stale_is_partial(self):
        module, _ = build(current_five(CSI300_VALUATION={"data_status": "STALE"}))
        comp = module["module_completeness"]
        self.assertEqual(comp["status"], "PARTIAL")
        self.assertIn("CSI300_VALUATION", comp["failed_indicators"])

    def test_optional_valuation_missing_does_not_degrade(self):
        indicators = current_five()
        indicators["CSI_A500_VALUATION"]["payload"] = None
        required = [k for k in indicators if k != "CSI_A500_VALUATION"]
        module, _ = build(indicators, required=required, optional=["CSI_A500_VALUATION"])
        comp = module["module_completeness"]
        self.assertEqual(comp["status"], "COMPLETE")
        self.assertEqual(comp["required_count"], 4)
        self.assertNotIn("CSI_A500_VALUATION", comp["missing_indicators"])

    def test_required_valuation_missing_degrades(self):
        indicators = current_five()
        indicators["CSI300_VALUATION"]["payload"] = None
        module, _ = build(indicators)
        self.assertEqual(module["module_completeness"]["status"], "PARTIAL")

    def test_confidence_medium_with_official_primary_only(self):
        module, _ = build(current_five())
        conf = module["module_confidence"]
        self.assertEqual(conf["level"], "MEDIUM")
        reasons = " ".join(conf["reasons"])
        self.assertIn("CSI300_VALUATION uses official", reasons)

    def test_core_field_missing_counts_missing(self):
        indicators = current_five()
        indicators["CSI300_VALUATION"]["payload"] = valuation_payload(drop_value=True)
        module, _ = build(indicators)
        self.assertIn("CSI300_VALUATION", module["module_completeness"]["missing_indicators"])


if __name__ == "__main__":
    unittest.main()
