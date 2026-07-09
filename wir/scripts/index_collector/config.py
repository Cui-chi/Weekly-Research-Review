from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional


ROOT_DIR = Path(__file__).resolve().parents[3]
CONFIG_PATH = ROOT_DIR / "wir" / "config" / "index_sources.json"
DATA_DIR = ROOT_DIR / "wir" / "data"
RAW_DIR = DATA_DIR / "raw" / "index"
NORMALIZED_INDEX_DIR = DATA_DIR / "normalized" / "index_daily"
VALIDATION_INDEX_DIR = DATA_DIR / "validation" / "index"
FACTS_INDEX_DIR = DATA_DIR / "facts" / "index_weekly"
MODULE_FACTS_DIR = DATA_DIR / "facts" / "modules"
IMPLEMENTATION_REPORT = DATA_DIR / "validation" / "index_collector_implementation_report.md"
TEST_RESULTS_JSON = DATA_DIR / "validation" / "index_collector_test_results.json"

EASTMONEY_URL = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
EASTMONEY_BASE_PARAMS = {
    "klt": "101",
    "fqt": "0",
    "end": "20500101",
    "iscca": "1",
    "fields1": "f1,f2,f3,f4,f5,f6",
    "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
}
YAHOO_URL_TEMPLATE = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"


@dataclass
class IndexConfig:
    indicator: str
    asset_module: str
    name: str
    code: str
    primary_source: str
    eastmoney_secid: str
    backup_source: Optional[str]
    yahoo_symbol: Optional[str]
    enabled: bool = True
    validation_mode: Optional[str] = None
    source_notes: Optional[str] = None


def load_index_configs(path=CONFIG_PATH) -> Dict[str, IndexConfig]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    configs = {}
    for indicator, item in payload.items():
        configs[indicator] = IndexConfig(indicator=indicator, **item)
    return configs


def get_index_config(indicator, path=CONFIG_PATH):
    configs = load_index_configs(path)
    if indicator not in configs:
        raise KeyError("unknown indicator: %s" % indicator)
    return configs[indicator]


def enabled_indicators(module=None):
    configs = load_index_configs()
    result = []
    for indicator, cfg in configs.items():
        if cfg.enabled and (module is None or cfg.asset_module == module):
            result.append(indicator)
    return result


def normalized_csv_path(indicator):
    return NORMALIZED_INDEX_DIR / ("%s.csv" % indicator)


def validation_json_path(indicator):
    return VALIDATION_INDEX_DIR / ("%s.json" % indicator)


def weekly_fact_path(indicator):
    return FACTS_INDEX_DIR / ("%s.json" % indicator)


def module_fact_path(module):
    return MODULE_FACTS_DIR / ("%s_weekly.json" % module.lower())

