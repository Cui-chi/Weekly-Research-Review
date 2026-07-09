from __future__ import annotations

from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[3]
JOBS_DIR = ROOT_DIR / "wir" / "data" / "jobs"
EXECUTIONS_DIR = JOBS_DIR / "executions"
SUMMARIES_DIR = JOBS_DIR / "summaries"
SCHEDULER_STATE_DIR = JOBS_DIR / "scheduler"
LATEST_JSON = JOBS_DIR / "latest.json"
LOCK_FILE = SCHEDULER_STATE_DIR / "a_share_wir.lock"
VALIDATION_REPORT = ROOT_DIR / "wir" / "data" / "validation" / "jobs" / "a_share_wir_scheduler_implementation_report.md"
TEST_RESULTS_JSON = ROOT_DIR / "wir" / "data" / "validation" / "jobs" / "a_share_wir_scheduler_test_results.json"

JOB_DAILY = "A_SHARE_DAILY_REFRESH"
JOB_WEEKLY = "A_SHARE_WEEKLY_ARCHIVE"
JOB_US_DAILY = "US_EQUITY_DAILY_REFRESH"
JOB_US_WEEKLY = "US_EQUITY_WEEKLY_ARCHIVE"

JOB_MODULES = {
    JOB_DAILY: "A_SHARE",
    JOB_WEEKLY: "A_SHARE",
    JOB_US_DAILY: "US_EQUITY",
    JOB_US_WEEKLY: "US_EQUITY",
}

TRIGGERS = ("SCHEDULED", "MANUAL", "CATCH_UP", "RETRY")
JOB_STATUSES = ("RUNNING", "SUCCESS", "PARTIAL_SUCCESS", "FAILED", "SKIPPED")
STEP_STATUSES = ("PENDING", "RUNNING", "SUCCESS", "WARNING", "FAILED", "SKIPPED")
STEPS = (
    "PRECHECK",
    "INDEX_FETCH",
    "TURNOVER_FETCH",
    "VALUATION_FETCH",
    "INDEX_FACTS",
    "TURNOVER_FACTS",
    "VALUATION_FACTS",
    "MODULE_BUILD",
    "ARCHIVE",
    "WEB_DATA_BUILD",
    "POST_VALIDATION",
)
STEPS_US = (
    "PRECHECK",
    "INDEX_FETCH",
    "YIELD_FETCH",
    "DOLLAR_FETCH",
    "VIX_FETCH",
    "VALUATION_FETCH",
    "FACTS_BUILD",
    "MODULE_BUILD",
    "ARCHIVE",
    "WEB_DATA_BUILD",
    "POST_VALIDATION",
)
MODULE_STEPS = {"A_SHARE": STEPS, "US_EQUITY": STEPS_US}

# Per-module job locks: modules may run in parallel, but the same module never
# runs concurrently. A_SHARE keeps the original lock filename.
MODULE_LOCKS = {
    "A_SHARE": SCHEDULER_STATE_DIR / "a_share_wir.lock",
    "US_EQUITY": SCHEDULER_STATE_DIR / "us_equity_wir.lock",
}

# Per-module latest pointers. A_SHARE keeps the original latest.json path.
MODULE_LATEST = {
    "A_SHARE": LATEST_JSON,
    "US_EQUITY": JOBS_DIR / "latest_us_equity.json",
}


def module_for_job(job_name):
    if job_name not in JOB_MODULES:
        raise ValueError("unsupported job: %s" % job_name)
    return JOB_MODULES[job_name]


def steps_for_module(module):
    return MODULE_STEPS[module]


def lock_file_for(module):
    return MODULE_LOCKS[module]


def latest_json_for(module):
    return MODULE_LATEST[module]

EXIT_CODES = {
    "SUCCESS": 0,
    "FAILED": 1,
    "PARTIAL_SUCCESS": 2,
    "SKIPPED": 3,
}

