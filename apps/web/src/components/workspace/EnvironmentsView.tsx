"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, RefreshCw, RotateCcw, Server, Shield } from "lucide-react";
import { ModalDialog } from "@/components/ui/ModalDialog";
import { shortDigest } from "@/lib/format";
import type { DemoCatalogResponse, EnvironmentSnapshot, HealthResponse } from "@/lib/types";

interface EnvironmentsViewProps {
  demo: DemoCatalogResponse | null;
  health: HealthResponse | null;
  onRefresh: () => Promise<void>;
  onResetDemo: (scope: "sandbox" | "both", confirmPhrase: string) => Promise<void>;
}

function SnapshotCard({
  title,
  roleLabel,
  snapshot,
}: {
  title: string;
  roleLabel: string;
  snapshot?: EnvironmentSnapshot;
}) {
  return (
    <div className="fw-panel p-5 space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div>
          <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
            {roleLabel}
          </span>
          <h2 className="text-base font-semibold text-[var(--ink)] font-mono">{title}</h2>
        </div>
        <span className="rounded border border-[var(--border)] bg-[var(--canvas)] px-2 py-1 font-mono text-xs text-[var(--ink)]">
          digest: {shortDigest(snapshot?.digest)}
        </span>
      </div>

      {!snapshot ? (
        <p className="text-xs text-[var(--muted)]">Snapshot unavailable.</p>
      ) : (
        <ul className="divide-y divide-[var(--border)] border-t border-[var(--border)]">
          {snapshot.features.map((f) => (
            <li key={f.name} className="py-2 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono font-semibold text-[var(--ink)]">{f.name}</span>
                <span
                  className={`rounded px-1.5 py-0.5 font-mono text-[11px] ${
                    f.enabled
                      ? "bg-[var(--success-bg)] text-[var(--success)]"
                      : "bg-[var(--surface-subtle)] text-[var(--muted)]"
                  }`}
                >
                  default={String(f.enabled)}
                </span>
              </div>
              {f.segment_overrides.length > 0 && (
                <div className="mt-1 flex flex-wrap gap-1.5">
                  {f.segment_overrides.map((ov) => (
                    <span
                      key={`${f.name}-${ov.segment_name}`}
                      className="rounded border border-[var(--border)] bg-[var(--canvas)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--muted)]"
                    >
                      p{ov.priority} {ov.segment_name}={String(ov.enabled)}
                    </span>
                  ))}
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function EnvironmentsView({
  demo,
  health,
  onRefresh,
  onResetDemo,
}: EnvironmentsViewProps) {
  const [refreshing, setRefreshing] = useState(false);
  const [resetScope, setResetScope] = useState<"sandbox" | "both" | null>(null);
  const [phrase, setPhrase] = useState("");
  const [resetting, setResetting] = useState(false);

  const expectedPhrase = resetScope === "both" ? "RESET DEMO BASELINE" : "RESET SANDBOX";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--primary)]">
            <Server className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Allowlisted Flagsmith Environments</span>
          </div>
          <h1 className="mt-1 text-[28px] font-semibold tracking-tight text-[var(--ink)]">
            Environments &amp; safety policy
          </h1>
          <p className="mt-1 text-sm text-[var(--muted)]">
            Only two explicitly allowlisted disposable environments in project{" "}
            <strong className="font-mono text-[var(--ink)]">
              {demo?.flagsmith.project_name} (#{demo?.flagsmith.project_id})
            </strong>{" "}
            are reachable. Credentials and environment keys remain server-side.
          </p>
        </div>

        <button
          type="button"
          disabled={refreshing}
          onClick={async () => {
            setRefreshing(true);
            try {
              await onRefresh();
            } finally {
              setRefreshing(false);
            }
          }}
          className="fw-btn fw-btn-secondary text-xs"
        >
          <RefreshCw
            className={`h-4 w-4 ${refreshing ? "animate-spin" : ""}`}
            aria-hidden="true"
          />
          <span>Refresh live snapshots</span>
        </button>
      </div>

      {/* Policy & Connection summary */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div className="fw-panel p-4 text-xs space-y-1.5">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
            Provider endpoints
          </div>
          <div className="font-mono text-[var(--ink)]">
            Mgmt: {demo?.flagsmith.management_host || "—"}
          </div>
          <div className="font-mono text-[var(--ink)]">SDK: {demo?.flagsmith.sdk_host || "—"}</div>
          <div className="text-[var(--muted)]">Feature Versioning v2 enabled</div>
        </div>

        <div className="fw-panel p-4 text-xs space-y-1.5">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
            Baseline parity
          </div>
          {demo?.baseline_parity ? (
            <div className="inline-flex items-center gap-1.5 font-semibold text-[var(--success)]">
              <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
              <span>Identical digests across target &amp; sandbox</span>
            </div>
          ) : (
            <div className="inline-flex items-center gap-1.5 font-semibold text-[var(--warning)]">
              <AlertTriangle className="h-4 w-4" aria-hidden="true" />
              <span>Digests differ — reset required</span>
            </div>
          )}
          <div className="text-[var(--muted)]">
            Demo writes:{" "}
            <strong className="font-mono text-[var(--ink)]">
              {demo?.demo_writes_enabled ? "ENABLED (approval-gated)" : "DISABLED"}
            </strong>
          </div>
        </div>

        <div className="fw-panel p-4 text-xs space-y-1.5">
          <div className="inline-flex items-center gap-1 text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
            <Shield className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Execution bounds</span>
          </div>
          <div className="tabular-nums text-[var(--ink)]">
            Max identities: <strong>{health?.policy.max_identities ?? 48}</strong> · Max candidates:{" "}
            <strong>{health?.policy.max_candidates ?? 4}</strong>
          </div>
          <div className="tabular-nums text-[var(--ink)]">
            Max LLM calls: <strong>{health?.policy.max_llm_calls ?? 4}</strong> · Approval TTL:{" "}
            <strong>{health?.policy.approval_ttl_seconds ?? 300}s</strong>
          </div>
        </div>
      </div>

      {/* Target vs Sandbox snapshots */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <SnapshotCard
          title={`${demo?.flagsmith.target?.name || "fw-target"} (#${demo?.flagsmith.target?.env_numeric_id || "—"})`}
          roleLabel="Demo Target (human approval required)"
          snapshot={demo?.live_snapshots.target}
        />
        <SnapshotCard
          title={`${demo?.flagsmith.sandbox?.name || "fw-sandbox"} (#${demo?.flagsmith.sandbox?.env_numeric_id || "—"})`}
          roleLabel="Isolated Sandbox (candidate testing)"
          snapshot={demo?.live_snapshots.sandbox}
        />
      </div>

      {/* Separately confirmed demo reset controls */}
      <div className="fw-panel p-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-sm font-semibold text-[var(--ink)]">Demo baseline maintenance</h2>
          <p className="mt-0.5 text-xs text-[var(--muted)]">
            Explicitly re-seed disposable environments from{" "}
            <code className="font-mono">fixtures/seed_manifest.json</code>. Never runs automatically
            on startup.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => {
              setPhrase("");
              setResetScope("sandbox");
            }}
            className="fw-btn fw-btn-secondary text-xs"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Reset sandbox</span>
          </button>
          <button
            type="button"
            disabled={!demo?.demo_writes_enabled}
            onClick={() => {
              setPhrase("");
              setResetScope("both");
            }}
            className="fw-btn fw-btn-danger text-xs"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Reset sandbox + target</span>
          </button>
        </div>
      </div>

      <ModalDialog
        open={resetScope !== null}
        locked={resetting}
        title={
          resetScope === "both"
            ? "Confirm baseline reset (sandbox + target)"
            : "Confirm sandbox baseline reset"
        }
        description={`Type "${expectedPhrase}" below to restore seeded baseline flag states.`}
        onClose={() => setResetScope(null)}
      >
        <div className="space-y-4 text-xs">
          <div>
            <label htmlFor="fw-reset-phrase" className="block font-medium text-[var(--ink)]">
              Confirmation phrase
            </label>
            <input
              id="fw-reset-phrase"
              type="text"
              value={phrase}
              onChange={(e) => setPhrase(e.target.value)}
              placeholder={expectedPhrase}
              className="fw-input mt-1.5 w-full px-3 py-2 font-mono text-xs"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              disabled={resetting}
              onClick={() => setResetScope(null)}
              className="fw-btn fw-btn-secondary text-xs"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={resetting || phrase.trim().toUpperCase() !== expectedPhrase}
              onClick={async () => {
                if (!resetScope) return;
                setResetting(true);
                try {
                  await onResetDemo(resetScope, phrase);
                  setResetScope(null);
                } catch {
                  // Error banner already populated by workspace handler; prevent unhandled rejection
                } finally {
                  setResetting(false);
                }
              }}
              className="fw-btn fw-btn-danger text-xs"
            >
              {resetting ? "Restoring…" : "Confirm reset"}
            </button>
          </div>
        </div>
      </ModalDialog>
    </div>
  );
}
