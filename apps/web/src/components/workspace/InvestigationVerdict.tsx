"use client";

import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Eye,
  Loader2,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { formatDuration, formatOperation, isActiveRunState, shortDigest } from "@/lib/format";
import type { CandidateEvaluation, CheckResult, RunDetail, RunEvent } from "@/lib/types";

interface InvestigationVerdictProps {
  run: RunDetail;
  selectedCandidate: CandidateEvaluation | null;
  latestEvent: RunEvent | null;
  firstFailingWitness: CheckResult | null;
  onInspectFailingWitness: () => void;
  onJumpToApproval: () => void;
}

export function InvestigationVerdict({
  run,
  selectedCandidate,
  latestEvent,
  firstFailingWitness,
  onInspectFailingWitness,
  onJumpToApproval,
}: InvestigationVerdictProps) {
  const reduced = useReducedMotion();
  const active = isActiveRunState(run.state);
  const requested = run.candidates.find((c) => c.candidate_id === "requested") ?? null;
  const recommended =
    selectedCandidate ??
    run.candidates.find((c) => c.candidate_id === run.recommended_candidate_id) ??
    run.candidates.find((c) => c.eligible) ??
    null;

  const requestedFailures = requested?.newly_failing_checks ?? requested?.failed_checks ?? 0;
  const recommendedFailures = recommended?.failed_checks ?? 0;
  const preventedFailures =
    requested && recommended && recommended.eligible
      ? Math.max(0, requestedFailures - recommendedFailures)
      : 0;

  const eligibleTotal =
    recommended?.eligible_identities_count ?? requested?.eligible_identities_count ?? 0;
  const retainedExposed = recommended?.eligible ? recommended.intended_exposed_count : 0;
  const retainedPct =
    eligibleTotal > 0 ? Math.round((retainedExposed / eligibleTotal) * 100) : 0;

  const primaryHypothesis = run.hypotheses[0] ?? null;

  // Build honest, data-driven headline + tone for every run state
  let tone: "progress" | "ready" | "applied" | "rolled_back" | "blocked" = "progress";
  let eyebrow = "Live Flagsmith sandbox investigation";
  let headline = latestEvent?.message || "Evaluating baseline and candidate flag states…";

  if (active) {
    tone = "progress";
    if (run.state === "BASELINING") {
      eyebrow = "Stage 1 of 5 · Baseline Parity";
      headline = `Verifying ${run.target_env_name} / ${run.sandbox_env_name} parity and evaluating synthetic baseline`;
    } else if (run.state === "PROBING") {
      eyebrow = "Stage 2 of 5 · Probing Requested Change";
      headline = `Testing requested rollout against live Flagsmith SDK in ${run.sandbox_env_name}`;
    } else if (run.state === "COMPARING") {
      eyebrow = "Stage 3 of 5 · AI Candidate Verification";
      headline =
        requestedFailures > 0
          ? `Caught ${requestedFailures} invariant failure${requestedFailures === 1 ? "" : "s"} — verifying AI-proposed safer alternatives in ${run.sandbox_env_name}`
          : `Evaluating candidate configurations in ${run.sandbox_env_name}`;
    } else if (run.state === "APPLYING" || run.state === "VERIFYING") {
      eyebrow = "Stage 5 of 5 · Applying & Verifying Target";
      headline = `Executing approved Flagsmith diff and live verification on ${run.target_env_name}`;
    } else if (run.state === "ROLLING_BACK") {
      eyebrow = "Rollback in Progress";
      headline = `Restoring ${run.target_env_name} to baseline digest ${shortDigest(run.baseline_digest)}`;
    }
  } else if (run.state === "APPLIED") {
    tone = "applied";
    eyebrow = `Applied & verified on ${run.target_env_name}`;
    const postPass = run.post_apply_checks.filter((c) => c.status === "PASS").length;
    headline =
      preventedFailures > 0
        ? `Safer alternative live on ${run.target_env_name}: ${preventedFailures} invariant failure${preventedFailures === 1 ? "" : "s"} prevented, ${retainedExposed}/${eligibleTotal} (${retainedPct}%) eligible identities exposed, ${postPass}/${run.post_apply_checks.length} live checks passed.`
        : `Approved change verified live on ${run.target_env_name} (${postPass}/${run.post_apply_checks.length} checks passed).`;
  } else if (run.state === "ROLLED_BACK") {
    tone = "rolled_back";
    eyebrow = `Verified rollback on ${run.target_env_name}`;
    const rbPass = run.post_rollback_checks.filter((c) => c.status === "PASS").length;
    headline = `Target restored to exact baseline digest ${shortDigest(run.baseline_digest)} with ${rbPass}/${run.post_rollback_checks.length} live Flagsmith checks passing.`;
  } else if (run.state === "REVIEW_READY" || run.state === "APPROVED") {
    tone = "ready";
    if (requested && !requested.eligible && recommended?.eligible) {
      eyebrow = "Verdict · Requested rollout unsafe — verified alternative ready";
      headline = `Requested rollout breaks ${requestedFailures} invariant check${requestedFailures === 1 ? "" : "s"}; verified alternative prevents all ${preventedFailures} failure${preventedFailures === 1 ? "" : "s"} while retaining ${retainedPct}% (${retainedExposed}/${eligibleTotal}) eligible exposure.`;
    } else if (requested?.eligible) {
      eyebrow = "Verdict · Requested rollout verified clean";
      headline = `Requested rollout passed all ${requested.passed_checks}/${requested.declared_checks} invariant checks with 0 failures and ${retainedPct}% (${retainedExposed}/${eligibleTotal}) eligible exposure.`;
    } else {
      eyebrow = "Verdict · Verified candidate ready for human approval";
      headline = `Candidate "${recommended?.title ?? "selected"}" passed all checks with 0 failures.`;
    }
  } else {
    tone = "blocked";
    eyebrow =
      run.state === "WRITE_UNKNOWN"
        ? "Action required · Target write outcome unknown"
        : run.state === "ROLLBACK_REVIEW"
          ? "Action required · Post-apply verification diverged"
          : "Verdict · Rollout blocked by safety policy";
    headline =
      run.blocking_reason ||
      `Requested rollout broke ${requestedFailures} invariant check${requestedFailures === 1 ? "" : "s"} and no eligible mitigation passed verification.`;
  }

  const borderStyle =
    tone === "applied" || tone === "rolled_back"
      ? "border-[var(--success-border)] border-l-4 border-l-[var(--success)]"
      : tone === "ready"
        ? "border-[#B9CCF7] border-l-4 border-l-[var(--primary)]"
        : tone === "blocked"
          ? "border-[var(--danger-border)] border-l-4 border-l-[var(--danger)]"
          : "border-[#B9CCF7] border-l-4 border-l-[var(--primary)]";

  const eyebrowColor =
    tone === "applied" || tone === "rolled_back"
      ? "text-[var(--success)]"
      : tone === "blocked"
        ? "text-[var(--danger)]"
        : "text-[var(--primary)]";

  // Derive plain-English What / Why / AI Recommends
  const failingCohorts =
    [...(requested?.cohort_breakdown ?? [])]
      .filter((c) => c.failing_identities > 0)
      .sort((a, b) => b.failing_identities - a.failing_identities)
      .map((c) => `${c.cohort} (${c.failing_identities}/${c.total_identities})`);

  const whatWentWrong =
    requestedFailures > 0
      ? `Requested change failed ${requestedFailures}/${requested?.declared_checks ?? 72} checks across ${failingCohorts.length > 0 ? failingCohorts.slice(0, 3).join(", ") : "affected identities"}.`
      : requested
        ? `0 invariant failures observed across ${requested.declared_checks} checks.`
        : "Probing requested configuration against synthetic identities…";

  const whyItHappened = primaryHypothesis
    ? `${primaryHypothesis.flag_names.join(" × ")} (${primaryHypothesis.cohort_predicate}): ${primaryHypothesis.reason}`
    : firstFailingWitness
      ? `${firstFailingWitness.invariant_title} failed on ${firstFailingWitness.identity_id} (${firstFailingWitness.code_ref}).`
      : active
        ? "Inspecting live Flagsmith configuration, fixture source code, and SDK resolution outputs."
        : "No flag-interaction failure triggered in tested cohorts.";

  const recommendationText =
    recommended && recommended.eligible
      ? `${recommended.title} (${recommended.operations.map(formatOperation).join(" ; ")})`
      : run.blocking_reason
        ? "Abstain from rollout — no candidate satisfied zero-failure strict MVP policy."
        : "Awaiting sandbox verification of proposed alternatives.";

  return (
    <motion.section
      aria-labelledby="heading-verdict"
      initial={reduced ? false : { opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.22 }}
      className={`fw-panel ${borderStyle} overflow-hidden`}
    >
      <div className="p-5 sm:p-6">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
          {/* Left: Executive 10-second narrative */}
          <div className="min-w-0 flex-1 space-y-3.5">
            <div className={`inline-flex items-center gap-1.5 text-xs font-semibold ${eyebrowColor}`}>
              {tone === "progress" ? (
                <Loader2 className="h-4 w-4 animate-spin shrink-0" aria-hidden="true" />
              ) : tone === "applied" ? (
                <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
              ) : tone === "rolled_back" ? (
                <RotateCcw className="h-4 w-4 shrink-0" aria-hidden="true" />
              ) : tone === "blocked" ? (
                <ShieldAlert className="h-4 w-4 shrink-0" aria-hidden="true" />
              ) : (
                <ShieldCheck className="h-4 w-4 shrink-0" aria-hidden="true" />
              )}
              <span className="uppercase tracking-wider text-[11px]">{eyebrow}</span>
            </div>

            <h2
              id="heading-verdict"
              className="text-lg sm:text-[20px] font-semibold tracking-tight text-[var(--ink)] leading-snug"
            >
              {headline}
            </h2>

            {/* Structured What / Why / AI Recommends */}
            {!active || requestedFailures > 0 || primaryHypothesis ? (
              <dl className="grid grid-cols-1 gap-2.5 pt-1 text-xs">
                <div className="grid grid-cols-1 gap-1 sm:grid-cols-[136px_1fr] sm:items-baseline">
                  <dt className="font-semibold text-[var(--muted)]">What went wrong</dt>
                  <dd className="text-[var(--ink)]">{whatWentWrong}</dd>
                </div>
                <div className="grid grid-cols-1 gap-1 sm:grid-cols-[136px_1fr] sm:items-baseline">
                  <dt className="font-semibold text-[var(--muted)]">Root cause</dt>
                  <dd className="text-[var(--ink)]">{whyItHappened}</dd>
                </div>
                <div className="grid grid-cols-1 gap-1 sm:grid-cols-[136px_1fr] sm:items-baseline">
                  <dt className="inline-flex items-center gap-1 font-semibold text-[var(--primary)]">
                    <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>AI recommends</span>
                  </dt>
                  <dd className="font-medium text-[var(--ink)] break-words">
                    {recommendationText}
                  </dd>
                </div>
              </dl>
            ) : (
              <p className="text-xs text-[var(--muted)]">
                {latestEvent?.message || "Executing live Flagsmith evaluations…"}
              </p>
            )}

            {/* Quick action buttons */}
            {!active && (
              <div className="flex flex-wrap items-center gap-2.5 pt-1">
                {(run.state === "REVIEW_READY" ||
                  run.state === "APPROVED" ||
                  run.state === "APPLIED" ||
                  run.state === "ROLLBACK_REVIEW" ||
                  run.state === "WRITE_UNKNOWN") && (
                  <button
                    type="button"
                    onClick={onJumpToApproval}
                    className={`fw-btn text-xs ${
                      run.state === "APPLIED" || run.state === "ROLLBACK_REVIEW"
                        ? "fw-btn-danger"
                        : "fw-btn-primary"
                    }`}
                  >
                    <span>
                      {run.state === "APPLIED" || run.state === "ROLLBACK_REVIEW"
                        ? "Review & approve rollback"
                        : run.state === "WRITE_UNKNOWN"
                          ? "Reconcile live target"
                          : `Review & approve for ${run.target_env_name}`}
                    </span>
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                )}

                {firstFailingWitness && (
                  <button
                    type="button"
                    onClick={onInspectFailingWitness}
                    className="fw-btn fw-btn-secondary text-xs"
                  >
                    <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Inspect failing witness ({firstFailingWitness.identity_id})</span>
                  </button>
                )}
              </div>
            )}
          </div>

          {/* Right: 3 high-signal outcome metrics (actual results only) */}
          <div className="grid grid-cols-3 gap-2.5 lg:w-[340px] lg:shrink-0 lg:grid-cols-1">
            <div className="rounded-lg border border-[var(--border)] bg-[var(--canvas)] px-3.5 py-2.5">
              <div className="text-[11px] font-medium text-[var(--muted)]">
                Prevented failures
              </div>
              <div className="mt-0.5 flex items-baseline gap-2 tabular-nums">
                <span
                  className={`text-xl font-semibold ${
                    preventedFailures > 0
                      ? "text-[var(--success)]"
                      : requestedFailures > 0
                        ? "text-[var(--danger)]"
                        : "text-[var(--ink)]"
                  }`}
                >
                  {active && !recommended ? "…" : preventedFailures}
                </span>
                {requestedFailures > 0 && recommended?.eligible && (
                  <span className="font-mono text-[11px] text-[var(--success)]">
                    {requestedFailures} → 0 fail
                  </span>
                )}
                {requestedFailures > 0 && !recommended?.eligible && !active && (
                  <span className="font-mono text-[11px] text-[var(--danger)]">
                    {requestedFailures} unmitigated
                  </span>
                )}
              </div>
            </div>

            <div className="rounded-lg border border-[var(--border)] bg-[var(--canvas)] px-3.5 py-2.5">
              <div className="text-[11px] font-medium text-[var(--muted)]">
                Retained safe exposure
              </div>
              <div className="mt-0.5 flex items-baseline gap-2 tabular-nums">
                <span className="text-xl font-semibold text-[var(--ink)]">
                  {active && !recommended ? "…" : `${retainedPct}%`}
                </span>
                <span className="font-mono text-[11px] text-[var(--muted)]">
                  {active && !recommended
                    ? "probing cohorts"
                    : recommended?.eligible
                      ? `${retainedExposed}/${eligibleTotal} eligible`
                      : `0/${eligibleTotal} safe`}
                </span>
              </div>
            </div>

            <div className="rounded-lg border border-[var(--border)] bg-[var(--canvas)] px-3.5 py-2.5">
              <div className="text-[11px] font-medium text-[var(--muted)]">
                Flagsmith verification
              </div>
              <div className="mt-0.5 flex items-baseline gap-2 tabular-nums">
                <span className="text-xl font-semibold text-[var(--ink)]">
                  {active ? "Live" : run.metrics.provider_evaluations}
                </span>
                <span className="font-mono text-[11px] text-[var(--muted)] truncate">
                  {active
                    ? `${run.sandbox_env_name}`
                    : `SDK evals · ${formatDuration(run.metrics.duration_ms)}`}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Subtle animated indeterminate bar ONLY while an investigation/mutation is actively running */}
      {active && (
        <div className="h-1 w-full overflow-hidden bg-[var(--primary-soft)]" aria-hidden="true">
          <motion.div
            className="h-full w-1/3 bg-[var(--primary)]"
            initial={reduced ? { x: "100%" } : { x: "-100%" }}
            animate={reduced ? { x: "100%" } : { x: "300%" }}
            transition={
              reduced ? { duration: 0 } : { duration: 1.6, repeat: Infinity, ease: "easeInOut" }
            }
          />
        </div>
      )}

      {/* Explicit warning footer if fallback was used */}
      {run.used_fallback && (
        <div className="flex items-center gap-2 border-t border-[var(--warning-border)] bg-[var(--warning-bg)] px-5 py-2 text-xs text-[var(--warning)]">
          <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>
            Note: deterministic fallback was used during planning; see planner audit trace for exact
            details.
          </span>
        </div>
      )}
    </motion.section>
  );
}
