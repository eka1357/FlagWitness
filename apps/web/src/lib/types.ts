export type EnvRole = "target" | "sandbox";

export type RunState =
  | "DRAFT"
  | "BASELINING"
  | "PROBING"
  | "COMPARING"
  | "REVIEW_READY"
  | "BLOCKED"
  | "FAILED"
  | "APPROVED"
  | "APPLYING"
  | "VERIFYING"
  | "APPLIED"
  | "WRITE_UNKNOWN"
  | "ROLLBACK_REVIEW"
  | "ROLLING_BACK"
  | "ROLLED_BACK"
  | "ROLLBACK_FAILED";

export type CheckStatus = "PASS" | "FAIL" | "UNKNOWN";

export type OperationAction =
  | "set_default"
  | "upsert_segment_override"
  | "delete_segment_override";

export type StrategyKind = "ai_guided" | "deterministic_baseline" | "proposed_only";

export interface EnvironmentInfo {
  role: EnvRole;
  env_numeric_id: number;
  name: string;
  project_id: number;
  project_name: string;
  use_v2_feature_versioning: boolean;
}

export interface SegmentOverrideState {
  segment_id: number;
  segment_name: string;
  priority: number;
  enabled: boolean;
  value: string | number | boolean | null;
}

export interface FeatureConfig {
  feature_id: number;
  name: string;
  enabled: boolean;
  value: string | number | boolean | null;
  segment_overrides: SegmentOverrideState[];
}

export interface SegmentCondition {
  property: string;
  operator: string;
  value: string;
}

export interface SegmentRule {
  type: string;
  conditions: SegmentCondition[];
  rules: SegmentRule[];
}

export interface SegmentDefinition {
  segment_id: number;
  name: string;
  description: string;
  rules: SegmentRule[];
}

export interface EnvironmentSnapshot {
  env_role: EnvRole;
  env_numeric_id: number;
  env_name: string;
  project_id: number;
  features: FeatureConfig[];
  segments: SegmentDefinition[];
  digest: string;
  captured_at: string;
}

export interface FlagOperation {
  action: OperationAction;
  feature_name: string;
  enabled?: boolean | null;
  value?: string | number | boolean | null;
  segment_name?: string | null;
  priority?: number | null;
}

export interface FixtureInvariantSpec {
  invariant_id: string;
  title: string;
  description: string;
  code_ref: string;
}

export interface ScenarioCatalogItem {
  scenario_id: string;
  title: string;
  domain: string;
  held_out: boolean;
  synthetic: boolean;
  summary: string;
  target_feature: string;
  default_intent: string;
  allowed_features: string[];
  allowed_segments: string[];
  identity_count: number;
  eligible_identity_count: number;
  invariants: FixtureInvariantSpec[];
  manifest_hash: string;
}

export interface FlagsmithHealthInfo {
  connected: boolean;
  management_host: string;
  sdk_host: string;
  project_id: number;
  project_name: string;
  sandbox: EnvironmentInfo | null;
  target: EnvironmentInfo | null;
  error: string | null;
}

export interface HealthResponse {
  status: string;
  version: string;
  repo_revision: string;
  flagsmith: FlagsmithHealthInfo;
  llm: {
    configured: boolean;
    provider: string;
    model: string;
  };
  policy: {
    demo_writes_enabled: boolean;
    approval_ttl_seconds: number;
    max_identities: number;
    max_candidates: number;
    max_llm_calls: number;
    sandbox_differs_from_target: boolean;
  };
}

export interface DemoCatalogResponse {
  synthetic: boolean;
  repo_revision: string;
  runtime_model: string;
  demo_writes_enabled: boolean;
  flagsmith: FlagsmithHealthInfo;
  baseline_parity: boolean | null;
  live_snapshots: {
    target?: EnvironmentSnapshot;
    sandbox?: EnvironmentSnapshot;
    error?: string;
  };
  scenarios: ScenarioCatalogItem[];
}

export interface Hypothesis {
  hypothesis_id: string;
  flag_names: string[];
  cohort_predicate: string;
  invariant_ids: string[];
  reason: string;
  source: "llm" | "deterministic";
}

export interface CheckResult {
  witness_id: string;
  scenario_id: string;
  candidate_id: string;
  identity_id: string;
  identity_label: string;
  cohort_tags: string[];
  traits: Record<string, string | number | boolean>;
  resolved_flags: Record<string, boolean>;
  invariant_id: string;
  invariant_title: string;
  status: CheckStatus;
  expected: string;
  actual: string;
  code_ref: string;
  code_excerpt: string;
  replay_command: string;
  runtime_ms: number;
  error_detail: string | null;
}

