"""End-to-end investigation orchestrator executing real Flagsmith sandbox probes."""

from __future__ import annotations

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from flagwitness.config import Settings
from flagwitness.domain.digest import compute_evidence_digest
from flagwitness.domain.models import (
    CandidateEvaluation,
    CheckResult,
    CheckStatus,
    EnvironmentSnapshot,
    EnvRole,
    FlagOperation,
    Hypothesis,
    IdentityResolution,
    ParsedIntent,
    PlannerTraceEntry,
    ProposedCandidate,
    RunDetail,
    RunMetrics,
    RunState,
    ScenarioManifest,
    StrategyKind,
    utc_now_iso,
)
from flagwitness.domain.policy import (
    EvaluationStatsInput,
    PolicyValidationError,
    build_candidate_evaluation,
    compute_inverse_operations,
    rank_candidates,
    validate_operations,
)
from flagwitness.fixtures_loader import (
    get_repo_revision,
    load_scenarios,
    read_source_excerpts,
)
from flagwitness.integrations.flagsmith import (
    FlagProvider,
    ProviderStats,
)
from flagwitness.integrations.llm import (
    GeminiPlanner,
    deterministic_parse_intent,
    generate_deterministic_candidates,
)
from flagwitness.persistence.database import RunRepository
from flagwitness.runner.executor import RestrictedFixtureRunner

STANDARD_LIMITATIONS = [
    "All test identities, traits, and transaction inputs are synthetic fixture data, not production traffic.",
    "Zero observed failures proves only that declared invariants passed for the tested synthetic identities; it does not establish application-wide production safety.",
    "Flagsmith Cloud Management API lacks atomic multi-feature compare-and-swap; single-writer exclusive demo environment and pre/post digest verification are enforced instead.",
    "Percentage rollouts and project-wide segment rule mutations are disabled in MVP to keep sandbox and demo target evaluations comparable.",
]


