"""Predeclared live benchmark across all 3 scenarios (including held-out refund_settlement_guard).

Compares under identical identities, traits, baseline snapshot, and candidate budget:
  A. proposed_only (requested global change, no mitigation)
  B. deterministic_baseline (fixed non-LLM single-segment checklist)
  C. ai_guided (runtime Gemini 3.8 Flash + independent sandbox verification)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parent.parent / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from flagwitness.config import load_settings  # noqa: E402
from flagwitness.domain.models import EnvRole, StrategyKind  # noqa: E402
from flagwitness.fixtures_loader import get_repo_revision, load_scenarios  # noqa: E402
from flagwitness.integrations.flagsmith import LiveFlagsmithProvider  # noqa: E402
from flagwitness.persistence.database import RunRepository  # noqa: E402
from flagwitness.services.orchestrator import RunOrchestrator  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run FlagWitness live benchmark suite.")
    parser.add_argument("--repeats", type=int, default=1, help="Repeats per strategy/scenario.")
    args = parser.parse_args()

    settings = load_settings()
    settings.validate_allowlist()
    provider = LiveFlagsmithProvider(settings)
    repo = RunRepository(settings.repo_root / "artifacts" / "benchmark.sqlite3")
    orch = RunOrchestrator(settings, repo, provider)
    scenarios = load_scenarios(settings.repo_root)
    repo_rev = get_repo_revision(settings.repo_root)

    strategies = [
        StrategyKind.PROPOSED_ONLY,
        StrategyKind.DETERMINISTIC_BASELINE,
        StrategyKind.AI_GUIDED,
    ]
    records: list[dict] = []

    for sc_id, sc in scenarios.items():
        for strategy in strategies:
            for rep in range(1, args.repeats + 1):
                print(f"[benchmark] scenario={sc_id} held_out={sc.held_out} strategy={strategy.value} rep={rep}/{args.repeats}", flush=True)
                run = orch.create_and_start_run(
                    scenario_id=sc_id,
                    raw_intent=sc.default_intent,
                    strategy=strategy,
                    sync=True,
                )
                winner = next(
                    (c for c in run.candidates if c.candidate_id == run.recommended_candidate_id),
                    None,
                )
                requested = next((c for c in run.candidates if c.candidate_id == "requested"), None)
                primary_cand = winner or requested
                sb_after = provider.read_snapshot(EnvRole.SANDBOX, feature_names=sc.allowed_features)

                rec = {
                    "scenario_id": sc_id,
                    "held_out": sc.held_out,
                    "fixture_manifest_hash": sc.manifest_hash,
                    "strategy": strategy.value,
                    "repeat": rep,
                    "repo_commit": repo_rev,
                    "run_id": run.run_id,
                    "provider_kind": "flagsmith_cloud_v2",
                    "runtime_model": run.runtime_model,
                    "used_fallback": run.used_fallback,
                    "synthetic": True,
                    "start_utc": run.created_at,
                    "end_utc": run.updated_at,
                    "state": run.state.value,
                    "baseline_digest": run.baseline_digest,
                    "candidate_id": primary_cand.candidate_id if primary_cand else None,
                    "candidate_title": primary_cand.title if primary_cand else None,
                    "eligible_found": winner is not None,
                    "n_identities": len(sc.identities),
                    "n_checks": primary_cand.declared_checks if primary_cand else 0,
                    "pass": primary_cand.passed_checks if primary_cand else 0,
                    "fail": primary_cand.failed_checks if primary_cand else 0,
                    "unknown": primary_cand.unknown_checks if primary_cand else 0,
                    "requested_newly_failing": requested.newly_failing_checks if requested else 0,
                    "intended_exposed": primary_cand.intended_exposed_count if primary_cand else 0,
                    "eligible_count": primary_cand.eligible_identities_count if primary_cand else 0,
                    "operations_count": primary_cand.operations_count if primary_cand else 0,
                    "provider_evaluations": run.metrics.provider_evaluations,
                    "llm_calls": run.metrics.llm_calls,
                    "tokens": run.metrics.total_tokens,
                    "duration_ms": run.metrics.duration_ms,
                    "sandbox_restored": sb_after.digest == run.baseline_digest,
                    "witness_ids": (requested.witness_ids[:5] if requested else []),
                }
                records.append(rec)

    out_dir = settings.repo_root / "artifacts"
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_json = settings.redact(json.dumps({"schema_version": "flagwitness.benchmark.v1", "records": records}, indent=2))
    (out_dir / "benchmark_results.json").write_text(raw_json, encoding="utf-8")

    # Also write sanitized public evidence markdown table under docs/evidence/benchmark.md
    ev_dir = settings.repo_root / "docs" / "evidence"
    ev_dir.mkdir(parents=True, exist_ok=True)
    md_lines = [
        "# FlagWitness Live Benchmark Results (Synthetic Fixtures)",
        "",
        "- **Provider**: Flagsmith Cloud v2 (`api.flagsmith.com` / `edge.api.flagsmith.com`)",
        f"- **Runtime Model**: `{settings.gemini_model}` (`google-genai`)",
        f"- **Repeats per strategy/scenario**: `N={args.repeats}`",
        "- **All data synthetic**: `true` (not production traffic; no statistical significance claims).",
        "",
        "| Scenario | Held-Out | Strategy | State | Winner | Pass/Checks | Fail | Intended Exposure | Ops | SDK Evals | LLM Calls / Tokens | Duration | Sandbox Restored |",
        "|---|---|---|---|---|---:|---:|---|---:|---:|---|---:|---|",
    ]
    for r in records:
        exp_pct = (
            f"{r['intended_exposed']}/{r['eligible_count']} ({100.0 * r['intended_exposed'] / r['eligible_count']:.0f}%)"
            if r["eligible_count"]
            else "0/0"
        )
        llm_col = f"{r['llm_calls']} / {r['tokens']}" if r["llm_calls"] else "0 / —"
        md_lines.append(
            f"| `{r['scenario_id']}` | {'YES' if r['held_out'] else 'no'} | `{r['strategy']}` | "
            f"`{r['state']}` | {r['candidate_title'] or 'None'} | {r['pass']}/{r['n_checks']} | "
            f"{r['fail']} | {exp_pct} | {r['operations_count']} | {r['provider_evaluations']} | "
            f"{llm_col} | {r['duration_ms'] / 1000:.1f}s | {'YES' if r['sandbox_restored'] else 'NO'} |"
        )
    (ev_dir / "benchmark.md").write_text(settings.redact("\n".join(md_lines) + "\n"), encoding="utf-8")
    print(f"Wrote {len(records)} benchmark records to artifacts/benchmark_results.json and docs/evidence/benchmark.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
