"use client";

import { useState } from "react";
import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Eye,
  ShieldAlert,
  Sparkles,
  XCircle,
} from "lucide-react";
import { formatDuration, formatOperation } from "@/lib/format";
import type { CandidateEvaluation } from "@/lib/types";

interface CandidateComparisonProps {
  candidates: CandidateEvaluation[];
  selectedCandidateId: string | null;
  onSelectForApproval: (candidateId: string) => void;
  onInspectCandidateWitnesses: (candidateId: string) => void;
}

function SourcePill({ source }: { source: CandidateEvaluation["source"] }) {
  if (source === "llm") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-[#B9CCF7] bg-[var(--primary-soft)] px-1.5 py-0.5 text-[11px] font-medium text-[var(--primary)]">
        <Sparkles className="h-3 w-3" aria-hidden="true" />
        <span>AI proposed</span>
      </span>
    );
  }
  if (source === "requested") {
    return (
      <span className="inline-flex items-center rounded border border-[var(--border)] bg-[var(--surface-subtle)] px-1.5 py-0.5 text-[11px] font-medium text-[var(--ink)]">
        Requested
      </span>
    );
  }
  if (source === "deterministic") {
    return (
      <span className="inline-flex items-center rounded border border-[var(--border)] bg-[var(--canvas)] px-1.5 py-0.5 text-[11px] font-medium text-[var(--muted)]">
        Deterministic
      </span>
    );
  }
  return (
    <span className="inline-flex items-center rounded border border-[var(--border)] bg-[var(--canvas)] px-1.5 py-0.5 text-[11px] font-medium text-[var(--muted)]">
      Baseline
    </span>
  );
}

