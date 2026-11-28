"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Lock,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
} from "lucide-react";
import { ModalDialog } from "@/components/ui/ModalDialog";
import { formatOperation, shortDigest } from "@/lib/format";
import type { CandidateEvaluation, RunDetail } from "@/lib/types";

interface ApprovalGatePanelProps {
  run: RunDetail;
  selectedCandidate: CandidateEvaluation | null;
  demoWritesEnabled: boolean;
  mutating: boolean;
  openModalSignal?: { kind: "apply" | "rollback"; seq: number } | null;
  onApproveAndApply: (candidate: CandidateEvaluation) => Promise<void>;
  onApproveAndRollback: () => Promise<void>;
  onReconcile: () => Promise<void>;
}

export function ApprovalGatePanel({
  run,
  selectedCandidate,
  demoWritesEnabled,
  mutating,
  openModalSignal,
  onApproveAndApply,
  onApproveAndRollback,
  onReconcile,
}: ApprovalGatePanelProps) {
  const [applyModalOpen, setApplyModalOpen] = useState(false);
  const [rollbackModalOpen, setRollbackModalOpen] = useState(false);
  const [confirmAck, setConfirmAck] = useState(false);

  const canOpenApply =
    (run.state === "REVIEW_READY" || run.state === "APPROVED") &&
    Boolean(selectedCandidate?.eligible) &&
    Boolean(run.evidence_digest) &&
    Boolean(run.baseline_digest) &&
    demoWritesEnabled &&
    !mutating;

  const canOpenRollback =
    (run.state === "APPLIED" || run.state === "ROLLBACK_REVIEW") &&
    Boolean(run.post_apply_digest) &&
    demoWritesEnabled &&
    !mutating;

  const lastSignalSeqRef = useRef<number>(0);

  useEffect(() => {
    if (!openModalSignal || openModalSignal.seq === lastSignalSeqRef.current) return;
    lastSignalSeqRef.current = openModalSignal.seq;
    if (openModalSignal.kind === "apply" && canOpenApply) {
      setConfirmAck(false);
      setApplyModalOpen(true);
    } else if (openModalSignal.kind === "rollback" && canOpenRollback) {
      setConfirmAck(false);
      setRollbackModalOpen(true);
    }
  }, [openModalSignal, canOpenApply, canOpenRollback]);

  let applyDisabledReason: string | null = null;
  if (run.state === "APPLIED") {
    applyDisabledReason = "Change is applied and verified live on demo target.";
  } else if (run.state === "ROLLED_BACK") {
    applyDisabledReason = "Run was rolled back and verified against exact baseline digest.";
  } else if (run.state === "WRITE_UNKNOWN") {
    applyDisabledReason = "Previous write outcome is unknown; reconcile live target first.";
  } else if (run.state !== "REVIEW_READY" && run.state !== "APPROVED") {
    applyDisabledReason = `Run is currently ${run.state}; complete sandbox review required first.`;
  } else if (!selectedCandidate || !selectedCandidate.eligible) {
    applyDisabledReason = "Select an eligible candidate with zero invariant failures.";
  } else if (!demoWritesEnabled) {
    applyDisabledReason =
      "Target mutations are disabled (FLAGWITNESS_ENABLE_DEMO_WRITES=false in local .env).";
  }

  const appliedApproval = [...run.approvals]
    .reverse()
    .find((a) => a.kind === "apply" && a.used_at !== null);
  const rollbackApproval = [...run.approvals]
    .reverse()
    .find((a) => a.kind === "rollback" && a.used_at !== null);

  const postApplyPass = run.post_apply_checks.filter((c) => c.status === "PASS").length;
  const postRollbackPass = run.post_rollback_checks.filter((c) => c.status === "PASS").length;

  const step1Done = Boolean(selectedCandidate?.eligible && run.evidence_digest);
  const step2Done = Boolean(appliedApproval);
  const step3Done = run.state === "APPLIED" || run.state === "ROLLED_BACK";
  const step4Done = run.state === "ROLLED_BACK";

  return (
    <section
      id="approval-gate"
      aria-labelledby="heading-approval"
      className="fw-panel overflow-hidden scroll-mt-20"
    >
      {/* Header bar with clear primary CTA */}
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--border)] bg-[var(--canvas)]/60 px-5 py-4">
        <div>
          <div className="flex items-center gap-2">
            <Lock className="h-4 w-4 text-[var(--primary)]" aria-hidden="true" />
            <h2 id="heading-approval" className="text-sm font-semibold text-[var(--ink)]">
              Human approval &amp; rollback execution gate
            </h2>
          </div>
          <p className="mt-1 text-xs text-[var(--muted)]">
            Single-use expiring approval bound to exact Flagsmith diff, evidence digest, and live
            target snapshot for{" "}
            <strong className="font-mono text-[var(--ink)]">
              {run.target_env_name} (#{run.target_env_numeric_id})
            </strong>
            .
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {run.state === "WRITE_UNKNOWN" && (
            <button
              type="button"
              disabled={mutating}
              onClick={onReconcile}
              className="fw-btn fw-btn-secondary text-xs"
            >
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
              <span>{mutating ? "Reconciling…" : "Reconcile live target"}</span>
            </button>
          )}

          {(run.state === "APPLIED" || run.state === "ROLLBACK_REVIEW") && (
            <button
              type="button"
              disabled={!canOpenRollback}
              onClick={() => {
                setConfirmAck(false);
                setRollbackModalOpen(true);
              }}
              className="fw-btn fw-btn-danger text-xs"
            >
              <RotateCcw className="h-4 w-4" aria-hidden="true" />
              <span>Review &amp; approve rollback</span>
            </button>
          )}

          {(run.state === "REVIEW_READY" ||
            run.state === "APPROVED" ||
            run.state === "BLOCKED") && (
            <button
              type="button"
              disabled={!canOpenApply}
              onClick={() => {
                setConfirmAck(false);
                setApplyModalOpen(true);
              }}
              className="fw-btn fw-btn-primary text-xs"
            >
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              <span>Review &amp; approve change</span>
            </button>
          )}
        </div>
      </div>

      <div className="p-5 space-y-4">
        {/* 4-step visual custody chain */}
        <ol
          aria-label="Approval and rollback custody workflow"
          className="grid grid-cols-2 gap-2 lg:grid-cols-4 text-xs"
        >
          {[
            {
              num: "1",
              title: "Exact diff locked",
              detail: selectedCandidate ? `${selectedCandidate.operations_count} Flagsmith op(s)` : "Pending",
              done: step1Done,
              active: !step1Done,
            },
            {
              num: "2",
              title: "Human approval",
              detail: appliedApproval ? appliedApproval.approval_id : "Awaiting reviewer",
              done: step2Done,
              active: step1Done && !step2Done && run.state === "REVIEW_READY",
            },
            {
              num: "3",
              title: `Live ${run.target_env_name} check`,
              detail:
                run.post_apply_checks.length > 0
                  ? `${postApplyPass}/${run.post_apply_checks.length} passed`
                  : "Post-apply readback",
              done: step3Done,
              active: run.state === "APPLYING" || run.state === "VERIFYING",
            },
            {
              num: "4",
              title: "Inverse rollback",
              detail: step4Done
                ? rollbackApproval?.approval_id || "Baseline restored"
                : "Precomputed & ready",
              done: step4Done,
              active: run.state === "APPLIED" || run.state === "ROLLBACK_REVIEW",
            },
          ].map((step) => (
            <li
              key={step.num}
              className={`rounded-md border px-3 py-2 ${
                step.done
                  ? "border-[var(--success-border)] bg-[var(--success-bg)]/45"
                  : step.active
                    ? "border-[#B9CCF7] bg-[var(--primary-soft)]/50"
                    : "border-[var(--border)] bg-[var(--canvas)]"
              }`}
            >
              <div className="flex items-center gap-1.5 font-semibold text-[var(--ink)]">
                <span
                  className={`inline-flex h-4 w-4 items-center justify-center rounded-full font-mono text-[10px] ${
                    step.done
                      ? "bg-[var(--success)] text-white"
                      : step.active
                        ? "bg-[var(--primary)] text-white"
                        : "bg-[var(--border)] text-[var(--muted)]"
                  }`}
                >
                  {step.done ? "✓" : step.num}
                </span>
                <span className="truncate">{step.title}</span>
              </div>
              <div className="mt-0.5 truncate pl-5 font-mono text-[11px] text-[var(--muted)]">
                {step.detail}
              </div>
            </li>
          ))}
        </ol>

        {/* Explicit disabled/blocking notice outside tooltips */}
        {applyDisabledReason && run.state !== "APPLIED" && run.state !== "ROLLED_BACK" && (
          <div className="rounded-md border border-[var(--warning-border)] bg-[var(--warning-bg)] px-3.5 py-2.5 text-xs text-[var(--warning)]">
            <strong>Gate status:</strong> {applyDisabledReason}
          </div>
        )}

        {/* Post-apply verification banner */}
        {run.state === "APPLIED" && (
          <div className="rounded-md border border-[var(--success-border)] bg-[var(--success-bg)] p-3.5 text-xs text-[var(--success)] space-y-1">
            <div className="flex items-center gap-1.5 font-semibold">
              <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
              <span>
                Applied &amp; verified on {run.target_env_name}: {postApplyPass}/
                {run.post_apply_checks.length} live checks passed
              </span>
            </div>
            <div className="font-mono text-[11px]">
              post_apply_digest={shortDigest(run.post_apply_digest)} · approval=
              {appliedApproval?.approval_id || "—"}
            </div>
          </div>
        )}

        {/* Post-rollback verification banner */}
        {run.state === "ROLLED_BACK" && (
          <div className="rounded-md border border-[var(--success-border)] bg-[var(--success-bg)] p-3.5 text-xs text-[var(--success)] space-y-1">
            <div className="flex items-center gap-1.5 font-semibold">
              <RotateCcw className="h-4 w-4" aria-hidden="true" />
              <span>
                Rollback verified on {run.target_env_name}: exact baseline digest restored &amp;{" "}
                {postRollbackPass}/{run.post_rollback_checks.length} live checks passed
              </span>
            </div>
            <div className="font-mono text-[11px]">
              restored_digest={shortDigest(run.baseline_digest)}
            </div>
          </div>
        )}

        {/* Diff + Inverse Rollback Plan preview */}
        {selectedCandidate && selectedCandidate.operations.length > 0 && (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded-md border border-[var(--border)] bg-[var(--canvas)] p-3.5 space-y-2">
              <div className="flex items-center justify-between gap-2 text-xs">
                <span className="font-semibold text-[var(--ink)] truncate">
                  Apply diff · {selectedCandidate.title}
                </span>
                <span className="font-mono text-[11px] text-[var(--muted)] shrink-0">
                  {shortDigest(selectedCandidate.operations_digest)}
                </span>
              </div>
              <ul className="space-y-1">
                {selectedCandidate.operations.map((op, i) => (
                  <li
                    key={`diff-${i}`}
                    className="rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 font-mono text-[11px] text-[var(--ink)]"
                  >
                    + {formatOperation(op)}
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-md border border-[var(--border)] bg-[var(--canvas)] p-3.5 space-y-2">
              <div className="flex items-center justify-between gap-2 text-xs">
                <span className="font-semibold text-[var(--ink)]">
                  Prepared inverse rollback plan
                </span>
                <span className="font-mono text-[11px] text-[var(--muted)] shrink-0">
                  restores {shortDigest(run.baseline_digest)}
                </span>
              </div>
              <ul className="space-y-1">
                {selectedCandidate.inverse_operations.map((op, i) => (
                  <li
                    key={`inv-${i}`}
                    className="rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 font-mono text-[11px] text-[var(--muted)]"
                  >
                    ↺ {formatOperation(op)}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}

        {/* Digests & synthetic coverage reminder */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border)] pt-3 text-[11px] text-[var(--muted)]">
          <div className="flex flex-wrap gap-3 font-mono">
            <span>baseline={shortDigest(run.baseline_digest)}</span>
            <span>evidence={shortDigest(run.evidence_digest)}</span>
            <span>manifest={shortDigest(run.fixture_manifest_hash)}</span>
          </div>
          <span>Synthetic fixture verification only; not a production-wide guarantee.</span>
        </div>
      </div>

      {/* Explicit Apply Confirmation Dialog */}
      <ModalDialog
        open={applyModalOpen}
        locked={mutating}
        title={`Approve & apply to ${run.target_env_name}`}
        description="This issues a single-use expiring approval bound to the exact diff and state digests below, applies to the disposable demo target, and runs live Flagsmith verification."
        onClose={() => setApplyModalOpen(false)}
      >
        {selectedCandidate && (
          <div className="space-y-4 text-xs">
            <div className="rounded-md border border-[var(--border)] bg-[var(--canvas)] p-3 space-y-1.5">
              <div className="flex justify-between gap-3">
                <span className="text-[var(--muted)]">Target environment</span>
                <span className="font-mono font-semibold text-[var(--ink)]">
                  {run.target_env_name} (#{run.target_env_numeric_id})
                </span>
              </div>
              <div className="flex justify-between gap-3">
                <span className="text-[var(--muted)]">Candidate</span>
                <span className="font-semibold text-[var(--ink)] text-right">
                  {selectedCandidate.title}
                </span>
              </div>
              <div className="flex justify-between gap-3">
                <span className="text-[var(--muted)]">Verified checks / exposure</span>
                <span className="font-mono text-[var(--success)]">
                  {selectedCandidate.passed_checks}/{selectedCandidate.declared_checks} pass ·{" "}
                  {selectedCandidate.intended_exposed_count}/
                  {selectedCandidate.eligible_identities_count} exposed
                </span>
              </div>
              <div className="flex justify-between gap-3">
                <span className="text-[var(--muted)]">Expected target digest</span>
                <span className="font-mono text-[var(--ink)]">
                  {shortDigest(run.baseline_digest, 16)}
                </span>
              </div>
              <div className="flex justify-between gap-3">
                <span className="text-[var(--muted)]">Evidence digest</span>
                <span className="font-mono text-[var(--ink)]">
                  {shortDigest(run.evidence_digest, 16)}
                </span>
              </div>
            </div>

            <div>
              <div className="font-semibold text-[var(--ink)]">Operations to apply:</div>
              <ul className="mt-1.5 space-y-1">
                {selectedCandidate.operations.map((op, i) => (
                  <li
                    key={`dlg-op-${i}`}
                    className="rounded border border-[var(--border)] bg-[var(--surface-subtle)] px-2.5 py-1.5 font-mono text-[11px] text-[var(--ink)]"
                  >
                    {formatOperation(op)}
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-md border border-[var(--warning-border)] bg-[var(--warning-bg)] p-2.5 text-[var(--warning)]">
              <div className="flex items-start gap-2">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>
                  Evidence covers {selectedCandidate.total_identities} synthetic fixture identities
                  only. Target will be re-checked for drift before mutation.
                </span>
              </div>
            </div>

            <label className="flex items-start gap-2.5 rounded-md border border-[var(--control-border)] p-2.5 cursor-pointer">
              <input
                type="checkbox"
                checked={confirmAck}
                onChange={(e) => setConfirmAck(e.target.checked)}
                className="mt-0.5 h-4 w-4 accent-[var(--primary)]"
              />
              <span className="text-[var(--ink)]">
                I have reviewed the exact Flagsmith diff and rollback plan and authorize this
                single-use change on disposable demo target{" "}
                <strong className="font-mono">{run.target_env_name}</strong>.
              </span>
            </label>

            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                type="button"
                disabled={mutating}
                onClick={() => setApplyModalOpen(false)}
                className="fw-btn fw-btn-secondary text-xs"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={!confirmAck || mutating}
                onClick={async () => {
                  await onApproveAndApply(selectedCandidate);
                  setApplyModalOpen(false);
                }}
                className="fw-btn fw-btn-primary text-xs"
              >
                {mutating
                  ? `Applying & verifying on ${run.target_env_name}…`
                  : `Confirm & apply to ${run.target_env_name}`}
              </button>
            </div>
          </div>
        )}
      </ModalDialog>

      {/* Explicit Rollback Confirmation Dialog */}
      <ModalDialog
        open={rollbackModalOpen}
        locked={mutating}
        title={`Approve & rollback ${run.target_env_name}`}
        description="Applies exact inverse operations only if live target still matches the post-apply digest, then verifies baseline restoration."
        onClose={() => setRollbackModalOpen(false)}
      >
        <div className="space-y-4 text-xs">
          <div className="rounded-md border border-[var(--border)] bg-[var(--canvas)] p-3 space-y-1.5">
            <div className="flex justify-between gap-3">
              <span className="text-[var(--muted)]">Target environment</span>
              <span className="font-mono font-semibold text-[var(--ink)]">
                {run.target_env_name} (#{run.target_env_numeric_id})
              </span>
            </div>
            <div className="flex justify-between gap-3">
              <span className="text-[var(--muted)]">Expected current digest</span>
              <span className="font-mono text-[var(--ink)]">
                {shortDigest(run.post_apply_digest, 16)}
              </span>
            </div>
            <div className="flex justify-between gap-3">
              <span className="text-[var(--muted)]">Baseline digest to restore</span>
              <span className="font-mono text-[var(--success)]">
                {shortDigest(run.baseline_digest, 16)}
              </span>
            </div>
          </div>

          {appliedApproval && (
            <div>
              <div className="font-semibold text-[var(--ink)]">Inverse operations:</div>
              <ul className="mt-1.5 space-y-1">
                {appliedApproval.inverse_operations.map((op, i) => (
                  <li
                    key={`rb-op-${i}`}
                    className="rounded border border-[var(--border)] bg-[var(--surface-subtle)] px-2.5 py-1.5 font-mono text-[11px] text-[var(--ink)]"
                  >
                    ↺ {formatOperation(op)}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <label className="flex items-start gap-2.5 rounded-md border border-[var(--control-border)] p-2.5 cursor-pointer">
            <input
              type="checkbox"
              checked={confirmAck}
              onChange={(e) => setConfirmAck(e.target.checked)}
              className="mt-0.5 h-4 w-4 accent-[var(--danger)]"
            />
            <span className="text-[var(--ink)]">
              I authorize restoring{" "}
              <strong className="font-mono">{run.target_env_name}</strong> to its prior verified
              baseline snapshot.
            </span>
          </label>

          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              disabled={mutating}
              onClick={() => setRollbackModalOpen(false)}
              className="fw-btn fw-btn-secondary text-xs"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={!confirmAck || mutating}
              onClick={async () => {
                await onApproveAndRollback();
                setRollbackModalOpen(false);
              }}
              className="fw-btn fw-btn-danger text-xs"
            >
              {mutating
                ? `Rolling back ${run.target_env_name}…`
                : `Confirm rollback on ${run.target_env_name}`}
            </button>
          </div>
        </div>
      </ModalDialog>
    </section>
  );
}
