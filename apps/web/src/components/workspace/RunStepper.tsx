"use client";

import { AlertTriangle, CheckCircle2, Circle, Loader2, RotateCcw } from "lucide-react";
import type { RunState } from "@/lib/types";

const STAGES = [
  { id: "baseline", label: "Baseline", caption: "Parity & snapshot" },
  { id: "probe", label: "Probe", caption: "Requested change" },
  { id: "compare", label: "Compare", caption: "AI alternatives" },
  { id: "review", label: "Review", caption: "Human approval" },
  { id: "verify", label: "Verify", caption: "Target & rollback" },
] as const;

function getStageStatus(
  stageIdx: number,
  runState: RunState,
): "done" | "active" | "warning" | "pending" {
  const rankMap: Record<RunState, number> = {
    DRAFT: 0,
    BASELINING: 0,
    PROBING: 1,
    COMPARING: 2,
    REVIEW_READY: 3,
    BLOCKED: 3,
    FAILED: 2,
    APPROVED: 3,
    APPLYING: 4,
    VERIFYING: 4,
    APPLIED: 5,
    WRITE_UNKNOWN: 4,
    ROLLBACK_REVIEW: 4,
    ROLLING_BACK: 4,
    ROLLED_BACK: 5,
    ROLLBACK_FAILED: 4,
  };
  const current = rankMap[runState] ?? 0;

  if (stageIdx < current) return "done";
  if (stageIdx === current) {
    if (
      runState === "BLOCKED" ||
      runState === "FAILED" ||
      runState === "WRITE_UNKNOWN" ||
      runState === "ROLLBACK_REVIEW" ||
      runState === "ROLLBACK_FAILED"
    ) {
      return "warning";
    }
    return "active";
  }
  return "pending";
}

export function RunStepper({ state }: { state: RunState }) {
  return (
    <nav aria-label="Review lifecycle stages" className="fw-panel px-4 py-3">
      <ol className="grid grid-cols-2 gap-2.5 sm:grid-cols-5">
        {STAGES.map((stage, idx) => {
          const st = getStageStatus(idx, state);
          const isSpinning =
            st === "active" &&
            state !== "REVIEW_READY" &&
            state !== "APPROVED";
          return (
            <li
              key={stage.id}
              aria-current={st === "active" ? "step" : undefined}
              className={`flex items-center gap-2.5 rounded-md border px-2.5 py-2 min-w-0 transition-colors ${
                st === "active"
                  ? "border-[#B9CCF7] bg-[var(--primary-soft)]/70"
                  : st === "warning"
                    ? "border-[var(--warning-border)] bg-[var(--warning-bg)]/60"
                    : st === "done"
                      ? "border-transparent bg-[var(--canvas)]/70"
                      : "border-transparent"
              }`}
            >
              {st === "done" ? (
                state === "ROLLED_BACK" && idx === 4 ? (
                  <RotateCcw className="h-4 w-4 shrink-0 text-[var(--success)]" aria-hidden="true" />
                ) : (
                  <CheckCircle2
                    className="h-4 w-4 shrink-0 text-[var(--success)]"
                    aria-hidden="true"
                  />
                )
              ) : st === "warning" ? (
                <AlertTriangle
                  className="h-4 w-4 shrink-0 text-[var(--warning)]"
                  aria-hidden="true"
                />
              ) : isSpinning ? (
                <Loader2
                  className="h-4 w-4 shrink-0 animate-spin text-[var(--primary)]"
                  aria-hidden="true"
                />
              ) : st === "active" ? (
                <Circle
                  className="h-4 w-4 shrink-0 fill-[var(--primary)] text-[var(--primary)]"
                  aria-hidden="true"
                />
              ) : (
                <Circle className="h-4 w-4 shrink-0 text-[var(--border)]" aria-hidden="true" />
              )}

              <div className="min-w-0">
                <div
                  className={`truncate text-xs font-semibold ${
                    st === "active"
                      ? "text-[var(--primary)]"
                      : st === "warning"
                        ? "text-[var(--warning)]"
                        : st === "done"
                          ? "text-[var(--ink)]"
                          : "text-[var(--muted)]"
                  }`}
                >
                  {stage.label}
                </div>
                <div className="truncate text-[11px] text-[var(--muted)]">{stage.caption}</div>
              </div>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
