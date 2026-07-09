from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


STALE_DATA_STATUSES = ("STALE", "UNKNOWN")
FAILED_VALIDATION_STATUSES = ("FAIL", "UNAVAILABLE")


@dataclass
class IndicatorFact:
    """Common internal representation loaded from a single-indicator fact file."""

    indicator: str
    type: str
    name: str
    source_authority: str
    exists: bool = False
    core_present: bool = False
    week_id: Optional[str] = None
    partial_week: Optional[bool] = None
    value: Optional[float] = None
    data_status: Optional[str] = None
    validation_status: Optional[str] = None
    output_values: Dict[str, Optional[float]] = field(default_factory=dict)
    week_id_conflict: bool = False
    load_error: Optional[str] = None

    def is_valid(self) -> bool:
        return (
            self.exists
            and self.core_present
            and self.value is not None
            and not self.week_id_conflict
            and self.data_status not in STALE_DATA_STATUSES
            and self.validation_status not in FAILED_VALIDATION_STATUSES
        )

    def to_output(self) -> dict:
        out = {
            "type": self.type,
            "indicator": self.indicator,
            "name": self.name,
            "partial_week": self.partial_week,
            "data_status": self.data_status,
            "validation_status": self.validation_status,
            "source_authority": self.source_authority,
        }
        # Place indicator-specific numeric fields (e.g. weekly_return or the
        # turnover metrics) alongside the shared metadata.
        for key, val in self.output_values.items():
            out[key] = val
        if self.week_id_conflict:
            out["week_id"] = self.week_id
            out["week_id_conflict"] = True
        return out


@dataclass
class Completeness:
    status: str
    required_count: int
    available_count: int
    missing_indicators: List[str]
    failed_indicators: List[str]

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "required_count": self.required_count,
            "available_count": self.available_count,
            "missing_indicators": self.missing_indicators,
            "failed_indicators": self.failed_indicators,
        }


@dataclass
class Confidence:
    level: str
    reasons: List[str]

    def to_dict(self) -> dict:
        return {"level": self.level, "reasons": self.reasons}
