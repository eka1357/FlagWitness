"""Deterministic policy engine: validation, inverse ops, eligibility, and ranking."""

from __future__ import annotations

from dataclasses import dataclass

from flagwitness.domain.digest import compute_operations_digest
from flagwitness.domain.models import (
    CandidateEvaluation,
    CheckResult,
    CheckStatus,
    CohortBreakdown,
    EnvironmentSnapshot,
    FeatureConfig,
    FixtureIdentitySpec,
    FlagOperation,
    OperationAction,
    ProposedCandidate,
)


class PolicyValidationError(ValueError):
    """Raised when a proposed operation or candidate violates safety policy."""


def validate_operations(
    operations: list[FlagOperation],
    snapshot: EnvironmentSnapshot,
    allowed_features: set[str],
    allowed_segments: set[str],
    max_ops: int = 4,
) -> list[FlagOperation]:
    """Strictly validate typed flag operations against snapshot & allowlists."""
    if not operations:
        raise PolicyValidationError("Operations list cannot be empty.")
    if len(operations) > max_ops:
        raise PolicyValidationError(f"Operation count {len(operations)} exceeds limit {max_ops}.")

    feature_map = {f.name: f for f in snapshot.features}
    segment_map = {s.name: s for s in snapshot.segments}

    seen_targets: set[tuple[str, str | None]] = set()
    validated: list[FlagOperation] = []

    for op in operations:
        if op.feature_name not in allowed_features:
            raise PolicyValidationError(
                f"Feature '{op.feature_name}' is not in scenario allowlist."
            )
        if op.feature_name not in feature_map:
            raise PolicyValidationError(
                f"Feature '{op.feature_name}' does not exist in live Flagsmith snapshot."
            )

        if op.action == OperationAction.SET_DEFAULT:
            if op.enabled is None:
                raise PolicyValidationError("set_default requires explicit boolean 'enabled'.")
            if op.segment_name is not None:
                raise PolicyValidationError("set_default must not specify segment_name.")
            key = (op.feature_name, None)
        elif op.action in (
            OperationAction.UPSERT_SEGMENT_OVERRIDE,
            OperationAction.DELETE_SEGMENT_OVERRIDE,
        ):
            if not op.segment_name:
                raise PolicyValidationError(f"{op.action} requires segment_name.")
            if op.segment_name not in allowed_segments:
                raise PolicyValidationError(
                    f"Segment '{op.segment_name}' is not in scenario allowlist."
                )
            if op.segment_name not in segment_map:
                raise PolicyValidationError(
                    f"Segment '{op.segment_name}' does not exist in live Flagsmith project."
                )
            if (
                op.action == OperationAction.UPSERT_SEGMENT_OVERRIDE
                and op.enabled is None
            ):
                raise PolicyValidationError(
                    "upsert_segment_override requires explicit boolean 'enabled'."
                )
            key = (op.feature_name, op.segment_name)
        else:
            raise PolicyValidationError(f"Unsupported operation action: {op.action}")

        if key in seen_targets:
            raise PolicyValidationError(
                f"Duplicate operation targeting {op.feature_name} / {op.segment_name or 'default'}."
            )
        seen_targets.add(key)
        validated.append(op)

    return validated


def compute_inverse_operations(
    operations: list[FlagOperation],
    baseline_snapshot: EnvironmentSnapshot,
) -> list[FlagOperation]:
    """Compute exact inverse FlagOperations to restore baseline_snapshot state."""
    feature_map: dict[str, FeatureConfig] = {f.name: f for f in baseline_snapshot.features}
    inverses: list[FlagOperation] = []

    for op in reversed(operations):
        feat = feature_map.get(op.feature_name)
        if feat is None:
            raise PolicyValidationError(
                f"Cannot compute inverse: feature '{op.feature_name}' absent from baseline."
            )

        if op.action == OperationAction.SET_DEFAULT:
            inverses.append(
                FlagOperation(
                    action=OperationAction.SET_DEFAULT,
                    feature_name=feat.name,
                    enabled=feat.enabled,
                    value=feat.value,
                )
            )
        elif op.action in (
            OperationAction.UPSERT_SEGMENT_OVERRIDE,
            OperationAction.DELETE_SEGMENT_OVERRIDE,
        ):
            assert op.segment_name is not None
            existing = next(
                (ov for ov in feat.segment_overrides if ov.segment_name == op.segment_name),
                None,
            )
            if existing is None:
                inverses.append(
                    FlagOperation(
                        action=OperationAction.DELETE_SEGMENT_OVERRIDE,
                        feature_name=feat.name,
                        segment_name=op.segment_name,
                    )
                )
            else:
                inverses.append(
                    FlagOperation(
                        action=OperationAction.UPSERT_SEGMENT_OVERRIDE,
                        feature_name=feat.name,
                        segment_name=existing.segment_name,
                        enabled=existing.enabled,
                        value=existing.value,
                        priority=existing.priority,
                    )
                )

    return inverses


