"use client";

import { History, PlusCircle, Server, X } from "lucide-react";
import { FlagWitnessLogo } from "@/components/ui/Logo";
import { RunStateBadge } from "@/components/ui/StatusBadge";
import { formatLocalDateTime } from "@/lib/format";
import type { DemoCatalogResponse, RunSummary } from "@/lib/types";

export type ActiveTab = "new" | "run" | "environments";

interface SidebarNavProps {
  activeTab: ActiveTab;
  activeRunId: string | null;
  demo: DemoCatalogResponse | null;
  runs: RunSummary[];
  mobileOpen: boolean;
  onCloseMobile: () => void;
  onNewReview: () => void;
  onSelectRun: (runId: string) => void;
  onSelectEnvironments: () => void;
}

export function SidebarNav({
  activeTab,
  activeRunId,
  demo,
  runs,
  mobileOpen,
  onCloseMobile,
  onNewReview,
  onSelectRun,
  onSelectEnvironments,
}: SidebarNavProps) {
  const navContent = (
    <div className="flex h-full flex-col bg-[var(--surface)] border-r border-[var(--border)]">
      {/* Brand header */}
      <div className="flex items-center justify-between border-b border-[var(--border)] px-4 py-3.5 shrink-0">
        <div className="flex items-center gap-2.5">
          <FlagWitnessLogo size={26} />
          <div>
            <div className="text-sm font-semibold tracking-tight text-[var(--ink)]">
              FlagWitness
            </div>
            <div className="text-[11px] text-[var(--muted)]">Prove it before you flip it</div>
          </div>
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation menu"
          className="fw-btn fw-btn-ghost h-9 w-9 p-0 xl:hidden"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>

      {/* Primary actions */}
      <nav aria-label="Workspace navigation" className="p-3 space-y-1 shrink-0">
        <button
          type="button"
          onClick={() => {
            onNewReview();
            onCloseMobile();
          }}
          className={`flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors fw-touch-target ${
            activeTab === "new"
              ? "bg-[var(--primary-soft)] text-[var(--primary)]"
              : "text-[var(--ink)] hover:bg-[var(--surface-subtle)]"
          }`}
        >
          <PlusCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>New review</span>
        </button>

        <button
          type="button"
          onClick={() => {
            onSelectEnvironments();
            onCloseMobile();
          }}
          className={`flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors fw-touch-target ${
            activeTab === "environments"
              ? "bg-[var(--primary-soft)] text-[var(--primary)]"
              : "text-[var(--ink)] hover:bg-[var(--surface-subtle)]"
          }`}
        >
          <Server className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>Environments &amp; policy</span>
        </button>
      </nav>

      {/* Recent Runs History (independent scroll inside sticky rail) */}
      <div className="flex-1 min-h-0 overflow-y-auto border-t border-[var(--border)] px-3 py-3">
        <div className="mb-2 flex items-center justify-between px-1.5">
          <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
            <History className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Review history</span>
          </span>
          <span className="font-mono text-[11px] tabular-nums text-[var(--muted)]">
            {runs.length}
          </span>
        </div>

        {runs.length === 0 ? (
          <p className="px-2 py-4 text-xs text-[var(--muted)]">
            No reviews yet. Start a review to probe Flagsmith sandbox configurations.
          </p>
        ) : (
          <ul className="space-y-1">
            {runs.map((run) => {
              const selected = activeTab === "run" && activeRunId === run.run_id;
              return (
                <li key={run.run_id}>
                  <button
                    type="button"
                    onClick={() => {
                      onSelectRun(run.run_id);
                      onCloseMobile();
                    }}
                    className={`w-full rounded-md border px-2.5 py-2 text-left transition-colors ${
                      selected
                        ? "border-[#B9CCF7] bg-[var(--primary-soft)]"
                        : "border-transparent hover:bg-[var(--surface-subtle)]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-1.5">
                      <span className="truncate text-xs font-semibold text-[var(--ink)]">
                        {run.scenario_title}
                      </span>
                    </div>
                    <div className="mt-1 flex items-center justify-between gap-1">
                      <RunStateBadge state={run.state} />
                      <span className="font-mono text-[10px] text-[var(--muted)]">
                        {formatLocalDateTime(run.created_at)}
                      </span>
                    </div>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* Footer project fingerprint (never secrets) */}
      <div className="border-t border-[var(--border)] bg-[var(--canvas)] px-4 py-3 text-xs shrink-0">
        <div className="flex items-center justify-between text-[var(--muted)]">
          <span>Project</span>
          <span className="font-mono font-medium text-[var(--ink)]">
            {demo?.flagsmith.project_name || "—"} #{demo?.flagsmith.project_id || "—"}
          </span>
        </div>
        <div className="mt-1 flex items-center justify-between text-[var(--muted)]">
          <span>Runtime LLM</span>
          <span className="font-mono text-[11px] text-[var(--ink)]">
            {demo?.runtime_model || "—"}
          </span>
        </div>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop sticky 228px rail (>=1280px) */}
      <aside className="hidden xl:block xl:w-[228px] xl:shrink-0 sticky top-0 h-screen">
        {navContent}
      </aside>

      {/* Tablet / Mobile slide-over sheet */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 flex xl:hidden bg-[#142033]/35"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) onCloseMobile();
          }}
        >
          <aside className="w-[272px] max-w-[85vw] h-full shadow-xl">{navContent}</aside>
        </div>
      )}
    </>
  );
}