export function CandidateComparison({
  candidates,
  selectedCandidateId,
  onSelectForApproval,
  onInspectCandidateWitnesses,
}: CandidateComparisonProps) {
  const [expandedCohortId, setExpandedCohortId] = useState<string | null>(
    candidates.find((c) => c.rank === 1)?.candidate_id ?? null,
  );

  if (candidates.length === 0) {
    return (
      <section className="fw-panel p-5">
        <h2 className="text-sm font-semibold text-[var(--ink)]">Candidate comparison</h2>
        <p className="mt-2 text-sm text-[var(--muted)]">
          Waiting for sandbox evaluations to populate candidate evidence…
        </p>
      </section>
    );
  }

  return (
    <section aria-labelledby="heading-candidates" className="fw-panel overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] px-5 py-3.5">
        <div>
          <h2 id="heading-candidates" className="text-sm font-semibold text-[var(--ink)]">
            Verified candidate comparison
          </h2>
          <p className="text-xs text-[var(--muted)]">
            Sorted eligible-first by zero invariant failures, full check coverage, maximum eligible
            exposure, then smallest diff.
          </p>
        </div>
        <span className="font-mono text-xs text-[var(--muted)] tabular-nums">
          {candidates.filter((c) => c.eligible).length} eligible / {candidates.length} evaluated
        </span>
      </div>

      {/* Desktop accessible table */}
      <div className="hidden md:block overflow-x-auto">
        <table className="w-full border-collapse text-left text-sm">
          <caption className="sr-only">
            Comparison of baseline, requested, and alternative Flagsmith configurations with check
            counts, eligible identity exposure, operation count, and eligibility.
          </caption>
          <thead>
            <tr className="border-b border-[var(--border)] bg-[var(--canvas)] text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
              <th scope="col" className="px-4 py-2.5">
                Candidate &amp; diff
              </th>
              <th scope="col" className="px-3 py-2.5">
                Checks (Pass / Fail / Unk)
              </th>
              <th scope="col" className="px-3 py-2.5">
                Eligible exposure
              </th>
              <th scope="col" className="px-3 py-2.5 text-right">
                Changed
              </th>
              <th scope="col" className="px-3 py-2.5 text-right">
                Ops
              </th>
              <th scope="col" className="px-4 py-2.5 text-right">
                Actions
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {candidates.map((cand) => {
              const isSelected = selectedCandidateId === cand.candidate_id;
              const pct =
                cand.eligible_identities_count > 0
                  ? Math.round(
                      (cand.intended_exposed_count / cand.eligible_identities_count) * 100,
                    )
                  : 0;
              const isExpanded = expandedCohortId === cand.candidate_id;

              return (
                <tr
                  key={cand.candidate_id}
                  className={`align-top transition-colors ${
                    isSelected
                      ? "bg-[var(--primary-soft)]/45"
                      : "hover:bg-[var(--canvas)]/60"
                  }`}
                >
                  <td className="px-4 py-3.5 max-w-[340px]">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {cand.rank !== null && (
                        <span className="inline-flex items-center rounded bg-[var(--success-bg)] border border-[var(--success-border)] px-1.5 py-0.5 font-mono text-[11px] font-semibold text-[var(--success)] tabular-nums">
                          #{cand.rank}
                        </span>
                      )}
                      <span className="font-semibold text-[var(--ink)]">{cand.title}</span>
                      <SourcePill source={cand.source} />
                    </div>

                    {cand.operations.length > 0 ? (
                      <ul className="mt-1.5 space-y-1">
                        {cand.operations.map((op, i) => (
                          <li
                            key={`${cand.candidate_id}-op-${i}`}
                            className="rounded bg-[var(--surface-subtle)] px-2 py-0.5 font-mono text-[11px] text-[var(--ink)]"
                          >
                            {formatOperation(op)}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <div className="mt-1 text-xs text-[var(--muted)]">
                        No changes (current Flagsmith baseline)
                      </div>
                    )}

                    {!cand.eligible &&
                      cand.source !== "baseline" &&
                      cand.ineligibility_reasons.length > 0 && (
                        <div className="mt-1.5 text-xs text-[var(--danger)]">
                          {cand.ineligibility_reasons[0]}
                        </div>
                      )}

                    <button
                      type="button"
                      onClick={() =>
                        setExpandedCohortId(isExpanded ? null : cand.candidate_id)
                      }
                      aria-expanded={isExpanded}
                      className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-[var(--primary)] hover:underline"
                    >
                      {isExpanded ? (
                        <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                      ) : (
                        <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      <span>Cohort breakdown ({cand.cohort_breakdown.length})</span>
                    </button>

                    {isExpanded && cand.cohort_breakdown.length > 0 && (
                      <div className="mt-2 space-y-1.5 rounded-md border border-[var(--border)] bg-[var(--surface)] p-2.5">
                        {cand.cohort_breakdown.map((cb) => {
                          const expW =
                            cb.total_identities > 0
                              ? Math.round((cb.exposed_identities / cb.total_identities) * 100)
                              : 0;
                          return (
                            <div key={cb.cohort} className="text-[11px]">
                              <div className="flex items-center justify-between gap-2 tabular-nums">
                                <span className="font-mono text-[var(--ink)]">{cb.cohort}</span>
                                <span className="text-[var(--muted)]">
                                  {cb.exposed_identities}/{cb.total_identities} exposed
                                  {cb.failing_identities > 0 && (
                                    <span className="ml-1.5 font-semibold text-[var(--danger)]">
                                      · {cb.failing_identities} failing
                                    </span>
                                  )}
                                </span>
                              </div>
                              <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-subtle)]">
                                <div
                                  className="h-full rounded-full transition-all"
                                  style={{
                                    width: `${expW}%`,
                                    backgroundColor:
                                      cb.failing_identities > 0
                                        ? "var(--danger)"
                                        : "var(--primary)",
                                  }}
                                />
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </td>

                  <td className="px-3 py-3.5 whitespace-nowrap tabular-nums">
                    <div className="flex flex-col gap-1 text-xs">
                      <span className="inline-flex items-center gap-1 font-medium text-[var(--success)]">
                        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>
                          {cand.passed_checks}/{cand.declared_checks} pass
                        </span>
                      </span>
                      {cand.failed_checks > 0 && (
                        <span className="inline-flex items-center gap-1 font-semibold text-[var(--danger)]">
                          <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>
                            {cand.failed_checks} fail ({cand.newly_failing_checks} new)
                          </span>
                        </span>
                      )}
                      {cand.unknown_checks > 0 && (
                        <span className="inline-flex items-center gap-1 font-semibold text-[var(--warning)]">
                          <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>{cand.unknown_checks} unknown</span>
                        </span>
                      )}
                      <span className="text-[11px] text-[var(--muted)]">
                        {formatDuration(cand.duration_ms)}
                      </span>
                    </div>
                  </td>

                  <td className="px-3 py-3.5 min-w-[140px] tabular-nums">
                    <div className="flex items-baseline justify-between gap-2 text-xs">
                      <span className="font-semibold text-[var(--ink)]">
                        {cand.intended_exposed_count} / {cand.eligible_identities_count}
                      </span>
                      <span className="font-mono text-[11px] text-[var(--muted)]">{pct}%</span>
                    </div>
                    <div
                      className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-[var(--surface-subtle)]"
                      aria-hidden="true"
                    >
                      <div
                        className="h-full rounded-full"
                        style={{
                          width: `${pct}%`,
                          backgroundColor: cand.eligible
                            ? "var(--success)"
                            : cand.failed_checks > 0
                              ? "var(--danger)"
                              : "var(--muted)",
                        }}
                      />
                    </div>
                    <div className="mt-1 text-[11px] text-[var(--muted)]">
                      of {cand.eligible_identities_count} eligible tested
                    </div>
                  </td>

                  <td className="px-3 py-3.5 text-right font-mono text-xs tabular-nums text-[var(--ink)]">
                    {cand.changed_identities}/{cand.total_identities}
                  </td>

                  <td className="px-3 py-3.5 text-right font-mono text-xs tabular-nums text-[var(--ink)]">
                    {cand.operations_count}
                  </td>

                  <td className="px-4 py-3.5 text-right whitespace-nowrap">
                    <div className="flex flex-col items-end gap-1.5">
                      {cand.eligible && (
                        <button
                          type="button"
                          onClick={() => onSelectForApproval(cand.candidate_id)}
                          aria-pressed={isSelected}
                          className={`fw-btn whitespace-nowrap text-xs ${
                            isSelected ? "fw-btn-primary" : "fw-btn-secondary"
                          }`}
                        >
                          {isSelected ? "Selected for approval" : "Select candidate"}
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => onInspectCandidateWitnesses(cand.candidate_id)}
                        className="fw-btn fw-btn-ghost whitespace-nowrap text-xs text-[var(--primary)]"
                      >
                        <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>
                          {cand.failed_checks > 0
                            ? `View ${cand.failed_checks} failures`
                            : "Inspect checks"}
                        </span>
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Mobile stacked cards (<768px) — zero horizontal page overflow */}
      <div className="divide-y divide-[var(--border)] md:hidden">
        {candidates.map((cand) => {
          const isSelected = selectedCandidateId === cand.candidate_id;
          const pct =
            cand.eligible_identities_count > 0
              ? Math.round((cand.intended_exposed_count / cand.eligible_identities_count) * 100)
              : 0;
          return (
            <article
              key={cand.candidate_id}
              className={`p-4 space-y-2.5 ${
                isSelected ? "bg-[var(--primary-soft)]/45" : ""
              }`}
            >
              <div className="flex flex-wrap items-center gap-1.5">
                {cand.rank !== null && (
                  <span className="rounded bg-[var(--success-bg)] border border-[var(--success-border)] px-1.5 py-0.5 font-mono text-xs font-semibold text-[var(--success)]">
                    #{cand.rank}
                  </span>
                )}
                <h3 className="text-sm font-semibold text-[var(--ink)]">{cand.title}</h3>
                <SourcePill source={cand.source} />
              </div>

              {cand.operations.length > 0 && (
                <ul className="space-y-1">
                  {cand.operations.map((op, i) => (
                    <li
                      key={`${cand.candidate_id}-mob-op-${i}`}
                      className="rounded bg-[var(--surface-subtle)] px-2 py-1 font-mono text-[11px] break-all text-[var(--ink)]"
                    >
                      {formatOperation(op)}
                    </li>
                  ))}
                </ul>
              )}

              <div className="grid grid-cols-3 gap-2 rounded-md border border-[var(--border)] bg-[var(--canvas)] p-2.5 text-xs tabular-nums">
                <div>
                  <div className="text-[11px] text-[var(--muted)]">Checks</div>
                  <div className="font-semibold text-[var(--ink)]">
                    {cand.passed_checks}/{cand.declared_checks}
                  </div>
                  {cand.failed_checks > 0 && (
                    <div className="text-[11px] font-semibold text-[var(--danger)]">
                      {cand.failed_checks} fail
                    </div>
                  )}
                </div>
                <div>
                  <div className="text-[11px] text-[var(--muted)]">Exposure</div>
                  <div className="font-semibold text-[var(--ink)]">
                    {cand.intended_exposed_count}/{cand.eligible_identities_count}
                  </div>
                  <div className="text-[11px] text-[var(--muted)]">{pct}%</div>
                </div>
                <div>
                  <div className="text-[11px] text-[var(--muted)]">Ops</div>
                  <div className="font-semibold text-[var(--ink)]">{cand.operations_count}</div>
                </div>
              </div>

              {!cand.eligible &&
                cand.source !== "baseline" &&
                cand.ineligibility_reasons.length > 0 && (
                  <p className="text-xs text-[var(--danger)]">{cand.ineligibility_reasons[0]}</p>
                )}

              <div className="flex flex-wrap gap-2 pt-1">
                {cand.eligible && (
                  <button
                    type="button"
                    onClick={() => onSelectForApproval(cand.candidate_id)}
                    className={`fw-btn flex-1 text-xs ${
                      isSelected ? "fw-btn-primary" : "fw-btn-secondary"
                    }`}
                  >
                    {isSelected ? "Selected" : "Select for approval"}
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => onInspectCandidateWitnesses(cand.candidate_id)}
                  className="fw-btn fw-btn-secondary flex-1 text-xs"
                >
                  <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Witnesses</span>
                </button>
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}
