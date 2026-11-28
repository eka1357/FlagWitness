"use client";

import { ChevronRight, Microscope } from "lucide-react";
import { CollapsibleSection } from "@/components/ui/CollapsibleSection";
import { CheckStatusBadge } from "@/components/ui/StatusBadge";
import type { CandidateEvaluation, CheckResult, CheckStatus } from "@/lib/types";

interface WitnessListProps {
  candidates: CandidateEvaluation[];
  checks: CheckResult[];
  candidateFilter: string;
  statusFilter: "ALL" | CheckStatus;
  selectedWitnessId: string | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCandidateFilterChange: (val: string) => void;
  onStatusFilterChange: (val: "ALL" | CheckStatus) => void;
  onSelectWitness: (check: CheckResult) => void;
}

export function WitnessList({
  candidates,
  checks,
  candidateFilter,
  statusFilter,
  selectedWitnessId,
  open,
  onOpenChange,
  onCandidateFilterChange,
  onStatusFilterChange,
  onSelectWitness,
}: WitnessListProps) {
  const filtered = checks.filter((c) => {
    if (candidateFilter !== "ALL" && c.candidate_id !== candidateFilter) return false;
    if (statusFilter !== "ALL" && c.status !== statusFilter) return false;
    return true;
  });

  const sorted = [...filtered].sort((a, b) => {
    const order: Record<CheckStatus, number> = { FAIL: 0, UNKNOWN: 1, PASS: 2 };
    if (order[a.status] !== order[b.status]) return order[a.status] - order[b.status];
    return a.identity_id.localeCompare(b.identity_id);
  });

  const failCount = checks.filter((c) => c.status === "FAIL").length;
  const unkCount = checks.filter((c) => c.status === "UNKNOWN").length;

  return (
    <CollapsibleSection
      title="Executable witnesses & invariant checks"
      subtitle="Click any check row to inspect resolved Flagsmith flags, synthetic traits, code excerpt, and replay CLI."
      icon={<Microscope className="h-4 w-4 text-[var(--primary)]" aria-hidden="true" />}
      open={open}
      onOpenChange={onOpenChange}
      badge={
        <div className="flex flex-wrap items-center gap-1.5 font-mono text-[11px] tabular-nums">
          <span className="rounded border border-[var(--border)] bg-[var(--canvas)] px-2 py-0.5 text-[var(--muted)]">
            {checks.length} total
          </span>
          {failCount > 0 && (
            <span className="rounded border border-[var(--danger-border)] bg-[var(--danger-bg)] px-2 py-0.5 font-semibold text-[var(--danger)]">
              {failCount} fail
            </span>
          )}
          {unkCount > 0 && (
            <span className="rounded border border-[var(--warning-border)] bg-[var(--warning-bg)] px-2 py-0.5 font-semibold text-[var(--warning)]">
              {unkCount} unknown
            </span>
          )}
        </div>
      }
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] bg-[var(--canvas)] px-5 py-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <label className="sr-only" htmlFor="fw-cand-filter">
            Filter by candidate
          </label>
          <select
            id="fw-cand-filter"
            value={candidateFilter}
            onChange={(e) => onCandidateFilterChange(e.target.value)}
            className="fw-input h-9 px-2.5 text-xs"
          >
            <option value="ALL">All candidates ({checks.length})</option>
            {candidates.map((c) => (
              <option key={c.candidate_id} value={c.candidate_id}>
                {c.title} ({c.failed_checks} fail)
              </option>
            ))}
          </select>

          <div
            role="group"
            aria-label="Filter by check status"
            className="inline-flex rounded-md border border-[var(--control-border)] bg-[var(--surface)] p-0.5 text-xs"
          >
            {(
              [
                { id: "FAIL", label: `Fail (${failCount})` },
                { id: "UNKNOWN", label: `Unk (${unkCount})` },
                { id: "PASS", label: "Pass" },
                { id: "ALL", label: "All" },
              ] as const
            ).map((btn) => (
              <button
                key={btn.id}
                type="button"
                onClick={() => onStatusFilterChange(btn.id)}
                aria-pressed={statusFilter === btn.id}
                className={`rounded px-2.5 py-1 font-medium tabular-nums transition-colors ${
                  statusFilter === btn.id
                    ? "bg-[var(--primary)] text-white"
                    : "text-[var(--muted)] hover:text-[var(--ink)]"
                }`}
              >
                {btn.label}
              </button>
            ))}
          </div>
        </div>

        <span className="font-mono text-[11px] text-[var(--muted)] tabular-nums">
          Showing {Math.min(60, sorted.length)} of {sorted.length}
        </span>
      </div>

      {sorted.length === 0 ? (
        <div className="px-5 py-8 text-center text-sm text-[var(--muted)]">
          No checks match the selected filter.
        </div>
      ) : (
        <ul className="divide-y divide-[var(--border)] max-h-[380px] overflow-y-auto">
          {sorted.slice(0, 60).map((chk) => {
            const active = selectedWitnessId === chk.witness_id;
            return (
              <li key={`${chk.candidate_id}-${chk.witness_id}`}>
                <button
                  type="button"
                  onClick={() => onSelectWitness(chk)}
                  className={`flex w-full items-center justify-between gap-3 px-5 py-3 text-left transition-colors ${
                    active ? "bg-[var(--primary-soft)]/70" : "hover:bg-[var(--canvas)]"
                  }`}
                >
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <CheckStatusBadge status={chk.status} />
                      <span className="font-mono text-xs font-semibold text-[var(--ink)]">
                        {chk.identity_id}
                      </span>
                      <span className="text-xs text-[var(--muted)] truncate">
                        {chk.identity_label}
                      </span>
                      <span className="rounded bg-[var(--surface-subtle)] px-1.5 py-0.5 font-mono text-[11px] text-[var(--muted)]">
                        {chk.candidate_id}
                      </span>
                    </div>
                    <div className="text-xs font-medium text-[var(--ink)] truncate">
                      {chk.invariant_title}
                    </div>
                    <div className="font-mono text-[11px] text-[var(--muted)] truncate">
                      {chk.actual}
                    </div>
                  </div>
                  <ChevronRight
                    className="h-4 w-4 shrink-0 text-[var(--muted)]"
                    aria-hidden="true"
                  />
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </CollapsibleSection>
  );
}
