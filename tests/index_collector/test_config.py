import unittest

from wir.scripts.index_collector.config import get_index_config, load_index_configs


class IndexConfigTests(unittest.TestCase):
    def test_load_configs(self):
        configs = load_index_configs()
        self.assertIn("CSI300", configs)
        self.assertIn("CSI_A500", configs)

    def test_csi300_config(self):
        config = get_index_config("CSI300")
        self.assertEqual(config.eastmoney_secid, "1.000300")
        self.assertEqual(config.yahoo_symbol, "000300.SS")

    def test_csi_a500_config_verified_primary(self):
        config = get_index_config("CSI_A500")
        self.assertEqual(config.code, "000510")
        self.assertEqual(config.eastmoney_secid, "1.000510")
        self.assertEqual(config.validation_mode, "PRIMARY_ONLY")


if __name__ == "__main__":
    unittest.main()

