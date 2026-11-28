"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  Download,
  FileJson,
  FileText,
  FlaskConical,
  RefreshCw,
} from "lucide-react";
import { CommandPalette } from "@/components/ui/CommandPalette";
import { RunStateBadge } from "@/components/ui/StatusBadge";
import { ActivityTimeline } from "@/components/workspace/ActivityTimeline";
import { ApprovalGatePanel } from "@/components/workspace/ApprovalGatePanel";
import { CandidateComparison } from "@/components/workspace/CandidateComparison";
import { EnvironmentsView } from "@/components/workspace/EnvironmentsView";
import { HypothesesPanel } from "@/components/workspace/HypothesesPanel";
import { InvestigationVerdict } from "@/components/workspace/InvestigationVerdict";
import { ReviewComposer } from "@/components/workspace/ReviewComposer";
import { RolloutComparisonCard } from "@/components/workspace/RolloutComparisonCard";
import { RunStepper } from "@/components/workspace/RunStepper";
import { type ActiveTab, SidebarNav } from "@/components/workspace/SidebarNav";
import { TopContextBar } from "@/components/workspace/TopContextBar";
import { WitnessInspector } from "@/components/workspace/WitnessInspector";
import { WitnessList } from "@/components/workspace/WitnessList";
import { ApiError, fwApi } from "@/lib/api";
import { isActiveRunState, makeIdempotencyKey } from "@/lib/format";
import type {
  CandidateEvaluation,
  CheckResult,
  CheckStatus,
  DemoCatalogResponse,
  HealthResponse,
  RunDetail,
  RunEvent,
  RunSummary,
  StrategyKind,
} from "@/lib/types";

function mergeEventsDedup(existing: RunEvent[], incoming: RunEvent[]): RunEvent[] {
  if (incoming.length === 0) return existing;
  const bySeq = new Map<number, RunEvent>();
  for (const ev of existing) bySeq.set(ev.seq, ev);
  for (const ev of incoming) bySeq.set(ev.seq, ev);
  return Array.from(bySeq.values()).sort((a, b) => a.seq - b.seq);
}

function mergeRunsDedup(runs: RunSummary[]): RunSummary[] {
  const byId = new Map<string, RunSummary>();
  for (const r of runs) {
    if (!byId.has(r.run_id)) byId.set(r.run_id, r);
  }
  return Array.from(byId.values());
}

