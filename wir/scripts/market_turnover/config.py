from __future__ import annotations

from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT_DIR / "wir" / "data"

RAW_DIR = DATA_DIR / "raw" / "market_turnover"
RAW_SSE_DIR = RAW_DIR / "sse"
RAW_SZSE_DIR = RAW_DIR / "szse"

NORMALIZED_DIR = DATA_DIR / "normalized" / "market_turnover"
NORMALIZED_CSV = NORMALIZED_DIR / "a_share_daily.csv"

VALIDATION_DIR = DATA_DIR / "validation" / "turnover"
SOURCE_VALIDATION_MD = VALIDATION_DIR / "a_share_turnover_source_validation.md"
IMPLEMENTATION_REPORT_MD = VALIDATION_DIR / "a_share_turnover_implementation_report.md"
VALIDATION_JSON = VALIDATION_DIR / "a_share_turnover_validation.json"
TEST_RESULTS_JSON = VALIDATION_DIR / "a_share_turnover_test_results.json"

FACTS_MARKET_DIR = DATA_DIR / "facts" / "market"
WEEKLY_FACT_JSON = FACTS_MARKET_DIR / "a_share_turnover_weekly.json"

MODULE_FACTS_DIR = DATA_DIR / "facts" / "modules"
A_SHARE_MODULE_FACT = MODULE_FACTS_DIR / "a_share_weekly.json"

INDICATOR = "A_SHARE_TURNOVER"
INDICATOR_NAME = "沪深A股成交额"
ASSET_MODULE = "A_SHARE"

# --- Data sources ------------------------------------------------------------
# Shanghai Stock Exchange: official daily "股票成交概况" (每日股票情况) endpoint.
# PRODUCT_CODE 17 is the exchange's aggregate "股票" figure = 主板A + 主板B + 科创板,
# which excludes funds/ETF/bonds/repos/options.
SSE_URL = "http://query.sse.com.cn/commonQuery.do"
SSE_SQL_ID = "COMMON_SSE_SJ_GPSJ_CJGK_MRGK_C"
SSE_STOCK_PRODUCT_CODE = "17"
SSE_REFERER = "http://www.sse.com.cn/"
SSE_SOURCE_NAME = "sse_official"

# Shenzhen Stock Exchange: official "市场总貌 - 证券类别统计" report.
# The top-level "股票" row = 主板A + 主板B + 创业板A; funds/ETF/bonds/options are
# separate top-level rows and therefore excluded.
SZSE_URL = "http://www.szse.cn/api/report/ShowReport/data"
SZSE_CATALOG_ID = "1803_sczm"
SZSE_TAB_KEY = "tab1"
SZSE_STOCK_LABEL = "股票"
SZSE_REFERER = "http://www.szse.cn/market/overview/index.html"
SZSE_SOURCE_NAME = "szse_official"

# Raw source unit is 亿元 (100 million CNY). Internal storage unit is CNY (元).
YI_TO_CNY = 100000000  # 1亿元 = 100,000,000元

# --- Magnitude sanity bounds (per single market, in CNY) ---------------------
# Historical single-market stock turnover has ranged roughly 0.6万亿 ~ 1.8万亿元.
# The task asks to guard against unit confusion (亿元 mistaken for 元). We warn,
# but do not auto-correct, when a single market falls outside [10亿元, 10万亿元].
SINGLE_MARKET_MIN_CNY = 1_000_000_000        # 10亿元
SINGLE_MARKET_MAX_CNY = 10_000_000_000_000   # 10万亿元

# Day-over-day relative jump above this only triggers a warning, never a failure.
EXTREME_JUMP_THRESHOLD = 0.60

ROLLING_WINDOW = 20
