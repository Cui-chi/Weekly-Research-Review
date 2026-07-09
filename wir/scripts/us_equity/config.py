"""US equity module data-source configuration (single source of truth).

Source decisions are recorded in
wir/data/validation/us_equity/us_equity_source_validation.md. Calibers:
- Index prices: Yahoo chart API (^NDX / ^GSPC), cross-validated against the
  official-channel FRED series (NASDAQ100 / SP500) on common dates.
- Yields: FRED DGS10 / DFII10 / DFII5 (H.15, percent, daily, T+1 publication).
- Dollar: FRED DTWEXBGS — Federal Reserve Broad Nominal Dollar Index. This is
  NOT the ICE DXY and must never be presented as DXY.
- VIX: Cboe official daily-history CSV.
"""
from __future__ import annotations

from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT_DIR / "wir" / "data"
RAW_DIR = DATA_DIR / "raw" / "us_equity"
NORMALIZED_DIR = DATA_DIR / "normalized" / "us_equity"
FACTS_DIR = DATA_DIR / "facts" / "us_equity_weekly"
VALIDATION_DIR = DATA_DIR / "validation" / "us_equity"
SOURCE_VALIDATION_MD = VALIDATION_DIR / "us_equity_source_validation.md"
IMPLEMENTATION_REPORT_MD = VALIDATION_DIR / "us_equity_wir_v1_implementation_report.md"

MODULE = "US_EQUITY"

FRED_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
CBOE_VIX_URL = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"

REQUEST_TIMEOUT = 20
HISTORY_DAYS = 120  # fetch window for daily series

# type: index_return | yield | market_indicator
INDICATORS = {
    "NASDAQ100": {
        "type": "index_return",
        "name": "纳斯达克100",
        "primary": {"source": "yahoo", "symbol": "^NDX"},
        "backup": {"source": "fred", "series": "NASDAQ100"},
        "source_authority": "NON_OFFICIAL_MARKET_SOURCE",
        "backup_authority": "OFFICIAL_GOVERNMENT",
    },
    "SP500": {
        "type": "index_return",
        "name": "标普500",
        "primary": {"source": "yahoo", "symbol": "^GSPC"},
        "backup": {"source": "fred", "series": "SP500"},
        "source_authority": "NON_OFFICIAL_MARKET_SOURCE",
        "backup_authority": "OFFICIAL_GOVERNMENT",
    },
    "US10Y_NOMINAL_YIELD": {
        "type": "yield",
        "name": "美国10年期国债名义收益率",
        "primary": {"source": "fred", "series": "DGS10"},
        "source_authority": "OFFICIAL_GOVERNMENT",
        "unit": "percent",
        "publication_lag_business_days": 1,
        "allow_negative": True,
    },
    "US10Y_REAL_YIELD": {
        "type": "yield",
        "name": "美国10年期TIPS实际利率",
        "primary": {"source": "fred", "series": "DFII10"},
        "source_authority": "OFFICIAL_GOVERNMENT",
        "unit": "percent",
        "publication_lag_business_days": 1,
        "allow_negative": True,
    },
    "US5Y_REAL_YIELD": {
        "type": "yield",
        "name": "美国5年期TIPS实际利率",
        "primary": {"source": "fred", "series": "DFII5"},
        "source_authority": "OFFICIAL_GOVERNMENT",
        "unit": "percent",
        "publication_lag_business_days": 1,
        "allow_negative": True,
    },
    "DOLLAR_INDEX": {
        "type": "market_indicator",
        # 真实口径：美联储广义名义美元指数（H.10），发布存在约一周滞后。禁止标注为DXY。
        "name": "美联储广义美元指数",
        "caliber": "FED_BROAD_NOMINAL_DOLLAR_INDEX",
        "caliber_note": "美联储H.10广义名义美元指数，非ICE美元指数DXY",
        "primary": {"source": "fred", "series": "DTWEXBGS"},
        "source_authority": "OFFICIAL_GOVERNMENT",
        "allow_negative": False,
        # H.10 publishes weekly (Mondays) covering through the prior Friday.
        "fresh_max_calendar_days": 12,
        "unknown_max_calendar_days": 19,
    },
    "VIX": {
        "type": "market_indicator",
        "name": "VIX波动率指数",
        "caliber": "CBOE_VIX_INDEX",
        "primary": {"source": "cboe_vix"},
        "source_authority": "OFFICIAL_EXCHANGE",
        "allow_negative": False,
    },
}

# Advisory ranges: out-of-range values warn but are never auto-corrected.
RANGE_WARNINGS = {
    "US10Y_NOMINAL_YIELD": (-1.0, 20.0),
    "US10Y_REAL_YIELD": (-5.0, 15.0),
    "US5Y_REAL_YIELD": (-5.0, 15.0),
    "DOLLAR_INDEX": (60.0, 200.0),
    "VIX": (5.0, 150.0),
}

# Cross-source close comparison tolerance for index prices (relative).
CROSS_CHECK_TOLERANCE = 0.005
CROSS_CHECK_MIN_COMMON_DAYS = 5
BACKUP_FRESH_MAX_BUSINESS_DAYS = 2


def indicator_config(indicator):
    if indicator not in INDICATORS:
        raise KeyError("unknown US_EQUITY indicator: %s" % indicator)
    return INDICATORS[indicator]


def indicators_of_type(fact_type):
    return [key for key, cfg in INDICATORS.items() if cfg["type"] == fact_type]


def normalized_csv_path(indicator):
    return NORMALIZED_DIR / ("%s.csv" % indicator)


def weekly_fact_path(indicator):
    return FACTS_DIR / ("%s.json" % indicator)
