"use client";

import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Cpu,
  FlaskConical,
  ListChecks,
  Shield,
  Sparkles,
} from "lucide-react";
import { shortDigest } from "@/lib/format";
import type { DemoCatalogResponse, ScenarioCatalogItem, StrategyKind } from "@/lib/types";

interface ReviewComposerProps {
  demo: DemoCatalogResponse | null;
  initialScenarioId?: string;
  submitting: boolean;
  onStartRun: (scenarioId: string, intent: string, strategy: StrategyKind) => Promise<void>;
  onOpenEnvironments: () => void;
}

const EXAMPLE_CUSTOM_INTENTS: Record<string, string[]> = {
  checkout_tax_v2: [
    "Enable new_checkout globally for all customers.",
    "Enable new_checkout only for enterprise_accounts.",
    "Enable new_checkout only for beta_cohort.",
  ],
  entitlements_tier_guard: [
    "Enable premium_workspace globally so paid accounts receive the new workspace.",
    "Enable premium_workspace only for paid_pro_tiers.",
    "Enable premium_workspace globally except legacy_account_mode.",
  ],
  refund_settlement_guard: [
    "Enable instant_refund_v2 globally for all order refunds.",
    "Enable instant_refund_v2 only for express_shipping_orders.",
    "Enable instant_refund_v2 only for cod_payment_orders.",
  ],
};

