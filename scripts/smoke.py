"""Live end-to-end smoke test against real Flagsmith (fw-sandbox + fw-target) and Gemini 3.8 Flash.

Exercises the complete FlagWitness lifecycle:
  baseline parity -> failing witness -> Gemini typed alternatives -> sandbox verification
  -> explicit human approval -> apply to fw-target -> post-apply live verification
  -> explicit rollback approval -> rollback on fw-target -> verified baseline restoration.
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

API_DIR = Path(__file__).resolve().parent.parent / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from flagwitness.config import load_settings  # noqa: E402
from flagwitness.domain.models import EnvRole, RunState, StrategyKind  # noqa: E402
from flagwitness.integrations.flagsmith import LiveFlagsmithProvider  # noqa: E402
from flagwitness.persistence.database import RunRepository  # noqa: E402
from flagwitness.services.approvals import ApprovalService  # noqa: E402
from flagwitness.services.orchestrator import RunOrchestrator  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run real Flagsmith + Gemini end-to-end smoke.")
    parser.add_argument("--scenario", default="checkout_tax_v2")
    parser.add_argument(
        "--execute-target-roundtrip",
        action="store_true",
        help="Explicitly approve, apply to fw-target, verify, approve rollback, and restore exact baseline.",
    )
    args = parser.parse_args()

    override = {"FLAGWITNESS_ENABLE_DEMO_WRITES": "true"} if args.execute_target_roundtrip else None
    settings = load_settings(override_env=override)
    settings.validate_allowlist()

    provider = LiveFlagsmithProvider(settings)
    repo = RunRepository(settings.repo_root / "artifacts" / "smoke.sqlite3")
    orch = RunOrchestrator(settings, repo, provider)
    approvals = ApprovalService(settings, repo, provider, scenarios=orch.scenarios)

    scenario = orch.scenarios[args.scenario]
    run = orch.create_and_start_run(
        scenario_id=scenario.scenario_id,
        raw_intent=scenario.default_intent,
        strategy=StrategyKind.AI_GUIDED,
        sync=True,
    )

    summary = {
        "run_id": run.run_id,
        "scenario_id": run.scenario_id,
        "state": run.state.value,
        "runtime_model": run.runtime_model,
        "used_fallback": run.used_fallback,
        "baseline_digest": run.baseline_digest,
        "evidence_digest": run.evidence_digest,
        "recommended_candidate_id": run.recommended_candidate_id,
        "hypotheses": [h.model_dump() for h in run.hypotheses],
        "candidates": [
            {
                "candidate_id": c.candidate_id,
                "title": c.title,
                "source": c.source,
                "eligible": c.eligible,
                "rank": c.rank,
                "pass": c.passed_checks,
                "fail": c.failed_checks,
                "unknown": c.unknown_checks,
                "exposed": f"{c.intended_exposed_count}/{c.eligible_identities_count}",
                "ops": c.operations_count,
                "operations": [op.model_dump() for op in c.operations],
            }
            for c in run.candidates
        ],
        "metrics": run.metrics.model_dump(),
        "roundtrip": None,
    }

    if args.execute_target_roundtrip and run.state == RunState.REVIEW_READY:
        assert run.recommended_candidate_id and run.evidence_digest and run.baseline_digest
        apr = approvals.approve_apply(
            run_id=run.run_id,
            candidate_id=run.recommended_candidate_id,
            evidence_digest=run.evidence_digest,
            expected_target_digest=run.baseline_digest,
            approved_by="smoke-cli-explicit",
        )
        applied_run, apply_op = approvals.apply_approved_change(
            run_id=run.run_id,
            approval_id=apr.approval_id,
            idempotency_key=f"smoke-apply-{uuid.uuid4().hex[:8]}",
        )
        assert applied_run.post_apply_digest is not None
        rb_apr = approvals.approve_rollback(
            run_id=run.run_id,
            expected_current_digest=applied_run.post_apply_digest,
            approved_by="smoke-cli-explicit",
        )
        rolled_run, rb_op = approvals.execute_rollback(
            run_id=run.run_id,
            approval_id=rb_apr.approval_id,
            idempotency_key=f"smoke-rb-{uuid.uuid4().hex[:8]}",
        )
        final_target = provider.read_snapshot(
            EnvRole.TARGET, feature_names=scenario.allowed_features
        )
        summary["roundtrip"] = {
            "apply_approval_id": apr.approval_id,
            "apply_state": applied_run.state.value,
            "apply_verified": apply_op.verification_passed,
            "post_apply_digest": applied_run.post_apply_digest,
            "rollback_approval_id": rb_apr.approval_id,
            "rollback_state": rolled_run.state.value,
            "rollback_verified": rb_op.verification_passed,
            "final_target_matches_baseline": final_target.digest == run.baseline_digest,
        }

    out_path = settings.repo_root / "artifacts" / f"smoke_{args.scenario}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(settings.redact(json.dumps(summary, indent=2)), encoding="utf-8")
    print(settings.redact(json.dumps(summary, indent=2)))

    if run.state != RunState.REVIEW_READY:
        return 1
    if args.execute_target_roundtrip:
        rt = summary["roundtrip"]
        if not (rt and rt["apply_verified"] and rt["rollback_verified"] and rt["final_target_matches_baseline"]):
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
