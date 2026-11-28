"use client";

import { ArrowRight, CheckCircle2, Eye, ShieldCheck, Sparkles, XCircle } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { formatOperation } from "@/lib/format";
import type { CandidateEvaluation, RunDetail } from "@/lib/types";

interface RolloutComparisonCardProps {
  run: RunDetail;
  selectedCandidate: CandidateEvaluation | null;
  onInspectRequestedFailures: () => void;
  onJumpToApproval: () => void;
}

export function RolloutComparisonCard({
  run,
  selectedCandidate,
  onInspectRequestedFailures,
  onJumpToApproval,
}: RolloutComparisonCardProps) {
  const reduced = useReducedMotion();
  const requested = run.candidates.find((c) => c.candidate_id === "requested") ?? null;
  const alternative =
    selectedCandidate && selectedCandidate.candidate_id !== "requested"
      ? selectedCandidate
      : run.candidates.find((c) => c.eligible && c.candidate_id !== "requested") ?? null;

  if (!requested) return null;

  // If requested itself passed cleanly with zero failures, compare Baseline -> Requested cleanly
  const baseline = run.candidates.find((c) => c.candidate_id === "baseline") ?? null;
  const rightCand = alternative ?? requested;
  const leftCand = alternative ? requested : baseline ?? requested;

  if (!alternative && leftCand.candidate_id === rightCand.candidate_id) {
    return null;
  }

  const leftPassPct =
    leftCand.declared_checks > 0
      ? Math.round((leftCand.passed_checks / leftCand.declared_checks) * 100)
      : 0;
  const leftFailPct =
    leftCand.declared_checks > 0
      ? Math.round((leftCand.failed_checks / leftCand.declared_checks) * 100)
      : 0;
  const leftExpPct =
    leftCand.eligible_identities_count > 0
      ? Math.round((leftCand.intended_exposed_count / leftCand.eligible_identities_count) * 100)
      : 0;

  const rightPassPct =
    rightCand.declared_checks > 0
      ? Math.round((rightCand.passed_checks / rightCand.declared_checks) * 100)
      : 0;
  const rightExpPct =
    rightCand.eligible_identities_count > 0
      ? Math.round((rightCand.intended_exposed_count / rightCand.eligible_identities_count) * 100)
      : 0;

  const protectedCount = Math.max(
    0,
    leftCand.intended_exposed_count - rightCand.intended_exposed_count,
  );
  const preventedFailures = Math.max(0, leftCand.failed_checks - rightCand.failed_checks);
  const failingCohorts = [...leftCand.cohort_breakdown]
    .filter((c) => c.failing_identities > 0)
    .sort((a, b) => b.failing_identities - a.failing_identities);

  return (
    <motion.section
      aria-labelledby="heading-rollout-comparison"
      initial={reduced ? false : { opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.22 }}
      className="fw-panel p-5 space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 id="heading-rollout-comparison" className="text-sm font-semibold text-[var(--ink)]">
            {alternative
              ? "Requested rollout vs verified alternative"
              : "Current baseline vs verified requested rollout"}
          </h2>
          <p className="text-xs text-[var(--muted)]">
            Direct comparison on identical synthetic identities ({leftCand.total_identities}{" "}
            identities · {leftCand.declared_checks} checks each) evaluated via live Flagsmith SDK.
          </p>
        </div>

        {alternative && preventedFailures > 0 && (
          <span className="inline-flex items-center gap-1.5 rounded-md border border-[var(--success-border)] bg-[var(--success-bg)] px-2.5 py-1 text-xs font-semibold text-[var(--success)] tabular-nums">
            <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
            <span>
              −{preventedFailures} failure{preventedFailures === 1 ? "" : "s"} · {rightExpPct}%
              exposure retained
            </span>
          </span>
        )}
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1fr_auto_1fr] lg:items-stretch">
        {/* Left Card: Requested (or Baseline) */}
        <div
          className={`flex flex-col justify-between rounded-lg border p-4 space-y-3.5 ${
            leftCand.failed_checks > 0
              ? "border-[var(--danger-border)] bg-[var(--danger-bg)]/30"
              : "border-[var(--border)] bg-[var(--canvas)]"
          }`}
        >
          <div className="space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-[var(--ink)]">{leftCand.title}</span>
              {leftCand.failed_checks > 0 ? (
                <span className="inline-flex items-center gap-1 rounded border border-[var(--danger-border)] bg-[var(--danger-bg)] px-2 py-0.5 text-[11px] font-semibold text-[var(--danger)]">
                  <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Unsafe · Blocked</span>
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 rounded border border-[var(--border)] bg-[var(--surface)] px-2 py-0.5 text-[11px] font-medium text-[var(--muted)]">
                  Reference
                </span>
              )}
            </div>

            {/* Diff preview */}
            {leftCand.operations.length > 0 ? (
              <ul className="space-y-1">
                {leftCand.operations.map((op, i) => (
                  <li
                    key={`l-op-${i}`}
                    className="rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 font-mono text-[11px] text-[var(--ink)]"
                  >
                    {formatOperation(op)}
                  </li>
                ))}
              </ul>
            ) : (
              <div className="rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 text-xs text-[var(--muted)]">
                Current baseline Flagsmith state (0 operations)
              </div>
            )}

            {/* Invariants split bar */}
            <div className="space-y-1">
              <div className="flex items-center justify-between text-xs tabular-nums">
                <span className="text-[var(--muted)]">Invariant checks</span>
                <span>
                  <strong className="text-[var(--ink)]">
                    {leftCand.passed_checks}/{leftCand.declared_checks}
                  </strong>{" "}
                  pass
                  {leftCand.failed_checks > 0 && (
                    <strong className="ml-1.5 text-[var(--danger)]">
                      · {leftCand.failed_checks} failed
                    </strong>
                  )}
                </span>
              </div>
              <div
                className="flex h-2.5 w-full overflow-hidden rounded-full bg-[var(--surface-subtle)]"
                aria-hidden="true"
              >
                <motion.div
                  initial={reduced ? false : { width: 0 }}
                  animate={{ width: `${leftPassPct}%` }}
                  transition={{ duration: 0.32 }}
                  style={{ backgroundColor: "var(--success)" }}
                />
                {leftFailPct > 0 && (
                  <motion.div
                    initial={reduced ? false : { width: 0 }}
                    animate={{ width: `${leftFailPct}%` }}
                    transition={{ duration: 0.32 }}
                    style={{ backgroundColor: "var(--danger)" }}
                  />
                )}
              </div>
            </div>

            {/* Exposure bar */}
            <div className="space-y-1">
              <div className="flex items-center justify-between text-xs tabular-nums">
                <span className="text-[var(--muted)]">Eligible exposure</span>
                <span className="font-mono font-medium text-[var(--ink)]">
                  {leftCand.intended_exposed_count}/{leftCand.eligible_identities_count} (
                  {leftExpPct}%)
                </span>
              </div>
              <div
                className="h-2 w-full overflow-hidden rounded-full bg-[var(--surface-subtle)]"
                aria-hidden="true"
              >
                <motion.div
                  initial={reduced ? false : { width: 0 }}
                  animate={{ width: `${leftExpPct}%` }}
                  transition={{ duration: 0.32 }}
                  style={{
                    backgroundColor:
                      leftCand.failed_checks > 0 ? "var(--danger)" : "var(--muted)",
                  }}
                  className="h-full rounded-full"
                />
              </div>
            </div>

            {failingCohorts.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5 pt-0.5 text-[11px]">
                <span className="text-[var(--muted)]">Broken cohorts:</span>
                {failingCohorts.slice(0, 3).map((cb) => (
                  <span
                    key={cb.cohort}
                    className="rounded border border-[var(--danger-border)] bg-[var(--surface)] px-1.5 py-0.5 font-mono text-[var(--danger)]"
                  >
                    {cb.cohort} ({cb.failing_identities})
                  </span>
                ))}
              </div>
            )}
          </div>

          {leftCand.failed_checks > 0 && (
            <div className="pt-2 border-t border-[var(--danger-border)]/60">
              <button
                type="button"
                onClick={onInspectRequestedFailures}
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--danger)] hover:underline"
              >
                <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Inspect {leftCand.failed_checks} failing witnesses</span>
              </button>
            </div>
          )}
        </div>

        {/* Center transition connector */}
        <div className="hidden lg:flex flex-col items-center justify-center gap-1 px-1 text-[var(--muted)]">
          <div className="flex h-8 w-8 items-center justify-center rounded-full border border-[#B9CCF7] bg-[var(--primary-soft)] text-[var(--primary)]">
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </div>
          <span className="text-[10px] font-semibold uppercase tracking-wider">Verified</span>
        </div>

        {/* Right Card: Verified Alternative */}
        <div className="flex flex-col justify-between rounded-lg border border-[var(--success-border)] bg-[var(--success-bg)]/35 p-4 space-y-3.5">
          <div className="space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 min-w-0">
                {rightCand.rank !== null && (
                  <span className="rounded border border-[var(--success-border)] bg-[var(--success-bg)] px-1.5 py-0.5 font-mono text-[11px] font-semibold text-[var(--success)]">
                    #{rightCand.rank}
                  </span>
                )}
                <span className="text-xs font-semibold text-[var(--ink)] truncate">
                  {rightCand.title}
                </span>
              </div>
              <span className="inline-flex items-center gap-1 rounded border border-[var(--success-border)] bg-[var(--success-bg)] px-2 py-0.5 text-[11px] font-semibold text-[var(--success)] shrink-0">
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Verified Safe</span>
              </span>
            </div>

            <ul className="space-y-1">
              {rightCand.operations.map((op, i) => (
                <li
                  key={`r-op-${i}`}
                  className="rounded border border-[var(--success-border)] bg-[var(--surface)] px-2.5 py-1 font-mono text-[11px] text-[var(--ink)]"
                >
                  {formatOperation(op)}
                </li>
              ))}
            </ul>

            {/* Invariants bar */}
            <div className="space-y-1">
              <div className="flex items-center justify-between text-xs tabular-nums">
                <span className="text-[var(--muted)]">Invariant checks</span>
                <span>
                  <strong className="text-[var(--success)]">
                    {rightCand.passed_checks}/{rightCand.declared_checks} pass
                  </strong>
                  <span className="ml-1.5 text-[var(--muted)]">· 0 failed</span>
                </span>
              </div>
              <div
                className="h-2.5 w-full overflow-hidden rounded-full bg-[var(--surface-subtle)]"
                aria-hidden="true"
              >
                <motion.div
                  initial={reduced ? false : { width: 0 }}
                  animate={{ width: `${rightPassPct}%` }}
                  transition={{ duration: 0.34 }}
                  style={{ backgroundColor: "var(--success)" }}
                  className="h-full rounded-full"
                />
              </div>
            </div>

            {/* Retained exposure bar */}
            <div className="space-y-1">
              <div className="flex items-center justify-between text-xs tabular-nums">
                <span className="text-[var(--muted)]">Retained eligible exposure</span>
                <span className="font-mono font-semibold text-[var(--ink)]">
                  {rightCand.intended_exposed_count}/{rightCand.eligible_identities_count} (
                  {rightExpPct}%)
                </span>
              </div>
              <div
                className="h-2 w-full overflow-hidden rounded-full bg-[var(--surface-subtle)]"
                aria-hidden="true"
              >
                <motion.div
                  initial={reduced ? false : { width: 0 }}
                  animate={{ width: `${rightExpPct}%` }}
                  transition={{ duration: 0.34 }}
                  style={{ backgroundColor: "var(--primary)" }}
                  className="h-full rounded-full"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5 text-[11px] text-[var(--muted)]">
              <span className="inline-flex items-center gap-1">
                {rightCand.source === "llm" && (
                  <Sparkles className="h-3 w-3 text-[var(--primary)]" aria-hidden="true" />
                )}
                <span>
                  {rightCand.source === "llm"
                    ? `Proposed by ${run.runtime_model}`
                    : rightCand.source === "deterministic"
                      ? "Deterministic checklist"
                      : "Requested diff"}{" "}
                  · {rightCand.operations_count} Flagsmith op
                  {rightCand.operations_count === 1 ? "" : "s"}
                </span>
              </span>
              {alternative && protectedCount > 0 && (
                <span className="font-mono text-[var(--success)]">
                  {protectedCount} conflicting IDs protected
                </span>
              )}
            </div>
          </div>

          <div className="pt-2 border-t border-[var(--success-border)]/70 flex items-center justify-between gap-2">
            <span className="text-[11px] text-[var(--muted)]">
              Verified in <code className="font-mono text-[var(--ink)]">{run.sandbox_env_name}</code>
            </span>
            <button
              type="button"
              onClick={onJumpToApproval}
              className="inline-flex items-center gap-1 text-xs font-semibold text-[var(--primary)] hover:underline"
            >
              <span>
                {run.state === "APPLIED"
                  ? "View live verification"
                  : run.state === "ROLLED_BACK"
                    ? "View rollback record"
                    : `Proceed to ${run.target_env_name} approval`}
              </span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>
      </div>
    </motion.section>
  );
}
