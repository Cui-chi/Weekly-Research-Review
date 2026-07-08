from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT_DIR / "wir" / "data"
RAW_DIR = DATA_DIR / "raw" / "csi300"
NORMALIZED_DIR = DATA_DIR / "normalized"
VALIDATION_DIR = DATA_DIR / "validation"
FACTS_DIR = DATA_DIR / "facts"
LOGS_DIR = ROOT_DIR / "wir" / "logs"

CSI300_CODE = "000300"
CSI300_INDICATOR = "CSI300"

EASTMONEY_URL = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
EASTMONEY_PARAMS = {
    "secid": "1.000300",
    "klt": "101",
    "fqt": "0",
    "end": "20500101",
    "iscca": "1",
    "fields1": "f1,f2,f3,f4,f5,f6",
    "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
}

YAHOO_URL = "https://query1.finance.yahoo.com/v8/finance/chart/000300.SS"

NORMALIZED_CSV = NORMALIZED_DIR / "csi300_daily.csv"
VALIDATION_JSON = VALIDATION_DIR / "csi300_validation.json"
WEEKLY_FACT_JSON = FACTS_DIR / "csi300_weekly.json"
IMPLEMENTATION_REPORT = VALIDATION_DIR / "csi300_implementation_report.md"
TEST_RESULTS_JSON = VALIDATION_DIR / "csi300_test_results.json"

