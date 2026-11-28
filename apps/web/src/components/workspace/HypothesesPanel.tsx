"use client";

import { AlertTriangle, Cpu, Sparkles } from "lucide-react";
import { CollapsibleSection } from "@/components/ui/CollapsibleSection";
import { formatDuration } from "@/lib/format";
import type { Hypothesis, PlannerTraceEntry } from "@/lib/types";

interface HypothesesPanelProps {
  hypotheses: Hypothesis[];
  traces: PlannerTraceEntry[];
  runtimeModel: string;
  usedFallback: boolean;
  defaultOpen?: boolean;
}

export function HypothesesPanel({
  hypotheses,
  traces,
  runtimeModel,
  usedFallback,
  defaultOpen = false,
}: HypothesesPanelProps) {
  if (hypotheses.length === 0 && traces.length === 0) {
    return null;
  }

  const totalTokens = traces.reduce((acc, t) => acc + (t.total_tokens ?? 0), 0);

  return (
    <CollapsibleSection
      title="AI root-cause hypotheses & planner audit trace"
      subtitle={`${hypotheses.length} structured hypothesis${hypotheses.length === 1 ? "" : "es"} · ${traces.length} redacted model call${traces.length === 1 ? "" : "s"}`}
      icon={<Sparkles className="h-4 w-4 text-[var(--primary)]" aria-hidden="true" />}
      defaultOpen={defaultOpen}
      badge={
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="rounded border border-[var(--border)] bg-[var(--canvas)] px-2 py-0.5 font-mono text-[11px] text-[var(--muted)]">
            {runtimeModel}
            {totalTokens > 0 ? ` · ${totalTokens.toLocaleString()} tok` : ""}
          </span>
          {usedFallback && (
            <span className="inline-flex items-center gap-1 rounded border border-[var(--warning-border)] bg-[var(--warning-bg)] px-2 py-0.5 text-[11px] font-medium text-[var(--warning)]">
              <AlertTriangle className="h-3 w-3" aria-hidden="true" />
              <span>Fallback used</span>
            </span>
          )}
        </div>
      }
    >
      <div className="p-5 space-y-4">
        {hypotheses.length > 0 && (
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            {hypotheses.map((hyp) => (
              <div
                key={hyp.hypothesis_id}
                className="rounded-lg border border-[var(--border)] bg-[var(--canvas)] p-3.5 space-y-2"
              >
                <div className="flex flex-wrap items-center gap-1.5">
                  {hyp.flag_names.map((flag) => (
                    <span
                      key={flag}
                      className="rounded border border-[#B9CCF7] bg-[var(--primary-soft)] px-2 py-0.5 font-mono text-[11px] font-semibold text-[var(--primary)]"
                    >
                      {flag}
                    </span>
                  ))}
                  <span className="font-mono text-[11px] text-[var(--muted)]">
                    when {hyp.cohort_predicate}
                  </span>
                </div>
                <p className="text-xs leading-relaxed text-[var(--ink)]">{hyp.reason}</p>
                <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-[var(--muted)]">
                  <span>Invariants:</span>
                  {hyp.invariant_ids.map((inv) => (
                    <code
                      key={inv}
                      className="rounded bg-[var(--surface)] px-1.5 py-0.5 border border-[var(--border)] text-[var(--ink)]"
                    >
                      {inv}
                    </code>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}

        {traces.length > 0 && (
          <div className="space-y-2 border-t border-[var(--border)] pt-3.5">
            <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--muted)]">
              <Cpu className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Redacted planner audit trace ({traces.length})</span>
            </div>
            <ul className="space-y-2">
              {traces.map((t, idx) => (
                <li
                  key={`${t.step}-${idx}`}
                  className="rounded-md border border-[var(--border)] bg-[var(--canvas)] p-3 text-xs space-y-1"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-[var(--ink)]">
                      {t.step} · {t.model}
                    </span>
                    <span className="font-mono text-[11px] tabular-nums text-[var(--muted)]">
                      status={t.status} · accepted={t.accepted_count} · {formatDuration(t.latency_ms)}
                      {t.total_tokens !== null ? ` · ${t.total_tokens} tok` : ""}
                    </span>
                  </div>
                  <p className="text-[var(--muted)]">{t.prompt_summary}</p>
                  {t.rejected_reasons.length > 0 && (
                    <div className="rounded border border-[var(--warning-border)] bg-[var(--warning-bg)] px-2.5 py-1.5 text-[11px] text-[var(--warning)]">
                      <strong>Policy rejected:</strong> {t.rejected_reasons.join(" | ")}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </CollapsibleSection>
  );
}