def is_noop_against_snapshot(
    operations: list[FlagOperation],
    snapshot: EnvironmentSnapshot,
) -> bool:
    """Return True if applying operations produces no semantic change vs snapshot."""
    feature_map = {f.name: f for f in snapshot.features}
    for op in operations:
        feat = feature_map.get(op.feature_name)
        if feat is None:
            return False
        if op.action == OperationAction.SET_DEFAULT:
            if feat.enabled != op.enabled:
                return False
            if op.value is not None and feat.value != op.value:
                return False
        elif op.action == OperationAction.UPSERT_SEGMENT_OVERRIDE:
            existing = next(
                (ov for ov in feat.segment_overrides if ov.segment_name == op.segment_name),
                None,
            )
            if existing is None or existing.enabled != op.enabled:
                return False
            if op.priority is not None and existing.priority != op.priority:
                return False
        elif op.action == OperationAction.DELETE_SEGMENT_OVERRIDE:
            existing = next(
                (ov for ov in feat.segment_overrides if ov.segment_name == op.segment_name),
                None,
            )
            if existing is not None:
                return False
    return True


@dataclass(frozen=True)
class EvaluationStatsInput:
    candidate_id: str
    proposal: ProposedCandidate
    inverse_operations: list[FlagOperation]
    resulting_digest: str | None
    identities: list[FixtureIdentitySpec]
    declared_checks: int
    checks: list[CheckResult]
    resolved_target_flags: dict[str, bool | None]  # identity_id -> primary feature state
    baseline_resolved_flags: dict[str, dict[str, bool]]  # identity_id -> flag_name -> enabled
    current_resolved_flags: dict[str, dict[str, bool]]  # identity_id -> flag_name -> enabled
    baseline_failed_keys: set[tuple[str, str]]  # (identity_id, invariant_id)
    baseline_exposed_count: int
    baseline_has_failures: bool
    intent_direction: str
    duration_ms: int


