"use client";

import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  HelpCircle,
  Loader2,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import type { CheckStatus, RunState } from "@/lib/types";

export function CheckStatusBadge({ status }: { status: CheckStatus }) {
  if (status === "PASS") {
    return (
      <span className="inline-flex items-center gap-1 rounded-md border border-[var(--success-border)] bg-[var(--success-bg)] px-2 py-0.5 text-xs font-medium text-[var(--success)]">
        <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>PASS</span>
      </span>
    );
  }
  if (status === "FAIL") {
    return (
      <span className="inline-flex items-center gap-1 rounded-md border border-[var(--danger-border)] bg-[var(--danger-bg)] px-2 py-0.5 text-xs font-medium text-[var(--danger)]">
        <XCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>FAIL</span>
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-md border border-[var(--warning-border)] bg-[var(--warning-bg)] px-2 py-0.5 text-xs font-medium text-[var(--warning)]">
      <HelpCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>UNKNOWN</span>
    </span>
  );
}

export function RunStateBadge({ state }: { state: RunState }) {
  switch (state) {
    case "REVIEW_READY":
      return (
        <span className="inline-flex items-center gap-1.5 rounded-md border border-[#B9CCF7] bg-[var(--primary-soft)] px-2.5 py-0.5 text-xs font-semibold text-[var(--primary)]">
          <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>Review ready</span>
        </span>
      );
    case "APPROVED":
      return (
        <span className="inline-flex items-center gap-1.5 rounded-md border border-[#B9CCF7] bg-[var(--primary-soft)] px-2.5 py-0.5 text-xs font-semibold text-[var(--primary)]">
          <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>Approved</span>
        </span>
      );
    case "APPLIED":
      return (
        <span className="inline-flex items-center gap-1.5 rounded-md border border-[var(--success-border)] bg-[var(--success-bg)] px-2.5 py-0.5 text-xs font-semibold text-[var(--success)]">
          <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>Applied &amp; verified</span>
        </span>
      );
    case "ROLLED_BACK":
      return (
        <span className="inline-flex items-center gap-1.5 rounded-md border border-[var(--success-border)] bg-[var(--success-bg)] px-2.5 py-0.5 text-xs font-semibold text-[var(--success)]">
          <RotateCcw className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>Rolled back</span>
        </span>
      );
    case "BLOCKED":
    case "ROLLBACK_REVIEW":
    case "WRITE_UNKNOWN":
      return (
        <span className="inline-flex items-center gap-1.5 rounded-md border border-[var(--warning-border)] bg-[var(--warning-bg)] px-2.5 py-0.5 text-xs font-semibold text-[var(--warning)]">
          <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>
            {state === "WRITE_UNKNOWN"
              ? "Write unknown"
              : state === "ROLLBACK_REVIEW"
                ? "Rollback review"
                : "Blocked"}
          </span>
        </span>
      );
    case "FAILED":
    case "ROLLBACK_FAILED":
      return (
        <span className="inline-flex items-center gap-1.5 rounded-md border border-[var(--danger-border)] bg-[var(--danger-bg)] px-2.5 py-0.5 text-xs font-semibold text-[var(--danger)]">
          <ShieldAlert className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>{state === "ROLLBACK_FAILED" ? "Rollback failed" : "Failed"}</span>
        </span>
      );
    case "DRAFT":
      return (
        <span className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface-subtle)] px-2.5 py-0.5 text-xs font-medium text-[var(--muted)]">
          <Clock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>Queued</span>
        </span>
      );
    default:
      return (
        <span className="inline-flex items-center gap-1.5 rounded-md border border-[#B9CCF7] bg-[var(--primary-soft)] px-2.5 py-0.5 text-xs font-semibold text-[var(--primary)]">
          <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" aria-hidden="true" />
          <span>{state.replace("_", " ").toLowerCase()}</span>
        </span>
      );
  }
}
