from __future__ import annotations

from . import config
from .completeness import compute_completeness
from .confidence import compute_confidence
from .loaders import load_all
from .time_utils import isoformat_shanghai, week_period


def _resolve_week_id(facts, required, requested_week_id, lag_tolerant=frozenset()):
    """Resolve the module week_id and flag any indicator that disagrees.

    Never silently picks one of several conflicting week_ids: the chosen target
    is either the explicitly requested id or the latest present id, and every
    indicator whose fact is on a different week is marked as a conflict.

    Indicators in `lag_tolerant` (official series with a known publication lag,
    e.g. the Fed H.10 dollar index) neither vote for the target week nor get
    flagged as conflicts — their fact still carries its own true week_id.
    """
    present = [facts[i].week_id for i in required
               if facts[i].exists and facts[i].week_id and i not in lag_tolerant]
    if requested_week_id is not None:
        target = requested_week_id
    else:
        target = max(present) if present else None

    conflicts = []
    for indicator in required:
        fact = facts[indicator]
        if indicator in lag_tolerant:
            continue
        if fact.exists and fact.week_id and target and fact.week_id != target:
            fact.week_id_conflict = True
            conflicts.append({"indicator": indicator, "week_id": fact.week_id})
    return target, conflicts


def assemble(module="A_SHARE", week_id=None, requirements_path=config.CONFIG_PATH,
             data_dir=config.DATA_DIR, generated_at=None):
    """Build the module fact dict and return it with builder metadata.

    Returns (module_dict, meta). module_dict is the clean, spec-compliant payload
    written to disk; meta carries conflicts/warnings for CLI reporting.
    """
    requirements = config.load_requirements(module, requirements_path)
    required = requirements["required_indicators"]
    optional = requirements.get("optional_indicators", [])
    all_indicators = list(required) + [i for i in optional if i not in required]
    facts = load_all(module, requirements, data_dir=data_dir)

    lag_tolerant = frozenset(
        indicator for indicator, cfg in requirements["indicators"].items()
        if cfg.get("week_lag_tolerant")
    )
    target_week_id, conflicts = _resolve_week_id(facts, all_indicators, week_id,
                                                 lag_tolerant=lag_tolerant)

    # Completeness counts required indicators only; optional ones are surfaced
    # in the facts list (and confidence) but never fail the module.
    completeness = compute_completeness(facts, required)
    valid_indicators = [i for i in all_indicators if facts[i].is_valid()]
    valid_facts = [facts[i] for i in valid_indicators]

    warnings = []
    partial_flags = {facts[i].partial_week for i in valid_indicators
                     if i not in lag_tolerant}
    if len(partial_flags) > 1:
        warnings.append("partial_week is inconsistent across indicators")
    if conflicts:
        warnings.append(
            "week_id conflict vs %s: %s"
            % (target_week_id, ", ".join("%s=%s" % (c["indicator"], c["week_id"]) for c in conflicts))
        )

    confidence = compute_confidence(valid_facts, warnings)
    module_partial = any(facts[i].partial_week for i in valid_indicators)

    # Output every readable fact (so the module file also surfaces stale/failed
    # ones); missing files appear only in completeness.missing_indicators.
    output_facts = [facts[i].to_output() for i in all_indicators if facts[i].exists and facts[i].core_present]

    module_dict = {
        "module": module,
        "week_id": target_week_id,
        "period": week_period(target_week_id),
        "partial_week": module_partial,
        "module_completeness": completeness.to_dict(),
        "module_confidence": confidence.to_dict(),
        # Backward-compatibility only: module_status == module_completeness.status.
        # It no longer carries confidence; see migration notes in the report.
        "module_status": completeness.status,
        "facts": output_facts,
        "generated_at": generated_at or isoformat_shanghai(),
        "builder_version": config.BUILDER_VERSION,
    }
    meta = {
        "week_id": target_week_id,
        "conflicts": conflicts,
        "warnings": warnings,
        "completeness": completeness,
        "confidence": confidence,
        "facts": facts,
        "required": required,
        "optional": optional,
    }
    return module_dict, meta


def build_module_facts(module="A_SHARE", week_id=None, requirements_path=config.CONFIG_PATH,
                       data_dir=config.DATA_DIR, generated_at=None):
    module_dict, _meta = assemble(
        module, week_id=week_id, requirements_path=requirements_path,
        data_dir=data_dir, generated_at=generated_at,
    )
    return module_dict
