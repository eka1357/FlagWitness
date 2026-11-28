"use client";

import { useEffect, useState } from "react";
import { Check, Code2, Copy, Terminal, X } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { CheckStatusBadge } from "@/components/ui/StatusBadge";
import type { CheckResult } from "@/lib/types";

interface WitnessInspectorProps {
  witness: CheckResult | null;
  onClose: () => void;
}

export function WitnessInspector({ witness, onClose }: WitnessInspectorProps) {
  const reduced = useReducedMotion();
  const [copiedField, setCopiedField] = useState<string | null>(null);
  const [isDesktop, setIsDesktop] = useState<boolean>(true);

  useEffect(() => {
    const mq = window.matchMedia("(min-width: 1280px)");
    const sync = () => setIsDesktop(mq.matches);
    sync();
    mq.addEventListener("change", sync);
    return () => mq.removeEventListener("change", sync);
  }, []);

  useEffect(() => {
    if (!witness) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [witness, onClose]);

  if (!witness) return null;

  const copyText = async (label: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedField(label);
      window.setTimeout(() => setCopiedField(null), 1600);
    } catch {
      // Clipboard unavailable in restricted context
    }
  };

  const content = (
    <div className="flex h-full flex-col bg-[var(--surface)] border-l border-[var(--border)]">
      {/* Header */}
      <div className="flex items-start justify-between gap-3 border-b border-[var(--border)] px-4 py-3.5">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <CheckStatusBadge status={witness.status} />
            <span className="font-mono text-xs text-[var(--muted)]">{witness.candidate_id}</span>
          </div>
          <h2 className="mt-1.5 text-sm font-semibold text-[var(--ink)] break-words">
            {witness.invariant_title}
          </h2>
          <div className="mt-1 flex items-center gap-2 text-xs text-[var(--muted)]">
            <span className="font-mono text-[var(--ink)]">{witness.witness_id}</span>
            <button
              type="button"
              onClick={() => copyText("id", witness.witness_id)}
              title="Copy witness ID"
              className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] hover:bg-[var(--surface-subtle)] text-[var(--primary)]"
            >
              {copiedField === "id" ? (
                <>
                  <Check className="h-3 w-3" aria-hidden="true" />
                  <span>Copied</span>
                </>
              ) : (
                <>
                  <Copy className="h-3 w-3" aria-hidden="true" />
                  <span>Copy ID</span>
                </>
              )}
            </button>
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close witness inspector"
          className="fw-btn fw-btn-ghost h-9 w-9 p-0 shrink-0"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>

      {/* Body */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4 text-xs">
        {/* Expected vs Actual */}
        <div className="space-y-2">
          <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
            Expected vs Actual
          </h3>
          <div className="rounded-md border border-[var(--success-border)] bg-[var(--success-bg)]/60 p-2.5">
            <div className="text-[10px] font-semibold uppercase text-[var(--success)]">Expected</div>
            <div className="mt-0.5 font-mono text-[11px] text-[var(--ink)] break-words">
              {witness.expected}
            </div>
          </div>
          <div
            className={`rounded-md border p-2.5 ${
              witness.status === "FAIL"
                ? "border-[var(--danger-border)] bg-[var(--danger-bg)]/70"
                : witness.status === "UNKNOWN"
                  ? "border-[var(--warning-border)] bg-[var(--warning-bg)]/70"
                  : "border-[var(--border)] bg-[var(--canvas)]"
            }`}
          >
            <div
              className={`text-[10px] font-semibold uppercase ${
                witness.status === "FAIL"
                  ? "text-[var(--danger)]"
                  : witness.status === "UNKNOWN"
                    ? "text-[var(--warning)]"
                    : "text-[var(--muted)]"
              }`}
            >
              Actual
            </div>
            <div className="mt-0.5 font-mono text-[11px] text-[var(--ink)] break-words">
              {witness.actual}
            </div>
            {witness.error_detail && (
              <div className="mt-1 text-[11px] text-[var(--warning)]">{witness.error_detail}</div>
            )}
          </div>
        </div>

        {/* Resolved Flagsmith flags */}
        <div>
          <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
            Resolved Flagsmith flags
          </h3>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {Object.entries(witness.resolved_flags).map(([fname, enabled]) => (
              <span
                key={fname}
                className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 font-mono text-[11px] ${
                  enabled
                    ? "border-[#B9CCF7] bg-[var(--primary-soft)] text-[var(--primary)] font-semibold"
                    : "border-[var(--border)] bg-[var(--canvas)] text-[var(--muted)]"
                }`}
              >
                <span>{fname}:</span>
                <span>{String(enabled)}</span>
              </span>
            ))}
          </div>
        </div>

        {/* Synthetic identity & traits */}
        <div>
          <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
            Synthetic identity &amp; traits
          </h3>
          <div className="mt-1.5 rounded-md border border-[var(--border)] bg-[var(--canvas)] p-2.5">
            <div className="font-mono font-semibold text-[var(--ink)]">
              {witness.identity_id}{" "}
              <span className="font-sans font-normal text-[var(--muted)]">
                — {witness.identity_label}
              </span>
            </div>
            <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1">
              {Object.entries(witness.traits).map(([k, v]) => (
                <div key={k} className="min-w-0">
                  <dt className="text-[10px] text-[var(--muted)]">{k}</dt>
                  <dd className="font-mono text-[11px] text-[var(--ink)] truncate">{String(v)}</dd>
                </div>
              ))}
            </dl>
          </div>
        </div>

        {/* Source code excerpt (inert text) */}
        <div>
          <div className="flex items-center justify-between">
            <h3 className="inline-flex items-center gap-1 text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
              <Code2 className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Code reference</span>
            </h3>
            <span className="font-mono text-[11px] text-[var(--ink)]">{witness.code_ref}</span>
          </div>
          {witness.code_excerpt && (
            <pre
              tabIndex={0}
              aria-label="Source code excerpt"
              className="mt-1.5 overflow-x-auto rounded-md border border-[var(--border)] bg-[var(--canvas)] p-2.5 font-mono text-[11px] leading-relaxed text-[var(--ink)]"
            >
              {witness.code_excerpt}
            </pre>
          )}
        </div>

        {/* Deterministic replay command */}
        <div>
          <div className="flex items-center justify-between">
            <h3 className="inline-flex items-center gap-1 text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
              <Terminal className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Local replay command</span>
            </h3>
            <button
              type="button"
              onClick={() => copyText("cmd", witness.replay_command)}
              className="inline-flex items-center gap-1 text-[11px] font-medium text-[var(--primary)] hover:underline"
            >
              {copiedField === "cmd" ? (
                <>
                  <Check className="h-3 w-3" aria-hidden="true" />
                  <span>Copied</span>
                </>
              ) : (
                <>
                  <Copy className="h-3 w-3" aria-hidden="true" />
                  <span>Copy command</span>
                </>
              )}
            </button>
          </div>
          <pre
            tabIndex={0}
            aria-label="Local replay command"
            className="mt-1.5 overflow-x-auto rounded-md border border-[var(--border)] bg-[#142033] p-2.5 font-mono text-[11px] text-[#F6F7FA]"
          >
            {witness.replay_command}
          </pre>
        </div>
      </div>
    </div>
  );

  if (isDesktop) {
    return (
      <motion.aside
        aria-label="Witness evidence inspector"
        initial={reduced ? false : { opacity: 0, x: 12 }}
        animate={{ opacity: 1, x: 0 }}
        transition={{ duration: 0.2 }}
        className="w-[360px] shrink-0 sticky top-[57px] h-[calc(100vh-57px)]"
      >
        {content}
      </motion.aside>
    );
  }

  return (
    <div
      className="fixed inset-0 z-40 flex justify-end bg-[#142033]/35"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <aside
        role="dialog"
        aria-modal="true"
        aria-label="Witness evidence inspector"
        className="h-full w-full max-w-[400px] shadow-xl"
      >
        {content}
      </aside>
    </div>
  );
}
