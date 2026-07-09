from __future__ import annotations

from .models import Confidence


OFFICIAL_AUTHORITIES = (
    "OFFICIAL_GOVERNMENT",
    "OFFICIAL_EXCHANGE",
    "OFFICIAL_INDEX_PROVIDER",
)
KNOWN_VALIDATION = ("PASS", "PASS_WITH_STALE_BACKUP", "PRIMARY_ONLY")


def _is_official(authority):
    return authority in OFFICIAL_AUTHORITIES or authority == "VERIFIED_MARKET_SOURCE"


def compute_confidence(valid_facts, warnings=None):
    """Confidence reflects source authority and validation strength — NOT whether
    indicators are missing. Missingness is handled by completeness.
    """
    warnings = list(warnings or [])
    if not valid_facts:
        return Confidence("UNKNOWN", warnings + ["no valid indicator facts to assess"])

    reasons = []
    unknown_meta = False
    nonofficial_primary_only = []
    official_primary_only = []
    stale_backup = []
    non_pass = []

    for fact in valid_facts:
        authority = fact.source_authority
        vs = fact.validation_status
        if authority in (None, "UNKNOWN") or vs not in KNOWN_VALIDATION:
            unknown_meta = True
        official = _is_official(authority)
        if vs == "PASS_WITH_STALE_BACKUP":
            stale_backup.append(fact)
            reasons.append("%s backup source is stale" % fact.indicator)
        elif vs == "PRIMARY_ONLY":
            if official:
                official_primary_only.append(fact)
                reasons.append("%s uses official primary-only sources" % fact.indicator)
            else:
                nonofficial_primary_only.append(fact)
                reasons.append("%s is primary-only (non-official source)" % fact.indicator)
        elif vs == "PASS":
            pass
        else:
            non_pass.append(fact)

    reasons.extend(warnings)

    if unknown_meta:
        return Confidence("UNKNOWN", reasons or ["insufficient source/validation metadata"])

    if len(nonofficial_primary_only) >= 2:
        level = "LOW"
    elif not nonofficial_primary_only and not stale_backup and not official_primary_only and not warnings:
        level = "HIGH"
    else:
        level = "MEDIUM"

    if not reasons:
        reasons.append("all indicators cross-validated from fresh sources")
    return Confidence(level, reasons)
