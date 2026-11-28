"""Core typed domain models for FlagWitness."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


class EnvRole(StrEnum):
    TARGET = "target"
    SANDBOX = "sandbox"


class RunState(StrEnum):
    DRAFT = "DRAFT"
    BASELINING = "BASELINING"
    PROBING = "PROBING"
    COMPARING = "COMPARING"
    REVIEW_READY = "REVIEW_READY"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"
    APPROVED = "APPROVED"
    APPLYING = "APPLYING"
    VERIFYING = "VERIFYING"
    APPLIED = "APPLIED"
    WRITE_UNKNOWN = "WRITE_UNKNOWN"
    ROLLBACK_REVIEW = "ROLLBACK_REVIEW"
    ROLLING_BACK = "ROLLING_BACK"
    ROLLED_BACK = "ROLLED_BACK"
    ROLLBACK_FAILED = "ROLLBACK_FAILED"


class CheckStatus(StrEnum):
    PASS = "PASS"  # noqa: S105
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


class OperationAction(StrEnum):
    SET_DEFAULT = "set_default"
    UPSERT_SEGMENT_OVERRIDE = "upsert_segment_override"
    DELETE_SEGMENT_OVERRIDE = "delete_segment_override"


class StrategyKind(StrEnum):
    AI_GUIDED = "ai_guided"
    DETERMINISTIC_BASELINE = "deterministic_baseline"
    PROPOSED_ONLY = "proposed_only"


class SegmentCondition(BaseModel):
    model_config = ConfigDict(frozen=True)

    property: str
    operator: str
    value: str


class SegmentRule(BaseModel):
    model_config = ConfigDict(frozen=True)

    type: str
    conditions: list[SegmentCondition] = Field(default_factory=list)
    rules: list[SegmentRule] = Field(default_factory=list)


class SegmentDefinition(BaseModel):
    model_config = ConfigDict(frozen=True)

    segment_id: int
    name: str
    description: str = ""
    rules: list[SegmentRule] = Field(default_factory=list)


class SegmentOverrideState(BaseModel):
    model_config = ConfigDict(frozen=True)

    segment_id: int
    segment_name: str
    priority: int
    enabled: bool
    value: str | int | bool | None = None


class FeatureConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    feature_id: int
    name: str
    enabled: bool
    value: str | int | bool | None = None
    segment_overrides: list[SegmentOverrideState] = Field(default_factory=list)


class EnvironmentInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    role: EnvRole
    env_numeric_id: int
    name: str
    project_id: int
    project_name: str
    use_v2_feature_versioning: bool = True


class EnvironmentSnapshot(BaseModel):
    """Canonical sanitized Flagsmith environment snapshot (no secrets/volatile timestamps)."""

    model_config = ConfigDict(frozen=True)

    env_role: EnvRole
    env_numeric_id: int
    env_name: str
    project_id: int
    features: list[FeatureConfig]
    segments: list[SegmentDefinition]
    digest: str
    captured_at: str = Field(default_factory=utc_now_iso)


class FlagOperation(BaseModel):
    """A single bounded allowlisted Flagsmith mutation operation."""

    model_config = ConfigDict(frozen=True)

    action: OperationAction
    feature_name: str = Field(min_length=1, max_length=128)
    enabled: bool | None = None
    value: str | int | bool | None = None
    segment_name: str | None = Field(default=None, max_length=128)
    priority: int | None = Field(default=None, ge=0, le=100)


class Hypothesis(BaseModel):
    """Typed AI or deterministic hypothesis about interacting flags and cohorts."""

    model_config = ConfigDict(frozen=True)

    hypothesis_id: str
    flag_names: list[str]
    cohort_predicate: str
    invariant_ids: list[str]
    reason: str
    source: Literal["llm", "deterministic"] = "llm"


class ProposedCandidate(BaseModel):
    """Typed candidate configuration proposal before backend verification."""

    model_config = ConfigDict(frozen=True)

    title: str = Field(min_length=3, max_length=120)
    operations: list[FlagOperation] = Field(min_length=1, max_length=4)
    reason: str = Field(min_length=5, max_length=500)
    source: Literal["baseline", "requested", "llm", "deterministic"] = "llm"


class ResolvedFlag(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    enabled: bool
    value: str | int | bool | None = None


class IdentityResolution(BaseModel):
    model_config = ConfigDict(frozen=True)

    identity_id: str
    traits: dict[str, str | int | bool]
    flags: dict[str, ResolvedFlag]
    ok: bool = True
    error: str | None = None
    latency_ms: int = 0


class CheckResult(BaseModel):
    """Deterministic assertion result for one identity × one invariant."""

    model_config = ConfigDict(frozen=True)

    witness_id: str
    scenario_id: str
    candidate_id: str
    identity_id: str
    identity_label: str
    cohort_tags: list[str] = Field(default_factory=list)
    traits: dict[str, str | int | bool]
    resolved_flags: dict[str, bool]
    invariant_id: str
    invariant_title: str
    status: CheckStatus
    expected: str
    actual: str
    code_ref: str
    code_excerpt: str = ""
    replay_command: str
    runtime_ms: int = 0
    error_detail: str | None = None


class CohortBreakdown(BaseModel):
    model_config = ConfigDict(frozen=True)

    cohort: str
    total_identities: int
    exposed_identities: int
    failing_identities: int
    unknown_identities: int


class CandidateEvaluation(BaseModel):
    """Verified evidence record for baseline, requested change, or an alternative candidate."""

    model_config = ConfigDict(frozen=True)

    candidate_id: str
    title: str
    source: Literal["baseline", "requested", "llm", "deterministic"]
    reason: str
    operations: list[FlagOperation]
    inverse_operations: list[FlagOperation]
    operations_digest: str
    resulting_digest: str | None = None

    total_identities: int
    declared_checks: int
    completed_checks: int
    passed_checks: int
    failed_checks: int
    unknown_checks: int
    newly_failing_checks: int
    changed_identities: int
    intended_exposed_count: int
    eligible_identities_count: int
    operations_count: int

    eligible: bool
    ineligibility_reasons: list[str] = Field(default_factory=list)
    rank: int | None = None
    cohort_breakdown: list[CohortBreakdown] = Field(default_factory=list)
    witness_ids: list[str] = Field(default_factory=list)
    duration_ms: int = 0


class PlannerTraceEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    step: str
    provider: str
    model: str
    prompt_summary: str
    status: Literal["ok", "rejected", "fallback", "error"]
    accepted_count: int = 0
    rejected_reasons: list[str] = Field(default_factory=list)
    prompt_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    latency_ms: int = 0
    timestamp: str = Field(default_factory=utc_now_iso)


class ApprovalRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    approval_id: str
    run_id: str
    kind: Literal["apply", "rollback"]
    candidate_id: str
    target_env_numeric_id: int
    target_env_name: str
    evidence_digest: str
    expected_target_digest: str
    operations_digest: str
    operations: list[FlagOperation]
    inverse_operations: list[FlagOperation]
    approved_by: str = "local-reviewer"
    created_at: str
    expires_at: str
    used_at: str | None = None


class OperationExecutionRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    idempotency_key: str
    run_id: str
    approval_id: str
    kind: Literal["apply", "rollback"]
    state: Literal["STARTED", "SUCCEEDED", "FAILED", "WRITE_UNKNOWN"]
    before_digest: str
    after_digest: str | None = None
    verification_passed: bool | None = None
    error_message: str | None = None
    started_at: str
    completed_at: str | None = None


class RunEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    seq: int
    run_id: str
    event_type: str
    stage: str
    message: str
    payload: dict[str, Any] = Field(default_factory=dict)
    timestamp: str = Field(default_factory=utc_now_iso)


class FixtureInvariantSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    invariant_id: str
    title: str
    description: str
    code_ref: str


class FixtureIdentitySpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    identity_id: str
    label: str
    eligible_for_feature: bool = True
    cohort_tags: list[str] = Field(default_factory=list)
    traits: dict[str, str | int | bool]
    input_data: dict[str, Any]


class ScenarioManifest(BaseModel):
    model_config = ConfigDict(frozen=True)

    scenario_id: str
    title: str
    domain: str
    held_out: bool = False
    synthetic: bool = True
    summary: str
    target_feature: str
    default_intent: str
    allowed_features: list[str]
    allowed_segments: list[str]
    app_module: str
    source_excerpt_files: list[str]
    invariants: list[FixtureInvariantSpec]
    identities: list[FixtureIdentitySpec]
    manifest_hash: str = ""


class ParsedIntent(BaseModel):
    model_config = ConfigDict(frozen=True)

    raw_intent: str
    goal_summary: str
    primary_feature: str
    intent_direction: Literal["enable", "disable", "modify"] = "enable"
    requested_operations: list[FlagOperation]
    source: Literal["llm", "deterministic", "explicit"] = "llm"


class RunMetrics(BaseModel):
    model_config = ConfigDict(frozen=True)

    provider_evaluations: int = 0
    management_reads: int = 0
    management_writes: int = 0
    llm_calls: int = 0
    prompt_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    duration_ms: int = 0


class RunSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    run_id: str
    state: RunState
    scenario_id: str
    scenario_title: str
    held_out: bool
    strategy: StrategyKind
    raw_intent: str
    target_env_name: str
    sandbox_env_name: str
    runtime_model: str
    recommended_candidate_id: str | None = None
    created_at: str
    updated_at: str


class RunDetail(BaseModel):
    model_config = ConfigDict(frozen=True)

    run_id: str
    state: RunState
    scenario_id: str
    scenario_title: str
    held_out: bool
    synthetic: bool = True
    fixture_manifest_hash: str
    strategy: StrategyKind
    raw_intent: str
    parsed_intent: ParsedIntent | None = None
    repo_revision: str
    target_env_numeric_id: int
    target_env_name: str
    sandbox_env_numeric_id: int
    sandbox_env_name: str
    runtime_model: str
    used_fallback: bool = False
    baseline_digest: str | None = None
    post_apply_digest: str | None = None
    evidence_digest: str | None = None
    recommended_candidate_id: str | None = None
    blocking_reason: str | None = None
    hypotheses: list[Hypothesis] = Field(default_factory=list)
    candidates: list[CandidateEvaluation] = Field(default_factory=list)
    checks: list[CheckResult] = Field(default_factory=list)
    planner_trace: list[PlannerTraceEntry] = Field(default_factory=list)
    approvals: list[ApprovalRecord] = Field(default_factory=list)
    operation_executions: list[OperationExecutionRecord] = Field(default_factory=list)
    post_apply_checks: list[CheckResult] = Field(default_factory=list)
    post_rollback_checks: list[CheckResult] = Field(default_factory=list)
    metrics: RunMetrics = Field(default_factory=RunMetrics)
    limitations: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str
