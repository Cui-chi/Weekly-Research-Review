from __future__ import annotations

import unittest

from wir.scripts.module_facts.a_share_builder import assemble
from tests.module_facts.helpers import (
    build_fixture,
    current_three,
    index_payload,
    turnover_payload,
)


def build(indicators, required=None):
    data_dir, req_path = build_fixture(indicators, required=required)
    return assemble("A_SHARE", requirements_path=req_path, data_dir=data_dir)


class CompletenessTests(unittest.TestCase):
    def test_primary_only_but_valid_is_complete(self):
        module, _ = build(current_three(csi300_validation="PRIMARY_ONLY",
                                        a500_validation="PRIMARY_ONLY",
                                        turnover_validation="PRIMARY_ONLY"))
        self.assertEqual(module["module_completeness"]["status"], "COMPLETE")

    def test_stale_backup_but_valid_is_complete(self):
        module, _ = build(current_three(csi300_validation="PASS_WITH_STALE_BACKUP",
                                        a500_validation="PASS",
                                        turnover_validation="PASS"))
        self.assertEqual(module["module_completeness"]["status"], "COMPLETE")

    def test_single_missing_is_partial(self):
        indicators = current_three()
        indicators["CSI300"]["payload"] = None
        module, _ = build(indicators)
        self.assertEqual(module["module_completeness"]["status"], "PARTIAL")

    def test_all_unavailable_is_failed(self):
        indicators = current_three()
        for key in indicators:
            indicators[key]["payload"] = None
        module, _ = build(indicators)
        self.assertEqual(module["module_completeness"]["status"], "FAILED")

    def test_stale_data_status_is_failed_indicator(self):
        module, _ = build(current_three(turnover_validation="PRIMARY_ONLY",
                                        A_SHARE_TURNOVER={"data_status": "STALE"}))
        self.assertIn("A_SHARE_TURNOVER", module["module_completeness"]["failed_indicators"])


class ConfidenceTests(unittest.TestCase):
    def test_high_when_all_pass(self):
        # All indicators fresh dual-source validated (PASS), no stale/primary-only.
        indicators = current_three(csi300_validation="PASS", a500_validation="PASS",
                                   turnover_validation="PASS")
        module, _ = build(indicators)
        self.assertEqual(module["module_confidence"]["level"], "HIGH")

    def test_medium_official_single_plus_nonofficial_crosschecked(self):
        # Turnover = official single source (PRIMARY_ONLY OFFICIAL_EXCHANGE),
        # CSI300 = non-official but historically cross-checked with stale backup,
        # CSI_A500 = PASS (fresh). Only one non-official primary-only -> not LOW.
        indicators = current_three(csi300_validation="PASS_WITH_STALE_BACKUP",
                                   a500_validation="PASS",
                                   turnover_validation="PRIMARY_ONLY")
        module, _ = build(indicators)
        self.assertEqual(module["module_confidence"]["level"], "MEDIUM")

    def test_medium_current_real_profile(self):
        module, _ = build(current_three())
        self.assertEqual(module["module_confidence"]["level"], "MEDIUM")
        reasons = " ".join(module["module_confidence"]["reasons"])
        self.assertIn("CSI300 backup source is stale", reasons)
        self.assertIn("CSI_A500 is primary-only", reasons)
        self.assertIn("A_SHARE_TURNOVER uses official", reasons)

    def test_low_multiple_nonofficial_primary_only(self):
        indicators = current_three(csi300_validation="PRIMARY_ONLY",
                                   a500_validation="PRIMARY_ONLY",
                                   turnover_validation="PASS")
        module, _ = build(indicators)
        self.assertEqual(module["module_confidence"]["level"], "LOW")

    def test_unknown_when_metadata_insufficient(self):
        indicators = current_three()
        indicators["A_SHARE_TURNOVER"]["authority"] = "UNKNOWN"
        module, _ = build(indicators)
        self.assertEqual(module["module_confidence"]["level"], "UNKNOWN")

    def test_source_authority_and_validation_are_separate_fields(self):
        module, _ = build(current_three())
        turnover = next(f for f in module["facts"] if f["indicator"] == "A_SHARE_TURNOVER")
        self.assertEqual(turnover["source_authority"], "OFFICIAL_EXCHANGE")
        self.assertEqual(turnover["validation_status"], "PRIMARY_ONLY")


if __name__ == "__main__":
    unittest.main()