export interface CohortBreakdown {
  cohort: string;
  total_identities: number;
  exposed_identities: number;
  failing_identities: number;
  unknown_identities: number;
}

export interface CandidateEvaluation {
  candidate_id: string;
  title: string;
  source: "baseline" | "requested" | "llm" | "deterministic";
  reason: string;
  operations: FlagOperation[];
  inverse_operations: FlagOperation[];
  operations_digest: string;
  resulting_digest: string | null;
  total_identities: number;
  declared_checks: number;
  completed_checks: number;
  passed_checks: number;
  failed_checks: number;
  unknown_checks: number;
  newly_failing_checks: number;
  changed_identities: number;
  intended_exposed_count: number;
  eligible_identities_count: number;
  operations_count: number;
  eligible: boolean;
  ineligibility_reasons: string[];
  rank: number | null;
  cohort_breakdown: CohortBreakdown[];
  witness_ids: string[];
  duration_ms: number;
}

export interface PlannerTraceEntry {
  step: string;
  provider: string;
  model: string;
  prompt_summary: string;
  status: "ok" | "rejected" | "fallback" | "error";
  accepted_count: number;
  rejected_reasons: string[];
  prompt_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  latency_ms: number;
  timestamp: string;
}

export interface ApprovalRecord {
  approval_id: string;
  run_id: string;
  kind: "apply" | "rollback";
  candidate_id: string;
  target_env_numeric_id: number;
  target_env_name: string;
  evidence_digest: string;
  expected_target_digest: string;
  operations_digest: string;
  operations: FlagOperation[];
  inverse_operations: FlagOperation[];
  approved_by: string;
  created_at: string;
  expires_at: string;
  used_at: string | null;
}

export interface OperationExecutionRecord {
  idempotency_key: string;
  run_id: string;
  approval_id: string;
  kind: "apply" | "rollback";
  state: "STARTED" | "SUCCEEDED" | "FAILED" | "WRITE_UNKNOWN";
  before_digest: string;
  after_digest: string | null;
  verification_passed: boolean | null;
  error_message: string | null;
  started_at: string;
  completed_at: string | null;
}

export interface ParsedIntent {
  raw_intent: string;
  goal_summary: string;
  primary_feature: string;
  intent_direction: "enable" | "disable" | "modify";
  requested_operations: FlagOperation[];
  source: "llm" | "deterministic" | "explicit";
}

export interface RunMetrics {
  provider_evaluations: number;
  management_reads: number;
  management_writes: number;
  llm_calls: number;
  prompt_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  duration_ms: number;
}

export interface RunSummary {
  run_id: string;
  state: RunState;
  scenario_id: string;
  scenario_title: string;
  held_out: boolean;
  strategy: StrategyKind;
  raw_intent: string;
  target_env_name: string;
  sandbox_env_name: string;
  runtime_model: string;
  recommended_candidate_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface RunDetail {
  run_id: string;
  state: RunState;
  scenario_id: string;
  scenario_title: string;
  held_out: boolean;
  synthetic: boolean;
  fixture_manifest_hash: string;
  strategy: StrategyKind;
  raw_intent: string;
  parsed_intent: ParsedIntent | null;
  repo_revision: string;
  target_env_numeric_id: number;
  target_env_name: string;
  sandbox_env_numeric_id: number;
  sandbox_env_name: string;
  runtime_model: string;
  used_fallback: boolean;
  baseline_digest: string | null;
  post_apply_digest: string | null;
  evidence_digest: string | null;
  recommended_candidate_id: string | null;
  blocking_reason: string | null;
  hypotheses: Hypothesis[];
  candidates: CandidateEvaluation[];
  checks: CheckResult[];
  planner_trace: PlannerTraceEntry[];
  approvals: ApprovalRecord[];
  operation_executions: OperationExecutionRecord[];
  post_apply_checks: CheckResult[];
  post_rollback_checks: CheckResult[];
  metrics: RunMetrics;
  limitations: string[];
  created_at: string;
  updated_at: string;
}

export interface RunEvent {
  seq: number;
  run_id: string;
  event_type: string;
  stage: string;
  message: string;
  payload: Record<string, unknown>;
  timestamp: string;
}

export interface RunEventsResponse {
  run_id: string;
  state: RunState;
  events: RunEvent[];
  last_seq: number;
}