def build_candidate_evaluation(inp: EvaluationStatsInput) -> CandidateEvaluation:
    """Deterministically evaluate candidate evidence and strict MVP eligibility."""
    passed = sum(1 for c in inp.checks if c.status == CheckStatus.PASS)
    failed = sum(1 for c in inp.checks if c.status == CheckStatus.FAIL)
    unknown = sum(1 for c in inp.checks if c.status == CheckStatus.UNKNOWN)
    completed = passed + failed

    newly_failing = sum(
        1
        for c in inp.checks
        if c.status == CheckStatus.FAIL
        and (c.identity_id, c.invariant_id) not in inp.baseline_failed_keys
    )

    changed_identities = 0
    for ident in inp.identities:
        b_flags = inp.baseline_resolved_flags.get(ident.identity_id, {})
        c_flags = inp.current_resolved_flags.get(ident.identity_id, {})
        if b_flags != c_flags:
            changed_identities += 1

    eligible_ids = [i for i in inp.identities if i.eligible_for_feature]
    eligible_count = len(eligible_ids)

    if inp.intent_direction == "disable":
        intended_exposed = sum(
            1 for i in eligible_ids if inp.resolved_target_flags.get(i.identity_id) is False
        )
    else:
        intended_exposed = sum(
            1 for i in eligible_ids if inp.resolved_target_flags.get(i.identity_id) is True
        )

    # Build cohort breakdown
    cohort_map: dict[str, list[FixtureIdentitySpec]] = {}
    for ident in inp.identities:
        tags = ident.cohort_tags or ["all"]
        for tag in tags:
            cohort_map.setdefault(tag, []).append(ident)

    checks_by_identity: dict[str, list[CheckResult]] = {}
    for chk in inp.checks:
        checks_by_identity.setdefault(chk.identity_id, []).append(chk)

    breakdowns: list[CohortBreakdown] = []
    for cohort_name in sorted(cohort_map.keys()):
        members = cohort_map[cohort_name]
        exposed = sum(
            1
            for m in members
            if inp.resolved_target_flags.get(m.identity_id)
            is (False if inp.intent_direction == "disable" else True)
        )
        failing_ids = sum(
            1
            for m in members
            if any(c.status == CheckStatus.FAIL for c in checks_by_identity.get(m.identity_id, []))
        )
        unknown_ids = sum(
            1
            for m in members
            if any(
                c.status == CheckStatus.UNKNOWN for c in checks_by_identity.get(m.identity_id, [])
            )
            or not checks_by_identity.get(m.identity_id)
        )
        breakdowns.append(
            CohortBreakdown(
                cohort=cohort_name,
                total_identities=len(members),
                exposed_identities=exposed,
                failing_identities=failing_ids,
                unknown_identities=unknown_ids,
            )
        )

    # Strict MVP eligibility policy (docs/TESTING.md)
    ineligibility_reasons: list[str] = []
    if inp.proposal.source == "baseline":
        ineligibility_reasons.append("Baseline reference state (no change).")
    else:
        if inp.baseline_has_failures:
            ineligibility_reasons.append(
                "Baseline already contains invariant failures; strict MVP policy blocks rollout."
            )
        if unknown > 0 or completed < inp.declared_checks:
            ineligibility_reasons.append(
                f"Incomplete evidence: {completed}/{inp.declared_checks} completed, {unknown} unknown."
            )
        if failed > 0:
            ineligibility_reasons.append(
                f"Observed {failed} invariant failure(s) ({newly_failing} newly failing)."
            )
        if inp.intent_direction == "enable" and intended_exposed <= inp.baseline_exposed_count:
            ineligibility_reasons.append(
                f"No intended exposure gain ({intended_exposed}/{eligible_count} vs baseline {inp.baseline_exposed_count}/{eligible_count})."
            )
        if inp.intent_direction == "disable" and intended_exposed <= inp.baseline_exposed_count:
            ineligibility_reasons.append(
                "Candidate did not disable target feature for eligible identities."
            )

    eligible = len(ineligibility_reasons) == 0

    return CandidateEvaluation(
        candidate_id=inp.candidate_id,
        title=inp.proposal.title,
        source=inp.proposal.source,
        reason=inp.proposal.reason,
        operations=inp.proposal.operations,
        inverse_operations=inp.inverse_operations,
        operations_digest=compute_operations_digest(inp.proposal.operations),
        resulting_digest=inp.resulting_digest,
        total_identities=len(inp.identities),
        declared_checks=inp.declared_checks,
        completed_checks=completed,
        passed_checks=passed,
        failed_checks=failed,
        unknown_checks=unknown,
        newly_failing_checks=newly_failing,
        changed_identities=changed_identities,
        intended_exposed_count=intended_exposed,
        eligible_identities_count=eligible_count,
        operations_count=len(inp.proposal.operations),
        eligible=eligible,
        ineligibility_reasons=ineligibility_reasons,
        cohort_breakdown=breakdowns,
        witness_ids=[c.witness_id for c in inp.checks if c.status != CheckStatus.PASS],
        duration_ms=inp.duration_ms,
    )


def rank_candidates(candidates: list[CandidateEvaluation]) -> list[CandidateEvaluation]:
    """Sort eligible candidates first by highest exposure, fewest ops, deterministic ID."""
    eligible_sorted = sorted(
        [c for c in candidates if c.eligible],
        key=lambda c: (-c.intended_exposed_count, c.operations_count, c.operations_digest, c.candidate_id),
    )
    rank_map = {c.candidate_id: idx + 1 for idx, c in enumerate(eligible_sorted)}

    ranked: list[CandidateEvaluation] = []
    for c in candidates:
        ranked.append(c.model_copy(update={"rank": rank_map.get(c.candidate_id)}))

    def _display_key(c: CandidateEvaluation) -> tuple[int, int, int, int, str]:
        if c.source == "baseline":
            return (2, 999, 0, 0, c.candidate_id)
        if c.eligible and c.rank is not None:
            return (0, c.rank, -c.intended_exposed_count, c.operations_count, c.candidate_id)
        if c.source == "requested":
            return (1, 0, c.failed_checks, c.unknown_checks, c.candidate_id)
        return (1, 1, c.failed_checks, c.unknown_checks, c.candidate_id)

    return sorted(ranked, key=_display_key)
