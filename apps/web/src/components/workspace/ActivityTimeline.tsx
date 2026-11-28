"use client";

import { useState } from "react";
import { Activity, ChevronDown, ChevronUp } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { CollapsibleSection } from "@/components/ui/CollapsibleSection";
import { formatDuration, formatLocalTime } from "@/lib/format";
import type { RunEvent } from "@/lib/types";

interface ActivityTimelineProps {
  events: RunEvent[];
  open: boolean;
  onOpenChange: (open: boolean) => void;
  providerEvaluations?: number;
  durationMs?: number;
}

export function ActivityTimeline({
  events,
  open,
  onOpenChange,
  providerEvaluations,
  durationMs,
}: ActivityTimelineProps) {
  const reduced = useReducedMotion();
  const [expandedSeq, setExpandedSeq] = useState<number | null>(null);

  const summaryBits: string[] = [`${events.length} event${events.length === 1 ? "" : "s"}`];
  if (providerEvaluations && providerEvaluations > 0) {
    summaryBits.push(`${providerEvaluations} Flagsmith SDK evals`);
  }
  if (durationMs && durationMs > 0) {
    summaryBits.push(formatDuration(durationMs));
  }

  return (
    <CollapsibleSection
      title="Live investigation activity & telemetry log"
      subtitle={summaryBits.join(" · ")}
      icon={<Activity className="h-4 w-4 text-[var(--primary)]" aria-hidden="true" />}
      open={open}
      onOpenChange={onOpenChange}
      badge={
        <span className="rounded border border-[var(--border)] bg-[var(--canvas)] px-2 py-0.5 font-mono text-[11px] tabular-nums text-[var(--muted)]">
          {events.length}
        </span>
      }
    >
      <div className="p-4">
        {events.length === 0 ? (
          <p className="py-2 text-xs text-[var(--muted)]">No events recorded yet.</p>
        ) : (
          <ol className="space-y-2 max-h-[300px] overflow-y-auto pr-1">
            {events.map((ev) => {
              const hasPayload = Object.keys(ev.payload || {}).length > 0;
              const isExpanded = expandedSeq === ev.seq;
              return (
                <motion.li
                  key={ev.seq}
                  initial={reduced ? false : { opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.18 }}
                  className="rounded-md border border-[var(--border)] bg-[var(--canvas)] px-3 py-2 text-xs"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0 flex-1">
                      <span className="mr-2 rounded bg-[var(--surface)] border border-[var(--border)] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--muted)]">
                        {ev.stage}
                      </span>
                      <span className="text-[var(--ink)]">{ev.message}</span>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <time
                        dateTime={ev.timestamp}
                        title={ev.timestamp}
                        className="font-mono text-[11px] tabular-nums text-[var(--muted)]"
                      >
                        {formatLocalTime(ev.timestamp)}
                      </time>
                      {hasPayload && (
                        <button
                          type="button"
                          onClick={() => setExpandedSeq(isExpanded ? null : ev.seq)}
                          aria-expanded={isExpanded}
                          aria-label={`Toggle details for event ${ev.seq}`}
                          className="rounded p-0.5 text-[var(--muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--ink)]"
                        >
                          {isExpanded ? (
                            <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                          ) : (
                            <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                          )}
                        </button>
                      )}
                    </div>
                  </div>
                  {isExpanded && hasPayload && (
                    <pre
                      tabIndex={0}
                      aria-label="Event payload details"
                      className="mt-2 overflow-x-auto rounded border border-[var(--border)] bg-[var(--surface)] p-2 font-mono text-[11px] text-[var(--ink)]"
                    >
                      {JSON.stringify(ev.payload, null, 2)}
                    </pre>
                  )}
                </motion.li>
              );
            })}
          </ol>
        )}
      </div>
    </CollapsibleSection>
  );
}