export function ReviewComposer({
  demo,
  initialScenarioId,
  submitting,
  onStartRun,
  onOpenEnvironments,
}: ReviewComposerProps) {
  const scenarios = useMemo(() => demo?.scenarios ?? [], [demo?.scenarios]);
  const defaultSc =
    scenarios.find((s) => s.scenario_id === initialScenarioId) ?? scenarios[0] ?? null;

  const [selectedId, setSelectedId] = useState<string>(
    defaultSc?.scenario_id ?? "checkout_tax_v2",
  );
  const activeScenario: ScenarioCatalogItem | null =
    scenarios.find((s) => s.scenario_id === selectedId) ?? defaultSc;

  const [intent, setIntent] = useState<string>(activeScenario?.default_intent ?? "");
  const [strategy, setStrategy] = useState<StrategyKind>("ai_guided");

  useEffect(() => {
    if (initialScenarioId) {
      const target = scenarios.find((s) => s.scenario_id === initialScenarioId);
      if (target) {
        setSelectedId(target.scenario_id);
        setIntent(target.default_intent);
      }
    }
  }, [initialScenarioId, scenarios]);

  useEffect(() => {
    if (!intent && activeScenario?.default_intent) {
      setIntent(activeScenario.default_intent);
    }
  }, [activeScenario, intent]);

  const handleSelectScenario = (sc: ScenarioCatalogItem) => {
    setSelectedId(sc.scenario_id);
    setIntent(sc.default_intent);
  };

  const canSubmit =
    Boolean(demo?.flagsmith.connected) &&
    Boolean(activeScenario) &&
    intent.trim().length > 0 &&
    !submitting;

  const liveTargetFeatures = demo?.live_snapshots.target?.features ?? [];
  const scenarioFeatures = activeScenario
    ? liveTargetFeatures.filter((f) => activeScenario.allowed_features.includes(f.name))
    : [];

  return (
    <div className="space-y-6">
      {/* Editorial header */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="inline-flex items-center gap-2 text-xs font-medium text-[var(--primary)]">
            <Shield className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Pre-change Flagsmith Verification</span>
          </div>
          <h1 className="mt-1 text-[28px] font-semibold tracking-tight text-[var(--ink)] leading-tight">
            Start a flag change review
          </h1>
          <p className="mt-1 max-w-2xl text-sm text-[var(--muted)]">
            FlagWitness probes your requested Flagsmith change against synthetic identities in{" "}
            <span className="font-mono text-[var(--ink)]">
              {demo?.flagsmith.sandbox?.name || "fw-sandbox"}
            </span>
            , captures executable counterexamples, verifies safer alternatives, and requires explicit
            human approval before touching{" "}
            <span className="font-mono text-[var(--ink)]">
              {demo?.flagsmith.target?.name || "fw-target"}
            </span>
            .
          </p>
        </div>
      </div>

      {/* Parity or connection warnings shown explicitly outside tooltips */}
      {demo && !demo.flagsmith.connected && (
        <div
          role="alert"
          className="rounded-[10px] border border-[var(--danger-border)] bg-[var(--danger-bg)] p-4 text-sm text-[var(--danger)]"
        >
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-semibold">Flagsmith connection unavailable</p>
              <p className="mt-1 text-xs">
                {demo.flagsmith.error ||
                  "Verify local .env credentials and run scripts/verify_env.py before starting a review."}
              </p>
            </div>
          </div>
        </div>
      )}

      {demo && demo.flagsmith.connected && demo.baseline_parity === false && (
        <div
          role="alert"
          className="rounded-[10px] border border-[var(--warning-border)] bg-[var(--warning-bg)] p-4 text-sm text-[var(--warning)]"
        >
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-2.5">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <div>
                <p className="font-semibold">Target and sandbox baseline configurations differ</p>
                <p className="mt-0.5 text-xs">
                  New runs require baseline parity between{" "}
                  <span className="font-mono">{demo.flagsmith.target?.name}</span> and{" "}
                  <span className="font-mono">{demo.flagsmith.sandbox?.name}</span>.
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={onOpenEnvironments}
              className="fw-btn fw-btn-secondary shrink-0 text-xs"
            >
              Inspect &amp; reset parity
            </button>
          </div>
        </div>
      )}

      {/* Step 1: Scenario selector */}
      <section aria-labelledby="heading-scenario" className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 id="heading-scenario" className="text-sm font-semibold text-[var(--ink)]">
            1. Select reference application scenario
          </h2>
          <span className="text-xs text-[var(--muted)]">
            3 reviewed synthetic fixture suites · zero production data
          </span>
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          {scenarios.map((sc) => {
            const selected = activeScenario?.scenario_id === sc.scenario_id;
            return (
              <button
                key={sc.scenario_id}
                type="button"
                onClick={() => handleSelectScenario(sc)}
                aria-pressed={selected}
                className={`fw-panel p-4 text-left transition-colors ${
                  selected
                    ? "border-[var(--primary)] bg-[var(--primary-soft)]/50 ring-1 ring-[var(--primary)]"
                    : "hover:border-[var(--control-border)]"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--muted)]">
                    {sc.domain}
                  </span>
                  {sc.held_out ? (
                    <span className="inline-flex items-center gap-1 rounded border border-[var(--warning-border)] bg-[var(--warning-bg)] px-1.5 py-0.5 text-[10px] font-semibold text-[var(--warning)]">
                      HELD-OUT
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 rounded border border-[var(--border)] bg-[var(--surface-subtle)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--muted)]">
                      <FlaskConical className="h-3 w-3" aria-hidden="true" />
                      SYNTHETIC
                    </span>
                  )}
                </div>

                <div className="mt-2 text-sm font-semibold text-[var(--ink)]">{sc.title}</div>
                <p className="mt-1 text-xs text-[var(--muted)] line-clamp-3">{sc.summary}</p>

                <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-[var(--border)] pt-2.5 text-[11px] text-[var(--muted)] tabular-nums">
                  <span className="font-mono text-[var(--ink)]">{sc.target_feature}</span>
                  <span>·</span>
                  <span>{sc.identity_count} identities</span>
                  <span>·</span>
                  <span>{sc.invariants.length} invariants</span>
                </div>
              </button>
            );
          })}
        </div>
      </section>

      {/* Step 2: Intent, Strategy, and Live Flagsmith Scope */}
      {activeScenario && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <section className="fw-panel p-5 lg:col-span-2 space-y-4">
            <h2 className="text-sm font-semibold text-[var(--ink)]">
              2. Describe proposed flag change &amp; investigation strategy
            </h2>

            <div>
              <label
                htmlFor="fw-intent-input"
                className="block text-xs font-medium text-[var(--muted)]"
              >
                Change request (natural language — parsed &amp; validated against live Flagsmith
                inventory)
              </label>
              <textarea
                id="fw-intent-input"
                rows={3}
                value={intent}
                onChange={(e) => setIntent(e.target.value)}
                maxLength={500}
                placeholder={activeScenario.default_intent}
                className="fw-input mt-1.5 w-full px-3 py-2 text-sm"
              />
              <div className="mt-2 flex flex-wrap gap-1.5">
                {(EXAMPLE_CUSTOM_INTENTS[activeScenario.scenario_id] ?? []).map((sample) => (
                  <button
                    key={sample}
                    type="button"
                    onClick={() => setIntent(sample)}
                    className="rounded-md border border-[var(--border)] bg-[var(--canvas)] px-2 py-1 text-xs text-[var(--muted)] hover:border-[var(--control-border)] hover:text-[var(--ink)]"
                  >
                    {sample}
                  </button>
                ))}
              </div>
            </div>

            <fieldset>
              <legend className="text-xs font-medium text-[var(--muted)]">
                Candidate discovery strategy
              </legend>
              <div className="mt-1.5 grid grid-cols-1 gap-2 sm:grid-cols-3">
                {[
                  {
                    id: "ai_guided" as StrategyKind,
                    label: "AI-Guided",
                    desc: `${demo?.runtime_model || "Gemini"} + sandbox verification`,
                    icon: Sparkles,
                  },
                  {
                    id: "deterministic_baseline" as StrategyKind,
                    label: "Deterministic",
                    desc: "Fixed non-LLM checklist baseline",
                    icon: ListChecks,
                  },
                  {
                    id: "proposed_only" as StrategyKind,
                    label: "Proposed Only",
                    desc: "Probe requested change only",
                    icon: Cpu,
                  },
                ].map((opt) => {
                  const Icon = opt.icon;
                  const active = strategy === opt.id;
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => setStrategy(opt.id)}
                      aria-pressed={active}
                      className={`rounded-md border p-2.5 text-left transition-colors ${
                        active
                          ? "border-[var(--primary)] bg-[var(--primary-soft)] text-[var(--primary)]"
                          : "border-[var(--border)] bg-[var(--surface)] text-[var(--ink)] hover:border-[var(--control-border)]"
                      }`}
                    >
                      <div className="flex items-center gap-1.5 text-xs font-semibold">
                        <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>{opt.label}</span>
                      </div>
                      <div className="mt-0.5 text-[11px] text-[var(--muted)]">{opt.desc}</div>
                    </button>
                  );
                })}
              </div>
            </fieldset>

            <div className="flex flex-col gap-3 border-t border-[var(--border)] pt-4 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-xs text-[var(--muted)]">
                Analysis runs exclusively in{" "}
                <strong className="font-mono text-[var(--ink)]">
                  {demo?.flagsmith.sandbox?.name || "fw-sandbox"}
                </strong>
                . No writes occur on{" "}
                <strong className="font-mono text-[var(--ink)]">
                  {demo?.flagsmith.target?.name || "fw-target"}
                </strong>{" "}
                without explicit human approval.
              </p>

              <button
                type="button"
                disabled={!canSubmit}
                onClick={() => onStartRun(activeScenario.scenario_id, intent, strategy)}
                className="fw-btn fw-btn-primary shrink-0"
              >
                <span>{submitting ? "Starting review…" : "Run sandbox investigation"}</span>
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          </section>

          {/* Scenario & Live Flagsmith Scope card */}
          <aside className="fw-panel p-5 space-y-4">
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--muted)]">
                Live Flagsmith baseline ({demo?.flagsmith.target?.name || "fw-target"})
              </h3>
              <ul className="mt-2.5 space-y-2">
                {scenarioFeatures.map((feat) => (
                  <li
                    key={feat.name}
                    className="rounded-md border border-[var(--border)] bg-[var(--canvas)] px-3 py-2 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-[var(--ink)]">{feat.name}</span>
                      <span
                        className={`rounded px-1.5 py-0.5 font-mono text-[11px] font-medium ${
                          feat.enabled
                            ? "bg-[var(--success-bg)] text-[var(--success)]"
                            : "bg-[var(--surface-subtle)] text-[var(--muted)]"
                        }`}
                      >
                        default: {String(feat.enabled)}
                      </span>
                    </div>
                    {feat.segment_overrides.length > 0 && (
                      <div className="mt-1.5 space-y-1 border-t border-[var(--border)] pt-1.5">
                        {feat.segment_overrides.map((ov) => (
                          <div
                            key={`${feat.name}-${ov.segment_name}`}
                            className="flex items-center justify-between text-[11px] text-[var(--muted)]"
                          >
                            <span className="font-mono">seg:{ov.segment_name}</span>
                            <span className="font-mono text-[var(--ink)]">
                              {String(ov.enabled)}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </div>

            <div className="border-t border-[var(--border)] pt-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--muted)]">
                Declared invariants ({activeScenario.invariants.length})
              </h3>
              <ul className="mt-2 space-y-1.5 text-xs">
                {activeScenario.invariants.map((inv) => (
                  <li key={inv.invariant_id} className="text-[var(--ink)]">
                    <div className="font-medium">{inv.title}</div>
                    <div className="font-mono text-[11px] text-[var(--muted)]">{inv.code_ref}</div>
                  </li>
                ))}
              </ul>
              <div className="mt-3 text-[11px] text-[var(--muted)]">
                Manifest SHA-256:{" "}
                <span className="font-mono text-[var(--ink)]">
                  {shortDigest(activeScenario.manifest_hash)}
                </span>
              </div>
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
