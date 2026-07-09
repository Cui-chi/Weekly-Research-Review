from __future__ import annotations

from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT_DIR / "wir" / "data"

RAW_DIR = DATA_DIR / "raw" / "valuation"
NORMALIZED_DIR = DATA_DIR / "normalized" / "valuation"
VALIDATION_DIR = DATA_DIR / "validation" / "valuation"
FACTS_DIR = DATA_DIR / "facts" / "valuation_weekly"

SOURCE_VALIDATION_MD = VALIDATION_DIR / "a_share_valuation_source_validation.md"
VALIDATION_JSON = VALIDATION_DIR / "a_share_valuation_validation.json"

ASSET_MODULE = "A_SHARE"

# --- Data sources -------------------------------------------------------------
# 中证指数有限公司 (China Securities Index Co.) official endpoints.
#
# 1) index-perf: daily index performance series. The `peg` field is 滚动市盈率
#    (PE TTM) — caliber confirmed by matching the official indexValuation
#    snapshot where `pe`=静态市盈率 and `peg`=滚动市盈率 (frontend i18n mapping
#    PETTM:"滚动市盈率", and peg values are identical across both endpoints).
#    Supports both 000300 and 000510 with per-date history.
CSINDEX_PERF_URL = "https://www.csindex.com.cn/csindex-home/perf/index-perf"

# 2) indexValuation: official valuation snapshot (latest trade date only) for a
#    fixed set of major indexes. Provides 市净率 (PB) for 沪深300. Does NOT
#    include 中证A500 and does NOT support historical dates, so PB history only
#    accumulates from our own daily collection.
CSINDEX_VALUATION_URL = "https://www.csindex.com.cn/csindex-home/data-service/indexValuation"

CSINDEX_REFERER = "https://www.csindex.com.cn/"
SOURCE_NAME = "csindex_official"
SOURCE_AUTHORITY = "OFFICIAL_INDEX_PROVIDER"

# PE caliber selected from index-perf. `peg` is 滚动市盈率 (PE TTM). If this is
# ever repointed at a non-TTM field, the normalized column name must change too.
PE_FIELD = "pe_ttm"
PE_SOURCE_FIELD = "peg"

INDEXES = {
    "CSI300": {
        "index_code": "000300",
        "name": "沪深300",
        "valuation_indicator": "CSI300_VALUATION",
        "valuation_name": "沪深300估值",
        # indexValuation snapshot rows carry indexName (no indexCode); match by name.
        "snapshot_name": "沪深300",
        "pb_available": True,
    },
    "CSI_A500": {
        "index_code": "000510",
        "name": "中证A500",
        "valuation_indicator": "CSI_A500_VALUATION",
        "valuation_name": "中证A500估值",
        "snapshot_name": None,   # not covered by the official valuation snapshot
        "pb_available": False,   # PB 暂未接入：无可靠来源，不用ETF估值替代
    },
}

# --- Sanity-range warnings (advisory only, never auto-corrected) --------------
RANGE_WARNINGS = {
    "pe_ttm": {"min": 3.0, "max": 200.0},
    "pb": {"min": 0.2, "max": 30.0},
}

FETCH_WINDOW_DAYS = 90


def normalized_csv_path(indicator):
    return NORMALIZED_DIR / ("%s.csv" % indicator)


def weekly_fact_path(indicator):
    return FACTS_DIR / ("%s.json" % indicator)