export function FlagWitnessWorkspace() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const urlRunId = searchParams.get("run");

  const [activeTab, setActiveTab] = useState<ActiveTab>(urlRunId ? "run" : "new");
  const [composerScenarioId, setComposerScenarioId] = useState<string | undefined>(undefined);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);

  const [demo, setDemo] = useState<DemoCatalogResponse | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [loadingInitial, setLoadingInitial] = useState(true);
  const [offline, setOffline] = useState(false);

  const [activeRunId, setActiveRunId] = useState<string | null>(urlRunId);
  const [runDetail, setRunDetail] = useState<RunDetail | null>(null);
  const [runEvents, setRunEvents] = useState<RunEvent[]>([]);
  const lastSeqRef = useRef<number>(0);
  const loadedRunRef = useRef<string | null>(null);

  const [selectedCandidateId, setSelectedCandidateId] = useState<string | null>(null);
  const [selectedWitness, setSelectedWitness] = useState<CheckResult | null>(null);
  const [witnessCandidateFilter, setWitnessCandidateFilter] = useState<string>("ALL");
  const [witnessStatusFilter, setWitnessStatusFilter] = useState<"ALL" | CheckStatus>("FAIL");

  // Secondary technical sections: collapsed by default once settled, activity auto-open during active runs
  const [witnessesOpen, setWitnessesOpen] = useState(false);
  const [activityOpen, setActivityOpen] = useState(false);

  const [submittingRun, setSubmittingRun] = useState(false);
  const [mutatingTarget, setMutatingTarget] = useState(false);
  const [approvalModalSignal, setApprovalModalSignal] = useState<{
    kind: "apply" | "rollback";
    seq: number;
  } | null>(null);
  const [errorBanner, setErrorBanner] = useState<{
    code: string;
    message: string;
    requestId: string;
  } | null>(null);
  const [liveAnnouncement, setLiveAnnouncement] = useState<string>("");

  const handleError = useCallback((err: unknown) => {
    if (err instanceof ApiError) {
      setErrorBanner({ code: err.code, message: err.message, requestId: err.requestId });
      if (err.code === "BACKEND_UNREACHABLE") setOffline(true);
    } else if (err instanceof Error) {
      setErrorBanner({ code: "CLIENT_ERROR", message: err.message, requestId: "local" });
    } else {
      setErrorBanner({
        code: "UNKNOWN_ERROR",
        message: "An unexpected error occurred.",
        requestId: "local",
      });
    }
  }, []);

  const refreshMetadata = useCallback(async () => {
    try {
      const [demoData, healthData, runList] = await Promise.all([
        fwApi.getDemoCatalog(),
        fwApi.getHealth(),
        fwApi.listRuns(30),
      ]);
      setDemo(demoData);
      setHealth(healthData);
      setRuns(mergeRunsDedup(runList.runs));
      setOffline(false);
    } catch (err) {
      handleError(err);
    } finally {
      setLoadingInitial(false);
    }
  }, [handleError]);

  useEffect(() => {
    refreshMetadata();
  }, [refreshMetadata]);

  // Global keyboard shortcut: Cmd/Ctrl + K opens command palette
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const syncSidebarRunState = useCallback((detail: RunDetail) => {
    setRuns((prev) =>
      prev.map((r) =>
        r.run_id === detail.run_id
          ? {
              ...r,
              state: detail.state,
              recommended_candidate_id: detail.recommended_candidate_id,
              updated_at: detail.updated_at,
            }
          : r,
      ),
    );
  }, []);

  const loadRunFull = useCallback(
    async (runId: string) => {
      try {
        const [detail, evResp] = await Promise.all([
          fwApi.getRun(runId),
          fwApi.getRunEvents(runId, 0),
        ]);
        loadedRunRef.current = runId;
        setRunDetail(detail);
        setRunEvents(mergeEventsDedup([], evResp.events));
        lastSeqRef.current = evResp.last_seq;
        syncSidebarRunState(detail);
        setActivityOpen(isActiveRunState(detail.state));
        setSelectedCandidateId((prev) => {
          if (prev && detail.candidates.some((c) => c.candidate_id === prev && c.eligible)) {
            return prev;
          }
          return (
            detail.recommended_candidate_id ??
            detail.candidates.find((c) => c.eligible)?.candidate_id ??
            null
          );
        });
        setErrorBanner(null);
      } catch (err) {
        handleError(err);
      }
    },
    [handleError, syncSidebarRunState],
  );

  // Sync URL ?run=... changes without double-fetching already-loaded run
  useEffect(() => {
    if (urlRunId) {
      setActiveRunId(urlRunId);
      setActiveTab("run");
      if (loadedRunRef.current !== urlRunId) {
        setSelectedWitness(null);
        setWitnessesOpen(false);
        loadRunFull(urlRunId);
      }
    }
  }, [urlRunId, loadRunFull]);

  // Announce stage milestones to screen readers
  const prevStateRef = useRef<string | null>(null);
  const runState = runDetail?.state ?? null;
  const runIsActive = runState ? isActiveRunState(runState) : false;

  useEffect(() => {
    if (!activeRunId || !runState) return;
    if (prevStateRef.current !== runState) {
      setLiveAnnouncement(`Review ${activeRunId} entered stage ${runState}.`);
      prevStateRef.current = runState;
      // Collapse telemetry log automatically once investigation settles to keep results crisp
      if (!isActiveRunState(runState)) {
        setActivityOpen(false);
      }
    }
  }, [activeRunId, runState]);

  // Sequential setTimeout polling while active (zero overlapping fetches or duplicate keys)
  useEffect(() => {
    if (!activeRunId || !runIsActive) return;

    let cancelled = false;
    let timerId: number | null = null;

    const pollOnce = async () => {
      if (cancelled) return;
      try {
        const [detail, evResp] = await Promise.all([
          fwApi.getRun(activeRunId),
          fwApi.getRunEvents(activeRunId, lastSeqRef.current),
        ]);
        if (cancelled) return;

        setRunDetail(detail);
        syncSidebarRunState(detail);
        if (evResp.events.length > 0) {
          setRunEvents((prev) => mergeEventsDedup(prev, evResp.events));
          lastSeqRef.current = Math.max(lastSeqRef.current, evResp.last_seq);
        }

        if (!isActiveRunState(detail.state)) {
          setSelectedCandidateId(
            detail.recommended_candidate_id ??
              detail.candidates.find((c) => c.eligible)?.candidate_id ??
              null,
          );
          const listResp = await fwApi.listRuns(30);
          if (!cancelled) {
            setRuns(mergeRunsDedup(listResp.runs));
          }
          return;
        }
      } catch {
        // Keep polling gracefully on transient hiccups
      }

      if (!cancelled) {
        timerId = window.setTimeout(pollOnce, 1000);
      }
    };

    timerId = window.setTimeout(pollOnce, 1000);
    return () => {
      cancelled = true;
      if (timerId !== null) window.clearTimeout(timerId);
    };
  }, [activeRunId, runIsActive, syncSidebarRunState]);

  const openRun = useCallback(
    (runId: string) => {
      loadedRunRef.current = runId;
      setActiveRunId(runId);
      setActiveTab("run");
      setSelectedWitness(null);
      setWitnessesOpen(false);
      setWitnessCandidateFilter("ALL");
      setWitnessStatusFilter("FAIL");
      router.replace(`/?run=${encodeURIComponent(runId)}`, { scroll: false });
      loadRunFull(runId);
    },
    [router, loadRunFull],
  );

  const openNewReview = useCallback(
    (scenarioId?: string) => {
      setComposerScenarioId(scenarioId);
      setActiveTab("new");
      setSelectedWitness(null);
      router.replace("/", { scroll: false });
    },
    [router],
  );

  const handleStartRun = async (
    scenarioId: string,
    intent: string,
    strategy: StrategyKind,
  ) => {
    setSubmittingRun(true);
    setErrorBanner(null);
    try {
      const resp = await fwApi.createRun({ scenario_id: scenarioId, intent, strategy });
      const summary: RunSummary = {
        run_id: resp.run.run_id,
        state: resp.run.state,
        scenario_id: resp.run.scenario_id,
        scenario_title: resp.run.scenario_title,
        held_out: resp.run.held_out,
        strategy: resp.run.strategy,
        raw_intent: resp.run.raw_intent,
        target_env_name: resp.run.target_env_name,
        sandbox_env_name: resp.run.sandbox_env_name,
        runtime_model: resp.run.runtime_model,
        recommended_candidate_id: resp.run.recommended_candidate_id,
        created_at: resp.run.created_at,
        updated_at: resp.run.updated_at,
      };
      setRuns((prev) => mergeRunsDedup([summary, ...prev]));
      setActivityOpen(true);
      openRun(resp.run_id);
    } catch (err) {
      handleError(err);
    } finally {
      setSubmittingRun(false);
    }
  };

  const handleApproveAndApply = async (candidate: CandidateEvaluation) => {
    if (!runDetail || !runDetail.evidence_digest || !runDetail.baseline_digest) return;
    setMutatingTarget(true);
    setErrorBanner(null);
    try {
      const approval = await fwApi.approveApply(runDetail.run_id, {
        candidate_id: candidate.candidate_id,
        evidence_digest: runDetail.evidence_digest,
        expected_target_digest: runDetail.baseline_digest,
        approved_by: "local-reviewer",
      });
      await fwApi.applyApproved(runDetail.run_id, {
        approval_id: approval.approval_id,
        idempotency_key: makeIdempotencyKey("ui-apply"),
      });
      await Promise.all([loadRunFull(runDetail.run_id), refreshMetadata()]);
    } catch (err) {
      handleError(err);
      await loadRunFull(runDetail.run_id);
    } finally {
      setMutatingTarget(false);
    }
  };

  const handleApproveAndRollback = async () => {
    if (!runDetail || !runDetail.post_apply_digest) return;
    setMutatingTarget(true);
    setErrorBanner(null);
    try {
      const approval = await fwApi.approveRollback(runDetail.run_id, {
        expected_current_digest: runDetail.post_apply_digest,
        approved_by: "local-reviewer",
      });
      await fwApi.executeRollback(runDetail.run_id, {
        approval_id: approval.approval_id,
        idempotency_key: makeIdempotencyKey("ui-rollback"),
      });
      await Promise.all([loadRunFull(runDetail.run_id), refreshMetadata()]);
    } catch (err) {
      handleError(err);
      await loadRunFull(runDetail.run_id);
    } finally {
      setMutatingTarget(false);
    }
  };

  const handleReconcile = async () => {
    if (!runDetail) return;
    setMutatingTarget(true);
    setErrorBanner(null);
    try {
      await fwApi.reconcileRun(runDetail.run_id);
      await Promise.all([loadRunFull(runDetail.run_id), refreshMetadata()]);
    } catch (err) {
      handleError(err);
    } finally {
      setMutatingTarget(false);
    }
  };

  const handleResetDemo = async (scope: "sandbox" | "both", confirmPhrase: string) => {
    setErrorBanner(null);
    try {
      await fwApi.resetDemo({ scope, confirm_phrase: confirmPhrase });
      await refreshMetadata();
    } catch (err) {
      handleError(err);
      throw err;
    }
  };

  const handleDownloadReport = (format: "json" | "markdown") => {
    if (!activeRunId) return;
    window.open(fwApi.reportUrl(activeRunId, format), "_blank", "noopener,noreferrer");
  };

  const triggerApprovalOrScroll = () => {
    const el = document.getElementById("approval-gate");
    el?.scrollIntoView({ behavior: "smooth", block: "start" });
    if (!runDetail) return;
    if (runDetail.state === "REVIEW_READY" || runDetail.state === "APPROVED") {
      setApprovalModalSignal((prev) => ({ kind: "apply", seq: (prev?.seq ?? 0) + 1 }));
    } else if (runDetail.state === "APPLIED" || runDetail.state === "ROLLBACK_REVIEW") {
      setApprovalModalSignal((prev) => ({ kind: "rollback", seq: (prev?.seq ?? 0) + 1 }));
    }
  };

  const selectedCandidate =
    runDetail?.candidates.find((c) => c.candidate_id === selectedCandidateId) ??
    runDetail?.candidates.find((c) => c.candidate_id === runDetail.recommended_candidate_id) ??
    null;

  const firstFailingWitness =
    runDetail?.checks.find((c) => c.candidate_id === "requested" && c.status === "FAIL") ??
    runDetail?.checks.find((c) => c.status === "FAIL") ??
    null;

  const inspectCandidateWitnesses = (candidateId: string) => {
    if (!runDetail) return;
    setWitnessCandidateFilter(candidateId);
    const hasFail = runDetail.checks.some(
      (c) => c.candidate_id === candidateId && c.status === "FAIL",
    );
    setWitnessStatusFilter(hasFail ? "FAIL" : "ALL");
    setWitnessesOpen(true);
    const first =
      runDetail.checks.find((c) => c.candidate_id === candidateId && c.status === "FAIL") ??
      runDetail.checks.find((c) => c.candidate_id === candidateId);
    if (first) setSelectedWitness(first);
  };

  const latestEvent = runEvents.length > 0 ? (runEvents[runEvents.length - 1] ?? null) : null;

  return (
    <div className="min-h-screen flex bg-[var(--canvas)] text-[var(--ink)]">
      {/* Screen-reader live region for major lifecycle milestones only */}
      <div role="status" aria-live="polite" className="sr-only">
        {liveAnnouncement}
      </div>

      {/* Sticky Left Navigation Rail / Sheet */}
      <SidebarNav
        activeTab={activeTab}
        activeRunId={activeRunId}
        demo={demo}
        runs={runs}
        mobileOpen={mobileNavOpen}
        onCloseMobile={() => setMobileNavOpen(false)}
        onNewReview={() => openNewReview()}
        onSelectRun={openRun}
        onSelectEnvironments={() => {
          setActiveTab("environments");
          setSelectedWitness(null);
        }}
      />

      {/* Center Content Column + Conditional Right Witness Inspector */}
      <div className="flex min-w-0 flex-1 flex-col">
        <TopContextBar
          demo={demo}
          offline={offline}
          onOpenMobileNav={() => setMobileNavOpen(true)}
          onOpenCommandPalette={() => setPaletteOpen(true)}
          onNewReview={() => openNewReview()}
        />

        <div className="flex flex-1 min-w-0">
          <main className="mx-auto w-full max-w-[1160px] flex-1 min-w-0 px-4 py-6 sm:px-6 space-y-5">
            {/* Typed scrubbed error banner with request ID */}
            {errorBanner && (
              <div
                role="alert"
                className="rounded-[10px] border border-[var(--danger-border)] bg-[var(--danger-bg)] p-4 text-xs text-[var(--danger)]"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-start gap-2.5">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                    <div>
                      <div className="font-semibold">
                        {errorBanner.code} ·{" "}
                        <span className="font-mono">req:{errorBanner.requestId}</span>
                      </div>
                      <p className="mt-0.5">{errorBanner.message}</p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setErrorBanner(null)}
                    className="fw-btn fw-btn-ghost h-7 px-2 text-xs text-[var(--danger)]"
                  >
                    Dismiss
                  </button>
                </div>
              </div>
            )}

            {/* Initial skeleton while loading demo catalog */}
            {loadingInitial ? (
              <div className="space-y-4" aria-busy="true" aria-label="Loading workspace">
                <div className="h-8 w-72 rounded bg-[var(--border)]/60 animate-pulse" />
                <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                  <div className="h-36 rounded-[10px] bg-[var(--surface)] border border-[var(--border)] animate-pulse" />
                  <div className="h-36 rounded-[10px] bg-[var(--surface)] border border-[var(--border)] animate-pulse" />
                  <div className="h-36 rounded-[10px] bg-[var(--surface)] border border-[var(--border)] animate-pulse" />
                </div>
              </div>
            ) : activeTab === "environments" ? (
              <EnvironmentsView
                demo={demo}
                health={health}
                onRefresh={refreshMetadata}
                onResetDemo={handleResetDemo}
              />
            ) : activeTab === "new" || !runDetail ? (
              <ReviewComposer
                demo={demo}
                initialScenarioId={composerScenarioId}
                submitting={submittingRun}
                onStartRun={handleStartRun}
                onOpenEnvironments={() => setActiveTab("environments")}
              />
            ) : (
              /* Active Run Review Workspace — 10-Second Judge-First Hierarchy */
              <div className="space-y-5">
                {/* 1. Compact Results Header */}
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <RunStateBadge state={runDetail.state} />
                      <span className="font-mono text-xs text-[var(--muted)]">
                        {runDetail.run_id}
                      </span>
                      {runDetail.held_out && (
                        <span className="rounded border border-[var(--warning-border)] bg-[var(--warning-bg)] px-1.5 py-0.5 text-[10px] font-semibold text-[var(--warning)]">
                          HELD-OUT SCENARIO
                        </span>
                      )}
                      <span className="inline-flex items-center gap-1 rounded border border-[var(--border)] bg-[var(--surface)] px-1.5 py-0.5 text-[11px] text-[var(--muted)]">
                        <FlaskConical className="h-3 w-3" aria-hidden="true" />
                        <span>Synthetic</span>
                      </span>
                    </div>
                    <h1 className="mt-1.5 text-[24px] sm:text-[26px] font-semibold tracking-tight text-[var(--ink)] leading-tight">
                      {runDetail.scenario_title}
                    </h1>
                    <p className="mt-1 text-sm text-[var(--muted)]">
                      Intent:{" "}
                      <span className="text-[var(--ink)]">
                        &ldquo;{runDetail.raw_intent}&rdquo;
                      </span>
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    <button
                      type="button"
                      onClick={() => loadRunFull(runDetail.run_id)}
                      className="fw-btn fw-btn-secondary text-xs"
                    >
                      <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Refresh</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDownloadReport("json")}
                      className="fw-btn fw-btn-secondary text-xs"
                    >
                      <FileJson className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>JSON</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDownloadReport("markdown")}
                      className="fw-btn fw-btn-secondary text-xs"
                    >
                      <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                      <Download className="h-3 w-3 -ml-1" aria-hidden="true" />
                      <span>Report</span>
                    </button>
                  </div>
                </div>

                {/* 2. Prominent Investigation Verdict (10-second summary: what broke, why, AI recommendation, prevented failures & retained exposure) */}
                <InvestigationVerdict
                  run={runDetail}
                  selectedCandidate={selectedCandidate}
                  latestEvent={latestEvent}
                  firstFailingWitness={firstFailingWitness}
                  onInspectFailingWitness={() => {
                    if (firstFailingWitness) {
                      setSelectedWitness(firstFailingWitness);
                      setWitnessCandidateFilter(firstFailingWitness.candidate_id);
                      setWitnessStatusFilter("FAIL");
                    }
                  }}
                  onJumpToApproval={triggerApprovalOrScroll}
                />

                {/* 3. Lifecycle Progress Stepper */}
                <RunStepper state={runDetail.state} />

                {/* 4. Compact Visual Comparison: Requested Rollout vs Verified Alternative */}
                <RolloutComparisonCard
                  run={runDetail}
                  selectedCandidate={selectedCandidate}
                  onInspectRequestedFailures={() => inspectCandidateWitnesses("requested")}
                  onJumpToApproval={triggerApprovalOrScroll}
                />

                {/* 5. Human Approval, Live Target Verification, & Rollback Execution Gate */}
                <ApprovalGatePanel
                  run={runDetail}
                  selectedCandidate={selectedCandidate}
                  demoWritesEnabled={Boolean(demo?.demo_writes_enabled)}
                  mutating={mutatingTarget}
                  openModalSignal={approvalModalSignal}
                  onApproveAndApply={handleApproveAndApply}
                  onApproveAndRollback={handleApproveAndRollback}
                  onReconcile={handleReconcile}
                />

                {/* 6. Full Candidate Comparison Table (select alternative #2/#3 or inspect cohort bars) */}
                <CandidateComparison
                  candidates={runDetail.candidates}
                  selectedCandidateId={selectedCandidate?.candidate_id ?? null}
                  onSelectForApproval={(id) => setSelectedCandidateId(id)}
                  onInspectCandidateWitnesses={inspectCandidateWitnesses}
                />

                {/* 7. Secondary Technical Evidence (collapsed by default when settled; 1-click access) */}
                <div className="space-y-3 pt-1">
                  <div className="flex items-center justify-between px-1">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
                      Detailed technical evidence &amp; audit trail
                    </span>
                    <span className="font-mono text-[11px] text-[var(--muted)]">
                      {runDetail.checks.length} checks · {runEvents.length} events
                    </span>
                  </div>

                  <WitnessList
                    candidates={runDetail.candidates}
                    checks={runDetail.checks}
                    candidateFilter={witnessCandidateFilter}
                    statusFilter={witnessStatusFilter}
                    selectedWitnessId={selectedWitness?.witness_id ?? null}
                    open={witnessesOpen}
                    onOpenChange={setWitnessesOpen}
                    onCandidateFilterChange={setWitnessCandidateFilter}
                    onStatusFilterChange={setWitnessStatusFilter}
                    onSelectWitness={(chk) => setSelectedWitness(chk)}
                  />

                  <HypothesesPanel
                    hypotheses={runDetail.hypotheses}
                    traces={runDetail.planner_trace}
                    runtimeModel={runDetail.runtime_model}
                    usedFallback={runDetail.used_fallback}
                    defaultOpen={false}
                  />

                  <ActivityTimeline
                    events={runEvents}
                    open={activityOpen}
                    onOpenChange={setActivityOpen}
                    providerEvaluations={runDetail.metrics.provider_evaluations}
                    durationMs={runDetail.metrics.duration_ms}
                  />
                </div>
              </div>
            )}
          </main>

          {/* Right Witness Inspector Drawer / Sheet */}
          <WitnessInspector
            witness={selectedWitness}
            onClose={() => setSelectedWitness(null)}
          />
        </div>
      </div>

      {/* ⌘K Command Palette */}
      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        scenarios={demo?.scenarios ?? []}
        recentRuns={runs}
        activeRunId={activeRunId}
        onNewReview={openNewReview}
        onOpenRun={openRun}
        onOpenEnvironments={() => {
          setActiveTab("environments");
          setSelectedWitness(null);
        }}
        onDownloadReport={handleDownloadReport}
      />
    </div>
  );
}
