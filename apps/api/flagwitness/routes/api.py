"""REST API routes for FlagWitness (/health, /v1/demo, /v1/runs, approvals, apply, rollback, reports)."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from flagwitness.config import Settings
from flagwitness.domain.models import (
    EnvRole,
    FlagOperation,
    RunDetail,
    StrategyKind,
)
from flagwitness.fixtures_loader import get_repo_revision, load_seed_manifest
from flagwitness.integrations.flagsmith import FlagProvider, LiveFlagsmithProvider
from flagwitness.persistence.database import RunRepository
from flagwitness.services.approvals import ApprovalError, ApprovalService
from flagwitness.services.orchestrator import RunOrchestrator


class CreateRunRequest(BaseModel):
    scenario_id: str = Field(min_length=1, max_length=64)
    intent: str = Field(default="", max_length=500)
    strategy: StrategyKind = StrategyKind.AI_GUIDED
    explicit_operations: list[FlagOperation] | None = None


class ApproveApplyRequest(BaseModel):
    candidate_id: str = Field(min_length=1, max_length=64)
    evidence_digest: str = Field(min_length=16, max_length=128)
    expected_target_digest: str = Field(min_length=16, max_length=128)
    approved_by: str = Field(default="local-reviewer", min_length=1, max_length=80)


class ExecuteMutationRequest(BaseModel):
    approval_id: str = Field(min_length=1, max_length=64)
    idempotency_key: str = Field(min_length=4, max_length=128)


class ApproveRollbackRequest(BaseModel):
    expected_current_digest: str = Field(min_length=16, max_length=128)
    approved_by: str = Field(default="local-reviewer", min_length=1, max_length=80)


class ResetDemoRequest(BaseModel):
    scope: Literal["sandbox", "both"] = "sandbox"
    confirm_phrase: str = Field(min_length=1, max_length=64)


class AppContainer:
    """Dependency container attached to FastAPI app.state."""

    def __init__(
        self,
        settings: Settings,
        repo: RunRepository,
        provider: FlagProvider,
        orchestrator: RunOrchestrator,
        approvals: ApprovalService,
    ) -> None:
        self.settings = settings
        self.repo = repo
        self.provider = provider
        self.orchestrator = orchestrator
        self.approvals = approvals


def get_container(request: Request) -> AppContainer:
    return request.app.state.container


def _render_markdown_report(run: RunDetail) -> str:
    lines = [
        f"# FlagWitness Evidence Report — `{run.run_id}`",
        "",
        f"- **Scenario**: {run.scenario_title} (`{run.scenario_id}`){' [HELD-OUT]' if run.held_out else ''}",
        f"- **Synthetic Data**: `{run.synthetic}` (non-production synthetic identities)",
        f"- **State**: `{run.state.value}`",
        f"- **Strategy**: `{run.strategy.value}` | **Runtime Model**: `{run.runtime_model}`"
        + (" (deterministic fallback used)" if run.used_fallback else ""),
        f"- **Environments**: target `{run.target_env_name}` (#{run.target_env_numeric_id}), sandbox `{run.sandbox_env_name}` (#{run.sandbox_env_numeric_id})",
        f"- **Fixture Manifest SHA-256**: `{run.fixture_manifest_hash}`",
        f"- **Baseline Config Digest**: `{run.baseline_digest or 'n/a'}`",
        f"- **Evidence Digest**: `{run.evidence_digest or 'n/a'}`",
        f"- **Post-Apply Digest**: `{run.post_apply_digest or 'n/a'}`",
        f"- **Repo Revision**: `{run.repo_revision}`",
        f"- **Created (UTC)**: `{run.created_at}` | **Updated (UTC)**: `{run.updated_at}`",
        "",
        "## Requested Intent",
        f"> {run.raw_intent}",
        "",
        "## Candidate Comparison",
        "",
        "| Rank | Candidate | Source | Eligible | Pass | Fail | Unknown | Intended Exposure | Ops |",
        "|---|---|---|---|---:|---:|---:|---|---:|",
    ]
    for c in run.candidates:
        rank_str = f"#{c.rank}" if c.rank else "—"
        lines.append(
            f"| {rank_str} | {c.title} (`{c.candidate_id}`) | {c.source} | "
            f"{'YES' if c.eligible else 'NO'} | {c.passed_checks}/{c.declared_checks} | "
            f"{c.failed_checks} | {c.unknown_checks} | "
            f"{c.intended_exposed_count}/{c.eligible_identities_count} | {c.operations_count} |"
        )

    failing = [chk for chk in run.checks if chk.status.value != "PASS"]
    lines.extend(["", f"## Observed Failure / Unknown Witnesses ({len(failing)} total)", ""])
    for chk in failing[:12]:
        lines.extend(
            [
                f"### `{chk.witness_id}` — {chk.candidate_id} / {chk.identity_id} ({chk.invariant_id})",
                f"- **Status**: `{chk.status.value}`",
                f"- **Traits**: `{chk.traits}`",
                f"- **Resolved Flags**: `{chk.resolved_flags}`",
                f"- **Expected**: {chk.expected}",
                f"- **Actual**: {chk.actual}",
                f"- **Code Reference**: `{chk.code_ref}`",
                f"- **Replay Command**: `{chk.replay_command}`",
                "",
            ]
        )

    lines.extend(
        [
            "## Runtime Metrics",
            f"- Flagsmith SDK evaluations: `{run.metrics.provider_evaluations}`",
            f"- Flagsmith Management reads / writes: `{run.metrics.management_reads}` / `{run.metrics.management_writes}`",
            f"- LLM calls: `{run.metrics.llm_calls}` | Total tokens: `{run.metrics.total_tokens}`",
            f"- Duration: `{run.metrics.duration_ms} ms`",
            "",
            "## Declared Limitations",
        ]
    )
    for lim in run.limitations:
        lines.append(f"- {lim}")
    return "\n".join(lines) + "\n"


router = APIRouter()


@router.get("/health")
def health(container: AppContainer = Depends(get_container)) -> dict[str, Any]:
    fs_health = container.provider.check_health()
    gemini_configured = bool(container.settings.gemini_api_key.get_secret_value())
    return {
        "status": "ok" if fs_health.connected else "degraded",
        "version": "0.1.0",
        "repo_revision": get_repo_revision(container.settings.repo_root),
        "flagsmith": {
            "connected": fs_health.connected,
            "management_host": fs_health.management_host,
            "sdk_host": fs_health.sdk_host,
            "project_id": fs_health.project_id,
            "project_name": fs_health.project_name,
            "sandbox": fs_health.sandbox.model_dump() if fs_health.sandbox else None,
            "target": fs_health.target.model_dump() if fs_health.target else None,
            "error": fs_health.error,
        },
        "llm": {
            "configured": gemini_configured,
            "provider": "google-genai",
            "model": container.settings.gemini_model,
        },
        "policy": {
            "demo_writes_enabled": container.settings.enable_demo_writes,
            "approval_ttl_seconds": container.settings.approval_ttl_seconds,
            "max_identities": container.settings.max_identities,
            "max_candidates": container.settings.max_candidates,
            "max_llm_calls": container.settings.max_llm_calls,
            "sandbox_differs_from_target": True,
        },
    }


@router.get("/v1/demo")
def get_demo_catalog(container: AppContainer = Depends(get_container)) -> dict[str, Any]:
    fs_health = container.provider.check_health()
    scenarios_out = []
    for sc in container.orchestrator.scenarios.values():
        scenarios_out.append(
            {
                "scenario_id": sc.scenario_id,
                "title": sc.title,
                "domain": sc.domain,
                "held_out": sc.held_out,
                "synthetic": sc.synthetic,
                "summary": sc.summary,
                "target_feature": sc.target_feature,
                "default_intent": sc.default_intent,
                "allowed_features": sc.allowed_features,
                "allowed_segments": sc.allowed_segments,
                "identity_count": len(sc.identities),
                "eligible_identity_count": sum(1 for i in sc.identities if i.eligible_for_feature),
                "invariants": [inv.model_dump() for inv in sc.invariants],
                "manifest_hash": sc.manifest_hash,
            }
        )

    live_snapshots: dict[str, Any] = {}
    parity: bool | None = None
    if fs_health.connected:
        try:
            all_demo_features = sorted(
                {f for sc in container.orchestrator.scenarios.values() for f in sc.allowed_features}
            )
            t_snap = container.provider.read_snapshot(EnvRole.TARGET, feature_names=all_demo_features)
            s_snap = container.provider.read_snapshot(EnvRole.SANDBOX, feature_names=all_demo_features)
            parity = t_snap.digest == s_snap.digest
            live_snapshots = {
                "target": t_snap.model_dump(),
                "sandbox": s_snap.model_dump(),
            }
        except Exception as exc:
            live_snapshots = {"error": container.settings.redact(str(exc))}

    return {
        "synthetic": True,
        "repo_revision": get_repo_revision(container.settings.repo_root),
        "runtime_model": container.settings.gemini_model,
        "demo_writes_enabled": container.settings.enable_demo_writes,
        "flagsmith": {
            "connected": fs_health.connected,
            "management_host": fs_health.management_host,
            "sdk_host": fs_health.sdk_host,
            "project_id": fs_health.project_id,
            "project_name": fs_health.project_name,
            "sandbox": fs_health.sandbox.model_dump() if fs_health.sandbox else None,
            "target": fs_health.target.model_dump() if fs_health.target else None,
            "error": fs_health.error,
        },
        "baseline_parity": parity,
        "live_snapshots": live_snapshots,
        "scenarios": scenarios_out,
    }


@router.get("/v1/runs")
def list_runs(
    limit: int = Query(default=25, ge=1, le=100),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    runs = container.repo.list_runs(limit=limit)
    return {"runs": [r.model_dump() for r in runs]}


@router.post("/v1/runs", status_code=202)
def create_run(
    body: CreateRunRequest,
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    try:
        run = container.orchestrator.create_and_start_run(
            scenario_id=body.scenario_id,
            raw_intent=body.intent,
            strategy=body.strategy,
            explicit_operations=body.explicit_operations,
            sync=False,
        )
        return {"run_id": run.run_id, "state": run.state.value, "run": run.model_dump()}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"code": "VALIDATION_ERROR", "message": str(exc)}) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "PROVIDER_UNAVAILABLE",
                "message": container.settings.redact(str(exc)),
            },
        ) from exc


@router.get("/v1/runs/{run_id}")
def get_run(run_id: str, container: AppContainer = Depends(get_container)) -> dict[str, Any]:
    run = container.repo.get_run(run_id)
    if not run:
        raise HTTPException(
            status_code=404, detail={"code": "RUN_NOT_FOUND", "message": f"Run '{run_id}' not found."}
        )
    return run.model_dump()


@router.get("/v1/runs/{run_id}/events")
def get_run_events(
    run_id: str,
    after: int = Query(default=0, ge=0),
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    run = container.repo.get_run(run_id)
    if not run:
        raise HTTPException(
            status_code=404, detail={"code": "RUN_NOT_FOUND", "message": f"Run '{run_id}' not found."}
        )
    events = container.repo.list_events(run_id, after_seq=after)
    return {
        "run_id": run_id,
        "state": run.state.value,
        "events": [e.model_dump() for e in events],
        "last_seq": events[-1].seq if events else after,
    }


@router.post("/v1/runs/{run_id}/approve")
def approve_apply(
    run_id: str,
    body: ApproveApplyRequest,
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    try:
        approval = container.approvals.approve_apply(
            run_id=run_id,
            candidate_id=body.candidate_id,
            evidence_digest=body.evidence_digest,
            expected_target_digest=body.expected_target_digest,
            approved_by=body.approved_by,
        )
        return approval.model_dump()
    except ApprovalError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": container.settings.redact(exc.message)},
        ) from exc


@router.post("/v1/runs/{run_id}/apply")
def apply_change(
    run_id: str,
    body: ExecuteMutationRequest,
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    try:
        run, op = container.approvals.apply_approved_change(
            run_id=run_id,
            approval_id=body.approval_id,
            idempotency_key=body.idempotency_key,
        )
        return {"run": run.model_dump(), "operation": op.model_dump()}
    except ApprovalError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": container.settings.redact(exc.message)},
        ) from exc


@router.post("/v1/runs/{run_id}/rollback/approve")
def approve_rollback(
    run_id: str,
    body: ApproveRollbackRequest,
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    try:
        approval = container.approvals.approve_rollback(
            run_id=run_id,
            expected_current_digest=body.expected_current_digest,
            approved_by=body.approved_by,
        )
        return approval.model_dump()
    except ApprovalError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": container.settings.redact(exc.message)},
        ) from exc


@router.post("/v1/runs/{run_id}/rollback")
def execute_rollback(
    run_id: str,
    body: ExecuteMutationRequest,
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    try:
        run, op = container.approvals.execute_rollback(
            run_id=run_id,
            approval_id=body.approval_id,
            idempotency_key=body.idempotency_key,
        )
        return {"run": run.model_dump(), "operation": op.model_dump()}
    except ApprovalError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": container.settings.redact(exc.message)},
        ) from exc


@router.post("/v1/runs/{run_id}/reconcile")
def reconcile_run(run_id: str, container: AppContainer = Depends(get_container)) -> dict[str, Any]:
    try:
        run = container.approvals.reconcile_unknown_state(run_id)
        return run.model_dump()
    except ApprovalError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": container.settings.redact(exc.message)},
        ) from exc


@router.get("/v1/runs/{run_id}/report")
def export_report(
    run_id: str,
    format: Literal["json", "markdown"] = Query(default="json"),
    container: AppContainer = Depends(get_container),
) -> Any:
    run = container.repo.get_run(run_id)
    if not run:
        raise HTTPException(
            status_code=404, detail={"code": "RUN_NOT_FOUND", "message": f"Run '{run_id}' not found."}
        )
    if format == "markdown":
        md = container.settings.redact(_render_markdown_report(run))
        return PlainTextResponse(content=md, media_type="text/markdown; charset=utf-8")

    payload = container.settings.redact_obj(
        {
            "schema_version": "flagwitness.report.v1",
            "synthetic": True,
            "run": run.model_dump(),
            "events": [e.model_dump() for e in container.repo.list_events(run_id)],
        }
    )
    return payload


@router.post("/v1/demo/reset")
def reset_demo_environments(
    body: ResetDemoRequest,
    container: AppContainer = Depends(get_container),
) -> dict[str, Any]:
    expected_phrase = "RESET SANDBOX" if body.scope == "sandbox" else "RESET DEMO BASELINE"
    if body.confirm_phrase.strip().upper() != expected_phrase:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "CONFIRMATION_REQUIRED",
                "message": f"Type '{expected_phrase}' to confirm baseline reset.",
            },
        )
    if body.scope == "both" and not container.settings.enable_demo_writes:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "DEMO_WRITES_DISABLED",
                "message": "Resetting fw-target requires FLAGWITNESS_ENABLE_DEMO_WRITES=true.",
            },
        )
    if not isinstance(container.provider, LiveFlagsmithProvider):
        raise HTTPException(
            status_code=400,
            detail={"code": "UNSUPPORTED_PROVIDER", "message": "Demo reset requires live Flagsmith provider."},
        )

    seed = load_seed_manifest(container.settings.repo_root)
    roles = [EnvRole.SANDBOX] if body.scope == "sandbox" else [EnvRole.SANDBOX, EnvRole.TARGET]
    result = container.provider.seed_from_manifest(seed, env_roles=roles)
    return {"reset": True, "scope": body.scope, **result}
