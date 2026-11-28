"use client";

import {
  AlertTriangle,
  CheckCircle2,
  Command,
  FlaskConical,
  Menu,
  Plus,
  WifiOff,
} from "lucide-react";
import { FlagWitnessLogo } from "@/components/ui/Logo";
import type { DemoCatalogResponse } from "@/lib/types";

interface TopContextBarProps {
  demo: DemoCatalogResponse | null;
  offline: boolean;
  onOpenMobileNav: () => void;
  onOpenCommandPalette: () => void;
  onNewReview: () => void;
}

export function TopContextBar({
  demo,
  offline,
  onOpenMobileNav,
  onOpenCommandPalette,
  onNewReview,
}: TopContextBarProps) {
  const connected = !offline && Boolean(demo?.flagsmith.connected);
  const parity = demo?.baseline_parity;

  return (
    <header className="sticky top-0 z-30 border-b border-[var(--border)] bg-[var(--surface)]/95 backdrop-blur-xs">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-2 px-4 py-2.5 sm:px-6">
        <div className="flex items-center gap-2.5 min-w-0">
          <button
            type="button"
            onClick={onOpenMobileNav}
            aria-label="Open navigation menu"
            className="fw-btn fw-btn-secondary h-9 w-9 p-0 xl:hidden"
          >
            <Menu className="h-4 w-4" aria-hidden="true" />
          </button>

          <div className="flex items-center gap-2 xl:hidden">
            <FlagWitnessLogo size={22} />
            <span className="text-sm font-semibold text-[var(--ink)]">FlagWitness</span>
          </div>

          <div className="hidden sm:flex items-center gap-2 text-xs">
            <span className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--canvas)] px-2.5 py-1 font-mono text-[var(--ink)]">
              <span className="text-[var(--muted)]">target</span>
              <strong>{demo?.flagsmith.target?.name || "fw-target"}</strong>
              <span className="text-[var(--muted)]">/</span>
              <span className="text-[var(--muted)]">sandbox</span>
              <strong>{demo?.flagsmith.sandbox?.name || "fw-sandbox"}</strong>
            </span>

            {parity === true && (
              <span className="inline-flex items-center gap-1 rounded-md border border-[var(--success-border)] bg-[var(--success-bg)] px-2 py-1 font-medium text-[var(--success)]">
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Parity OK</span>
              </span>
            )}
            {parity === false && (
              <span className="inline-flex items-center gap-1 rounded-md border border-[var(--warning-border)] bg-[var(--warning-bg)] px-2 py-1 font-medium text-[var(--warning)]">
                <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Env Drift</span>
              </span>
            )}
          </div>
        </div>

        <div className="flex items-center gap-2">
          <span
            className="hidden md:inline-flex items-center gap-1 rounded-md border border-[var(--border)] bg-[var(--surface-subtle)] px-2 py-1 text-[11px] font-medium text-[var(--muted)]"
            title="All identities, traits, and checks run on synthetic disposable demo data"
          >
            <FlaskConical className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Synthetic Demo</span>
          </span>

          {connected ? (
            <span className="inline-flex items-center gap-1.5 rounded-md border border-[var(--success-border)] bg-[var(--success-bg)] px-2.5 py-1 text-xs font-medium text-[var(--success)]">
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Flagsmith Live</span>
              <span className="sm:hidden">Live</span>
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 rounded-md border border-[var(--danger-border)] bg-[var(--danger-bg)] px-2.5 py-1 text-xs font-medium text-[var(--danger)]">
              <WifiOff className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Disconnected</span>
            </span>
          )}

          <button
            type="button"
            onClick={onOpenCommandPalette}
            aria-label="Open quick command palette"
            className="hidden sm:inline-flex fw-btn fw-btn-secondary px-2.5 text-xs text-[var(--muted)]"
          >
            <Command className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="font-mono">K</span>
          </button>

          <button
            type="button"
            onClick={onNewReview}
            className="fw-btn fw-btn-primary text-xs sm:text-sm"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            <span>New review</span>
          </button>
        </div>
      </div>
    </header>
  );
}