class RunOrchestrator:
    """Manages analysis runs strictly isolated to the Flagsmith sandbox environment."""

    def __init__(
        self,
        settings: Settings,
        repo: RunRepository,
        provider: FlagProvider,
        planner: GeminiPlanner | None = None,
        runner: RestrictedFixtureRunner | None = None,
        scenarios: dict[str, ScenarioManifest] | None = None,
    ) -> None:
        self.settings = settings
        self.repo = repo
        self.provider = provider
        self.planner = planner or GeminiPlanner(settings)
        self.runner = runner or RestrictedFixtureRunner(settings.repo_root)
        self.scenarios = scenarios or load_scenarios(settings.repo_root)
        self._sandbox_lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="fw-run")

    def create_and_start_run(
        self,
        scenario_id: str,
        raw_intent: str,
        strategy: StrategyKind = StrategyKind.AI_GUIDED,
        explicit_operations: list[FlagOperation] | None = None,
        sync: bool = False,
    ) -> RunDetail:
        if scenario_id not in self.scenarios:
            raise ValueError(f"Unknown scenario '{scenario_id}'.")
        scenario = self.scenarios[scenario_id]
        cleaned_intent = raw_intent.strip() or scenario.default_intent
        if len(cleaned_intent) > 500:
            raise ValueError("Intent must be 500 characters or fewer.")

        target_info = self.provider.get_environment_info(EnvRole.TARGET)
        sandbox_info = self.provider.get_environment_info(EnvRole.SANDBOX)

        now = utc_now_iso()
        run_id = f"run-{uuid.uuid4().hex[:10]}"
        run = RunDetail(
            run_id=run_id,
            state=RunState.DRAFT,
            scenario_id=scenario.scenario_id,
            scenario_title=scenario.title,
            held_out=scenario.held_out,
            synthetic=scenario.synthetic,
            fixture_manifest_hash=scenario.manifest_hash,
            strategy=strategy,
            raw_intent=cleaned_intent,
            repo_revision=get_repo_revision(self.settings.repo_root),
            target_env_numeric_id=target_info.env_numeric_id,
            target_env_name=target_info.name,
            sandbox_env_numeric_id=sandbox_info.env_numeric_id,
            sandbox_env_name=sandbox_info.name,
            runtime_model=(
                self.settings.gemini_model if strategy == StrategyKind.AI_GUIDED else "none (deterministic)"
            ),
            limitations=list(STANDARD_LIMITATIONS),
            created_at=now,
            updated_at=now,
        )
        self.repo.create_run(run)
        self.repo.append_event(
            run_id,
            "run_created",
            RunState.DRAFT.value,
            f"Queued review for '{scenario.title}' ({len(scenario.identities)} synthetic identities).",
            {"scenario_id": scenario.scenario_id, "strategy": strategy.value, "held_out": scenario.held_out},
        )

        if sync:
            self._execute_run(run_id, scenario, cleaned_intent, strategy, explicit_operations)
            updated = self.repo.get_run(run_id)
            assert updated is not None
            return updated

        self._executor.submit(
            self._execute_run, run_id, scenario, cleaned_intent, strategy, explicit_operations
        )
        return run

    def _snapshot_metrics(
        self,
        start_stats: ProviderStats,
        traces: list[PlannerTraceEntry],
        started_monotonic: float,
    ) -> RunMetrics:
        llm_traces = [t for t in traces if t.provider == "google-genai"]
        prompt_toks = [t.prompt_tokens for t in llm_traces if t.prompt_tokens is not None]
        output_toks = [t.output_tokens for t in llm_traces if t.output_tokens is not None]
        total_toks = [t.total_tokens for t in llm_traces if t.total_tokens is not None]
        return RunMetrics(
            provider_evaluations=max(
                0, self.provider.stats.provider_evaluations - start_stats.provider_evaluations
            ),
            management_reads=max(
                0, self.provider.stats.management_reads - start_stats.management_reads
            ),
            management_writes=max(
                0, self.provider.stats.management_writes - start_stats.management_writes
            ),
            llm_calls=len(llm_traces),
            prompt_tokens=sum(prompt_toks) if prompt_toks else None,
            output_tokens=sum(output_toks) if output_toks else None,
            total_tokens=sum(total_toks) if total_toks else None,
            duration_ms=max(1, int((time.monotonic() - started_monotonic) * 1000)),
        )

    def _evaluate_resolutions(
        self,
        scenario: ScenarioManifest,
        candidate_id: str,
        resolutions: list[IdentityResolution],
    ) -> tuple[list[CheckResult], dict[str, dict[str, bool]]]:
        checks = self.runner.execute_batch(scenario, candidate_id, resolutions)
        resolved_map: dict[str, dict[str, bool]] = {}
        for r in resolutions:
            if r.ok:
                resolved_map[r.identity_id] = {k: v.enabled for k, v in r.flags.items()}
            else:
                resolved_map[r.identity_id] = {}
        return checks, resolved_map

    def _execute_run(
        self,
        run_id: str,
        scenario: ScenarioManifest,
        raw_intent: str,
        strategy: StrategyKind,
        explicit_operations: list[FlagOperation] | None,
    ) -> None:
        started = time.monotonic()
        start_stats = ProviderStats(
            management_reads=self.provider.stats.management_reads,
            management_writes=self.provider.stats.management_writes,
            provider_evaluations=self.provider.stats.provider_evaluations,
        )
        traces: list[PlannerTraceEntry] = []
        all_candidates: list[CandidateEvaluation] = []
        used_fallback = False

        with self._sandbox_lock:
            try:
                # 1. BASELINING: read target & sandbox snapshots, verify strict parity
                self.repo.update_run_fields(run_id, state=RunState.BASELINING)
                self.repo.append_event(
                    run_id,
                    "stage_entered",
                    RunState.BASELINING.value,
                    "Reading live Flagsmith snapshots for target and sandbox environments.",
                )

                target_snap = self.provider.read_snapshot(
                    EnvRole.TARGET, feature_names=scenario.allowed_features
                )
                sandbox_snap = self.provider.read_snapshot(
                    EnvRole.SANDBOX, feature_names=scenario.allowed_features
                )
                self.repo.save_snapshot(run_id, "baseline_target", target_snap)
                self.repo.save_snapshot(run_id, "baseline_sandbox", sandbox_snap)

                if target_snap.digest != sandbox_snap.digest:
                    reason = (
                        f"Baseline parity mismatch between {target_snap.env_name} "
                        f"({target_snap.digest[:12]}) and {sandbox_snap.env_name} "
                        f"({sandbox_snap.digest[:12]}). Reset sandbox/demo environments to restore parity."
                    )
                    self.repo.update_run_fields(
                        run_id,
                        state=RunState.BLOCKED,
                        baseline_digest=target_snap.digest,
                        blocking_reason=reason,
                        metrics=self._snapshot_metrics(start_stats, traces, started),
                    )
                    self.repo.append_event(
                        run_id,
                        "run_blocked",
                        RunState.BLOCKED.value,
                        reason,
                    )
                    return

                baseline_digest = target_snap.digest
                self.repo.update_run_fields(run_id, baseline_digest=baseline_digest)
                self.repo.append_event(
                    run_id,
                    "baseline_parity_verified",
                    RunState.BASELINING.value,
                    f"Verified baseline config parity across {target_snap.env_name} and {sandbox_snap.env_name} (digest {baseline_digest[:12]}).",
                    {"baseline_digest": baseline_digest},
                )

                # Parse intent into validated requested operations
                if explicit_operations:
                    valid_req = validate_operations(
                        explicit_operations,
                        sandbox_snap,
                        set(scenario.allowed_features),
                        set(scenario.allowed_segments),
                    )
                    parsed_intent = ParsedIntent(
                        raw_intent=raw_intent,
                        goal_summary=raw_intent[:200],
                        primary_feature=valid_req[0].feature_name,
                        intent_direction=(
                            "disable"
                            if valid_req[0].enabled is False
                            else "enable"
                        ),
                        requested_operations=valid_req,
                        source="explicit",
                    )
                elif strategy == StrategyKind.AI_GUIDED:
                    parsed_intent, parse_trace = self.planner.parse_intent(
                        raw_intent, scenario, sandbox_snap
                    )
                    traces.append(parse_trace)
                    if parse_trace.status == "fallback":
                        used_fallback = True
                else:
                    parsed_intent = deterministic_parse_intent(raw_intent, scenario, sandbox_snap)

                self.repo.update_run_fields(
                    run_id,
                    parsed_intent=parsed_intent,
                    planner_trace=traces,
                    used_fallback=used_fallback,
                )
                self.repo.append_event(
                    run_id,
                    "intent_parsed",
                    RunState.BASELINING.value,
                    f"Parsed intent: {parsed_intent.goal_summary} ({len(parsed_intent.requested_operations)} operation(s)).",
                    {"primary_feature": parsed_intent.primary_feature, "source": parsed_intent.source},
                )

                # Evaluate baseline identities on sandbox via real Flagsmith SDK
                identities = scenario.identities[: self.settings.max_identities]
                declared_checks = len(identities) * len(scenario.invariants)
                t_base = time.perf_counter()
                baseline_res = self.provider.resolve_identities(
                    EnvRole.SANDBOX, identities, scenario.allowed_features
                )
                baseline_checks, baseline_flags_map = self._evaluate_resolutions(
                    scenario, "baseline", baseline_res
                )
                base_dur_ms = max(1, int((time.perf_counter() - t_base) * 1000))

                baseline_failed_keys = {
                    (c.identity_id, c.invariant_id)
                    for c in baseline_checks
                    if c.status == CheckStatus.FAIL
                }
                baseline_unknowns = sum(1 for c in baseline_checks if c.status == CheckStatus.UNKNOWN)
                baseline_has_failures = len(baseline_failed_keys) > 0

                primary_feat = parsed_intent.primary_feature
                baseline_target_flags = {
                    ident.identity_id: baseline_flags_map.get(ident.identity_id, {}).get(primary_feat)
                    for ident in identities
                }
                eligible_ids = [i for i in identities if i.eligible_for_feature]
                baseline_exposed_count = sum(
                    1
                    for i in eligible_ids
                    if baseline_target_flags.get(i.identity_id)
                    is (False if parsed_intent.intent_direction == "disable" else True)
                )

                baseline_eval = build_candidate_evaluation(
                    EvaluationStatsInput(
                        candidate_id="baseline",
                        proposal=ProposedCandidate(
                            title="Current Baseline",
                            operations=[
                                FlagOperation(
                                    action="set_default",
                                    feature_name=primary_feat,
                                    enabled=next(
                                        f.enabled
                                        for f in sandbox_snap.features
                                        if f.name == primary_feat
                                    ),
                                )
                            ],
                            reason="Current live Flagsmith configuration before any change.",
                            source="baseline",
                        ),
                        inverse_operations=[],
                        resulting_digest=baseline_digest,
                        identities=identities,
                        declared_checks=declared_checks,
                        checks=baseline_checks,
                        resolved_target_flags=baseline_target_flags,
                        baseline_resolved_flags=baseline_flags_map,
                        current_resolved_flags=baseline_flags_map,
                        baseline_failed_keys=baseline_failed_keys,
                        baseline_exposed_count=baseline_exposed_count,
                        baseline_has_failures=baseline_has_failures,
                        intent_direction=parsed_intent.intent_direction,
                        duration_ms=base_dur_ms,
                    )
                )
                # Baseline has 0 operations
                baseline_eval = baseline_eval.model_copy(
                    update={"operations": [], "operations_count": 0}
                )
                all_candidates.append(baseline_eval)
                self.repo.upsert_candidate(run_id, baseline_eval)
                self.repo.save_checks(run_id, baseline_checks)
                self.repo.append_event(
                    run_id,
                    "baseline_evaluated",
                    RunState.BASELINING.value,
                    f"Baseline evaluated: {baseline_eval.passed_checks}/{declared_checks} passed, {baseline_eval.failed_checks} failed, {baseline_eval.unknown_checks} unknown.",
                    {
                        "pass": baseline_eval.passed_checks,
                        "fail": baseline_eval.failed_checks,
                        "unknown": baseline_eval.unknown_checks,
                    },
                )

                if baseline_unknowns > 0:
                    reason = (
                        f"Baseline evaluation had {baseline_unknowns} unknown check(s); "
                        "cannot proceed with incomplete Flagsmith SDK evidence."
                    )
                    self.repo.update_run_fields(
                        run_id,
                        state=RunState.BLOCKED,
                        blocking_reason=reason,
                        metrics=self._snapshot_metrics(start_stats, traces, started),
                    )
                    self.repo.append_event(run_id, "run_blocked", RunState.BLOCKED.value, reason)
                    return

                # 2. PROBING: test requested configuration in sandbox ONLY, then restore sandbox
                self.repo.update_run_fields(run_id, state=RunState.PROBING)
                self.repo.append_event(
                    run_id,
                    "stage_entered",
                    RunState.PROBING.value,
                    f"Applying requested change to {sandbox_snap.env_name} and evaluating {len(identities)} synthetic identities.",
                )

                requested_proposal = ProposedCandidate(
                    title="Requested Change",
                    operations=parsed_intent.requested_operations,
                    reason=f"Requested change from intent: {parsed_intent.goal_summary}",
                    source="requested",
                )
                requested_eval, requested_checks = self._test_candidate_in_sandbox(
                    run_id=run_id,
                    scenario=scenario,
                    sandbox_baseline=sandbox_snap,
                    candidate_id="requested",
                    proposal=requested_proposal,
                    identities=identities,
                    declared_checks=declared_checks,
                    primary_feat=primary_feat,
                    baseline_flags_map=baseline_flags_map,
                    baseline_failed_keys=baseline_failed_keys,
                    baseline_exposed_count=baseline_exposed_count,
                    baseline_has_failures=baseline_has_failures,
                    intent_direction=parsed_intent.intent_direction,
                )
                all_candidates.append(requested_eval)
                self.repo.upsert_candidate(run_id, requested_eval)
                self.repo.save_checks(run_id, requested_checks)
                self.repo.append_event(
                    run_id,
                    "candidate_evaluated",
                    RunState.PROBING.value,
                    f"Requested change evaluated: {requested_eval.passed_checks}/{declared_checks} passed, {requested_eval.failed_checks} failed ({requested_eval.newly_failing_checks} newly failing), exposure {requested_eval.intended_exposed_count}/{requested_eval.eligible_identities_count}.",
                    {
                        "candidate_id": "requested",
                        "pass": requested_eval.passed_checks,
                        "fail": requested_eval.failed_checks,
                        "unknown": requested_eval.unknown_checks,
                        "exposed": requested_eval.intended_exposed_count,
                    },
                )

                # If baseline itself already had failures, strictly block per MVP safety policy
                if baseline_has_failures:
                    ranked = rank_candidates(all_candidates)
                    self.repo.replace_candidates(run_id, ranked)
                    reason = (
                        f"Baseline already contains {len(baseline_failed_keys)} failing invariant check(s). "
                        "Strict MVP safety policy blocks rollout recommendations until baseline is healthy."
                    )
                    self.repo.update_run_fields(
                        run_id,
                        state=RunState.BLOCKED,
                        blocking_reason=reason,
                        evidence_digest=compute_evidence_digest(
                            scenario.scenario_id, scenario.manifest_hash, baseline_digest, ranked
                        ),
                        metrics=self._snapshot_metrics(start_stats, traces, started),
                    )
                    self.repo.append_event(run_id, "run_blocked", RunState.BLOCKED.value, reason)
                    return

                # 3. COMPARING: generate hypotheses & alternative candidates (unless proposed_only or requested already passed cleanly)
                self.repo.update_run_fields(run_id, state=RunState.COMPARING)
                hypotheses: list[Hypothesis] = []
                proposed_alternatives: list[ProposedCandidate] = []

                if strategy == StrategyKind.PROPOSED_ONLY:
                    self.repo.append_event(
                        run_id,
                        "stage_entered",
                        RunState.COMPARING.value,
                        "Strategy 'proposed_only' skips alternative candidate search.",
                    )
                elif requested_eval.eligible:
                    self.repo.append_event(
                        run_id,
                        "stage_entered",
                        RunState.COMPARING.value,
                        "Requested change passed all invariants with zero failures; no mitigation alternatives required.",
                    )
                else:
                    if strategy == StrategyKind.AI_GUIDED:
                        self.repo.append_event(
                            run_id,
                            "planner_invoked",
                            RunState.COMPARING.value,
                            f"Invoking {self.settings.gemini_model} with sanitized source excerpts, Flagsmith inventory, and {requested_eval.failed_checks} failing witness(es).",
                        )
                        excerpts = read_source_excerpts(
                            self.settings.repo_root, scenario.source_excerpt_files
                        )
                        plan_res = self.planner.propose_alternatives(
                            scenario=scenario,
                            snapshot=sandbox_snap,
                            parsed_intent=parsed_intent,
                            source_excerpts=excerpts,
                            proposed_checks=requested_checks,
                            max_candidates=self.settings.max_candidates,
                        )
                        hypotheses = plan_res.hypotheses
                        proposed_alternatives = plan_res.candidates
                        traces.extend(plan_res.traces)
                        if plan_res.used_fallback:
                            used_fallback = True
                    else:
                        self.repo.append_event(
                            run_id,
                            "deterministic_enumerator_invoked",
                            RunState.COMPARING.value,
                            f"Running deterministic baseline enumerator (budget: max {self.settings.max_candidates} candidates).",
                        )
                        hypotheses, proposed_alternatives = generate_deterministic_candidates(
                            scenario, sandbox_snap, parsed_intent, self.settings.max_candidates
                        )

                    self.repo.update_run_fields(
                        run_id,
                        hypotheses=hypotheses,
                        planner_trace=traces,
                        used_fallback=used_fallback,
                    )
                    self.repo.append_event(
                        run_id,
                        "alternatives_proposed",
                        RunState.COMPARING.value,
                        f"Validated {len(proposed_alternatives)} alternative candidate(s) and {len(hypotheses)} hypothesis(es) for sandbox verification.",
                        {
                            "candidate_titles": [c.title for c in proposed_alternatives],
                            "used_fallback": used_fallback,
                        },
                    )

                    for idx, alt_prop in enumerate(proposed_alternatives, start=1):
                        if time.monotonic() - started > self.settings.run_timeout_seconds:
                            self.repo.append_event(
                                run_id,
                                "budget_exceeded",
                                RunState.COMPARING.value,
                                "Run time budget reached; stopping remaining candidate probes.",
                            )
                            break
                        cand_id = f"cand-{idx}"
                        self.repo.append_event(
                            run_id,
                            "candidate_probing",
                            RunState.COMPARING.value,
                            f"Testing {cand_id}: '{alt_prop.title}' in {sandbox_snap.env_name}.",
                        )
                        cand_eval, cand_checks = self._test_candidate_in_sandbox(
                            run_id=run_id,
                            scenario=scenario,
                            sandbox_baseline=sandbox_snap,
                            candidate_id=cand_id,
                            proposal=alt_prop,
                            identities=identities,
                            declared_checks=declared_checks,
                            primary_feat=primary_feat,
                            baseline_flags_map=baseline_flags_map,
                            baseline_failed_keys=baseline_failed_keys,
                            baseline_exposed_count=baseline_exposed_count,
                            baseline_has_failures=baseline_has_failures,
                            intent_direction=parsed_intent.intent_direction,
                        )
                        all_candidates.append(cand_eval)
                        self.repo.upsert_candidate(run_id, cand_eval)
                        self.repo.save_checks(run_id, cand_checks)
                        self.repo.append_event(
                            run_id,
                            "candidate_evaluated",
                            RunState.COMPARING.value,
                            f"{cand_id} ('{alt_prop.title}'): {cand_eval.passed_checks}/{declared_checks} passed, {cand_eval.failed_checks} failed, exposure {cand_eval.intended_exposed_count}/{cand_eval.eligible_identities_count}, eligible={cand_eval.eligible}.",
                            {
                                "candidate_id": cand_id,
                                "eligible": cand_eval.eligible,
                                "pass": cand_eval.passed_checks,
                                "fail": cand_eval.failed_checks,
                                "unknown": cand_eval.unknown_checks,
                                "exposed": cand_eval.intended_exposed_count,
                            },
                        )

                # Rank candidates deterministically & verify target did not drift during sandbox testing
                ranked = rank_candidates(all_candidates)
                self.repo.replace_candidates(run_id, ranked)
                evidence_digest = compute_evidence_digest(
                    scenario.scenario_id, scenario.manifest_hash, baseline_digest, ranked
                )
                eligible_candidates = [c for c in ranked if c.eligible]

                target_after = self.provider.read_snapshot(
                    EnvRole.TARGET, feature_names=scenario.allowed_features
                )
                metrics = self._snapshot_metrics(start_stats, traces, started)

                if target_after.digest != baseline_digest:
                    reason = (
                        f"Demo target '{target_after.env_name}' drifted during analysis "
                        f"({baseline_digest[:12]} -> {target_after.digest[:12]}). Re-run required before approval."
                    )
                    self.repo.update_run_fields(
                        run_id,
                        state=RunState.BLOCKED,
                        evidence_digest=evidence_digest,
                        blocking_reason=reason,
                        metrics=metrics,
                    )
                    self.repo.append_event(run_id, "run_blocked", RunState.BLOCKED.value, reason)
                    return

                if not eligible_candidates:
                    reason = (
                        "No candidate satisfied strict MVP eligibility (zero invariant failures, "
                        "complete check coverage, and positive intended exposure). Abstaining from recommendation."
                    )
                    self.repo.update_run_fields(
                        run_id,
                        state=RunState.BLOCKED,
                        evidence_digest=evidence_digest,
                        blocking_reason=reason,
                        metrics=metrics,
                    )
                    self.repo.append_event(run_id, "run_blocked", RunState.BLOCKED.value, reason)
                    return

                winner = eligible_candidates[0]
                self.repo.update_run_fields(
                    run_id,
                    state=RunState.REVIEW_READY,
                    evidence_digest=evidence_digest,
                    recommended_candidate_id=winner.candidate_id,
                    blocking_reason=None,
                    metrics=metrics,
                )
                self.repo.append_event(
                    run_id,
                    "review_ready",
                    RunState.REVIEW_READY.value,
                    f"Review ready. Top verified candidate: '{winner.title}' ({winner.intended_exposed_count}/{winner.eligible_identities_count} eligible exposed, 0 failures, {winner.operations_count} op(s)). Human approval required to apply to {target_snap.env_name}.",
                    {
                        "recommended_candidate_id": winner.candidate_id,
                        "evidence_digest": evidence_digest,
                    },
                )

            except (PolicyValidationError, ValueError) as exc:
                msg = self.settings.redact(str(exc))
                self.repo.update_run_fields(
                    run_id,
                    state=RunState.BLOCKED,
                    blocking_reason=msg,
                    metrics=self._snapshot_metrics(start_stats, traces, started),
                )
                self.repo.append_event(run_id, "run_blocked", RunState.BLOCKED.value, msg)
            except Exception as exc:
                msg = self.settings.redact(str(exc))
                self.repo.update_run_fields(
                    run_id,
                    state=RunState.FAILED,
                    blocking_reason=msg,
                    metrics=self._snapshot_metrics(start_stats, traces, started),
                )
                self.repo.append_event(run_id, "run_failed", RunState.FAILED.value, msg)

    def _test_candidate_in_sandbox(
        self,
        run_id: str,
        scenario: ScenarioManifest,
        sandbox_baseline: EnvironmentSnapshot,
        candidate_id: str,
        proposal: ProposedCandidate,
        identities: list,
        declared_checks: int,
        primary_feat: str,
        baseline_flags_map: dict[str, dict[str, bool]],
        baseline_failed_keys: set[tuple[str, str]],
        baseline_exposed_count: int,
        baseline_has_failures: bool,
        intent_direction: str,
    ) -> tuple[CandidateEvaluation, list[CheckResult]]:
        """Apply candidate to sandbox, evaluate all identities, and ALWAYS restore sandbox baseline."""
        t0 = time.perf_counter()
        inverse_ops = compute_inverse_operations(proposal.operations, sandbox_baseline)
        resulting_digest: str | None = None
        checks: list[CheckResult] = []
        current_flags_map: dict[str, dict[str, bool]] = {}

        applied = False
        try:
            after_snap = self.provider.apply_operations(
                env_role=EnvRole.SANDBOX,
                operations=proposal.operations,
                expected_digest=sandbox_baseline.digest,
                feature_scope=scenario.allowed_features,
                sentinel_identities=identities,
            )
            applied = True
            resulting_digest = after_snap.digest
            self.repo.save_snapshot(run_id, f"sandbox_{candidate_id}", after_snap)

            resolutions = self.provider.resolve_identities(
                EnvRole.SANDBOX, identities, scenario.allowed_features
            )
            checks, current_flags_map = self._evaluate_resolutions(
                scenario, candidate_id, resolutions
            )
        finally:
            if applied:
                restored_snap = self.provider.apply_operations(
                    env_role=EnvRole.SANDBOX,
                    operations=inverse_ops,
                    expected_digest=None,
                    feature_scope=scenario.allowed_features,
                    sentinel_identities=identities,
                )
                if restored_snap.digest != sandbox_baseline.digest:
                    raise RuntimeError(
                        f"Sandbox restoration failed after testing {candidate_id}: "
                        f"expected {sandbox_baseline.digest[:12]}, got {restored_snap.digest[:12]}."
                    )

        target_flags = {
            ident.identity_id: current_flags_map.get(ident.identity_id, {}).get(primary_feat)
            for ident in identities
        }
        dur_ms = max(1, int((time.perf_counter() - t0) * 1000))
        evaluation = build_candidate_evaluation(
            EvaluationStatsInput(
                candidate_id=candidate_id,
                proposal=proposal,
                inverse_operations=inverse_ops,
                resulting_digest=resulting_digest,
                identities=identities,
                declared_checks=declared_checks,
                checks=checks,
                resolved_target_flags=target_flags,
                baseline_resolved_flags=baseline_flags_map,
                current_resolved_flags=current_flags_map,
                baseline_failed_keys=baseline_failed_keys,
                baseline_exposed_count=baseline_exposed_count,
                baseline_has_failures=baseline_has_failures,
                intent_direction=intent_direction,
                duration_ms=dur_ms,
            )
        )
        return evaluation, checks
