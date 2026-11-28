"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Command, CornerDownLeft, FileDown, History, Plus, Search, Server } from "lucide-react";
import type { RunSummary, ScenarioCatalogItem } from "@/lib/types";

export interface PaletteAction {
  id: string;
  group: "Workspace" | "Scenarios" | "Recent Runs" | "Active Run";
  label: string;
  hint?: string;
  onSelect: () => void;
}

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
  scenarios: ScenarioCatalogItem[];
  recentRuns: RunSummary[];
  activeRunId: string | null;
  onNewReview: (scenarioId?: string) => void;
  onOpenRun: (runId: string) => void;
  onOpenEnvironments: () => void;
  onDownloadReport: (format: "json" | "markdown") => void;
}

export function CommandPalette({
  open,
  onClose,
  scenarios,
  recentRuns,
  activeRunId,
  onNewReview,
  onOpenRun,
  onOpenEnvironments,
  onDownloadReport,
}: CommandPaletteProps) {
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const actions = useMemo<PaletteAction[]>(() => {
    const list: PaletteAction[] = [
      {
        id: "new-review",
        group: "Workspace",
        label: "Start new flag change review",
        hint: "Composer",
        onSelect: () => onNewReview(),
      },
      {
        id: "open-envs",
        group: "Workspace",
        label: "Inspect Flagsmith environments & parity",
        hint: "fw-target / fw-sandbox",
        onSelect: onOpenEnvironments,
      },
    ];

    if (activeRunId) {
      list.push(
        {
          id: "export-json",
          group: "Active Run",
          label: `Export scrubbed JSON report (${activeRunId})`,
          hint: "JSON",
          onSelect: () => onDownloadReport("json"),
        },
        {
          id: "export-md",
          group: "Active Run",
          label: `Export scrubbed Markdown report (${activeRunId})`,
          hint: "Markdown",
          onSelect: () => onDownloadReport("markdown"),
        },
      );
    }

    for (const sc of scenarios) {
      list.push({
        id: `sc-${sc.scenario_id}`,
        group: "Scenarios",
        label: `Review ${sc.title}`,
        hint: sc.held_out ? "Held-Out" : sc.target_feature,
        onSelect: () => onNewReview(sc.scenario_id),
      });
    }

    for (const r of recentRuns.slice(0, 6)) {
      list.push({
        id: `run-${r.run_id}`,
        group: "Recent Runs",
        label: `${r.scenario_title} (${r.run_id})`,
        hint: r.state,
        onSelect: () => onOpenRun(r.run_id),
      });
    }

    return list;
  }, [
    scenarios,
    recentRuns,
    activeRunId,
    onNewReview,
    onOpenRun,
    onOpenEnvironments,
    onDownloadReport,
  ]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return actions;
    return actions.filter(
      (a) =>
        a.label.toLowerCase().includes(q) ||
        a.group.toLowerCase().includes(q) ||
        (a.hint && a.hint.toLowerCase().includes(q)),
    );
  }, [actions, query]);

  useEffect(() => {
    if (open) {
      setQuery("");
      setSelectedIndex(0);
      window.setTimeout(() => inputRef.current?.focus(), 10);
    }
  }, [open]);

  useEffect(() => {
    setSelectedIndex(0);
  }, [query]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        setSelectedIndex((i) => (filtered.length ? (i + 1) % filtered.length : 0));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setSelectedIndex((i) =>
          filtered.length ? (i - 1 + filtered.length) % filtered.length : 0,
        );
      } else if (e.key === "Enter" && filtered[selectedIndex]) {
        e.preventDefault();
        filtered[selectedIndex].onSelect();
        onClose();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, filtered, selectedIndex, onClose]);

  if (!open) return null;

  const groups = Array.from(new Set(filtered.map((a) => a.group)));

  const iconForGroup = (group: PaletteAction["group"]) => {
    if (group === "Workspace") return <Server className="h-3.5 w-3.5 text-[var(--muted)]" />;
    if (group === "Scenarios") return <Plus className="h-3.5 w-3.5 text-[var(--primary)]" />;
    if (group === "Active Run") return <FileDown className="h-3.5 w-3.5 text-[var(--success)]" />;
    return <History className="h-3.5 w-3.5 text-[var(--muted)]" />;
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-[#142033]/35 px-4 pt-[12vh]"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Quick command palette"
        className="fw-dialog w-full max-w-lg overflow-hidden"
      >
        <div className="flex items-center gap-2.5 border-b border-[var(--border)] px-4 py-3">
          <Search className="h-4 w-4 text-[var(--muted)]" aria-hidden="true" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Jump to scenario, run, environment, or export…"
            className="w-full bg-transparent text-sm text-[var(--ink)] placeholder:text-[var(--muted)] focus:outline-none"
          />
          <kbd className="rounded border border-[var(--border)] bg-[var(--surface-subtle)] px-1.5 py-0.5 text-[11px] text-[var(--muted)]">
            ESC
          </kbd>
        </div>

        <div className="max-h-80 overflow-y-auto p-2">
          {filtered.length === 0 ? (
            <p className="px-3 py-6 text-center text-sm text-[var(--muted)]">
              No matching actions for &ldquo;{query}&rdquo;.
            </p>
          ) : (
            groups.map((group) => (
              <div key={group} className="mb-2 last:mb-0">
                <div className="px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
                  {group}
                </div>
                {filtered
                  .filter((a) => a.group === group)
                  .map((action) => {
                    const globalIdx = filtered.findIndex((x) => x.id === action.id);
                    const active = globalIdx === selectedIndex;
                    return (
                      <button
                        key={action.id}
                        type="button"
                        onMouseEnter={() => setSelectedIndex(globalIdx)}
                        onClick={() => {
                          action.onSelect();
                          onClose();
                        }}
                        className={`flex w-full items-center justify-between gap-3 rounded-md px-2.5 py-2 text-left text-sm transition-colors ${
                          active
                            ? "bg-[var(--primary-soft)] text-[var(--primary)]"
                            : "text-[var(--ink)] hover:bg-[var(--surface-subtle)]"
                        }`}
                      >
                        <span className="flex items-center gap-2 truncate">
                          {iconForGroup(action.group)}
                          <span className="truncate font-medium">{action.label}</span>
                        </span>
                        {action.hint && (
                          <span className="shrink-0 font-mono text-xs text-[var(--muted)]">
                            {action.hint}
                          </span>
                        )}
                      </button>
                    );
                  })}
              </div>
            ))
          )}
        </div>

        <div className="flex items-center justify-between border-t border-[var(--border)] bg-[var(--canvas)] px-4 py-2 text-xs text-[var(--muted)]">
          <span className="inline-flex items-center gap-1">
            <Command className="h-3 w-3" aria-hidden="true" />
            <span>Navigate with ↑ ↓</span>
          </span>
          <span className="inline-flex items-center gap-1">
            <CornerDownLeft className="h-3 w-3" aria-hidden="true" />
            <span>Select</span>
          </span>
        </div>
      </div>
    </div>
  );
}
