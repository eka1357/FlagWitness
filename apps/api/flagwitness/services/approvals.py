"""Human approval, verified apply, rollback, and reconciliation service."""

from __future__ import annotations

import threading
import uuid
from datetime import UTC, datetime, timedelta

from flagwitness.config import Settings
from flagwitness.domain.digest import compute_operations_digest
from flagwitness.domain.models import (
    ApprovalRecord,
    CheckResult,
    CheckStatus,
    EnvRole,
    OperationExecutionRecord,
    RunDetail,
    RunState,
    ScenarioManifest,
    utc_now_iso,
)
from flagwitness.fixtures_loader import load_scenarios
from flagwitness.integrations.flagsmith import (
    AmbiguousWriteError,
    DriftDetectedError,
    FlagProvider,
)
from flagwitness.persistence.database import RunRepository
from flagwitness.runner.executor import RestrictedFixtureRunner


class ApprovalError(RuntimeError):
    """Typed approval/apply HTTP-mappable error."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


class ApprovalService:
    """Enforces single-writer target lock, exact-digest one-use approvals, apply & rollback."""

    def __init__(
        self,
        settings: Settings,
        repo: RunRepository,
        provider: FlagProvider,
        runner: RestrictedFixtureRunner | None = None,
        scenarios: dict[str, ScenarioManifest] | None = None,
    ) -> None:
        self.settings = settings
        self.repo = repo
        self.provider = provider
        self.runner = runner or RestrictedFixtureRunner(settings.repo_root)
        self.scenarios = scenarios or load_scenarios(settings.repo_root)
        self._target_lock = threading.Lock()

    def approve_apply(
        self,
        run_id: str,
        candidate_id: str,
        evidence_digest: str,
        expected_target_digest: str,
        approved_by: str = "local-reviewer",
    ) -> ApprovalRecord:
        run = self.repo.get_run(run_id)
        if not run:
            raise ApprovalError(404, "RUN_NOT_FOUND", f"Run '{run_id}' not found.")
        if run.state not in (RunState.REVIEW_READY, RunState.APPROVED):
            raise ApprovalError(
                409,
                "INVALID_RUN_STATE",
                f"Run is in state '{run.state.value}'; must be REVIEW_READY to approve.",
            )
        if not run.evidence_digest or run.evidence_digest != evidence_digest:
            raise ApprovalError(
                409,
                "EVIDENCE_DIGEST_MISMATCH",
                "Provided evidence_digest does not match stored run evidence.",
            )
        if not run.baseline_digest or run.baseline_digest != expected_target_digest:
            raise ApprovalError(
                409,
                "TARGET_DIGEST_MISMATCH",
                "Provided expected_target_digest does not match reviewed baseline digest.",
            )

        candidate = next((c for c in run.candidates if c.candidate_id == candidate_id), None)
        if not candidate:
            raise ApprovalError(400, "CANDIDATE_NOT_FOUND", f"Candidate '{candidate_id}' not found.")
        if not candidate.eligible:
            raise ApprovalError(
                403,
                "CANDIDATE_INELIGIBLE",
                f"Candidate '{candidate_id}' is not eligible for approval: {'; '.join(candidate.ineligibility_reasons)}",
            )

        scenario = self.scenarios[run.scenario_id]
        live_target = self.provider.read_snapshot(
            EnvRole.TARGET, feature_names=scenario.allowed_features
        )
        if live_target.digest != expected_target_digest:
            self.repo.update_run_fields(
                run_id,
                state=RunState.BLOCKED,
                blocking_reason=(
                    f"Target '{live_target.env_name}' drifted before approval "
                    f"(expected {expected_target_digest[:12]}, live {live_target.digest[:12]})."
                ),
            )
            raise ApprovalError(
                409,
                "TARGET_DRIFT_DETECTED",
                f"Demo target '{live_target.env_name}' changed since review; re-run investigation before approving.",
            )

        now = datetime.now(UTC)
        expires = now + timedelta(seconds=self.settings.approval_ttl_seconds)
        approval = ApprovalRecord(
            approval_id=f"apr-{uuid.uuid4().hex[:12]}",
            run_id=run_id,
            kind="apply",
            candidate_id=candidate.candidate_id,
            target_env_numeric_id=run.target_env_numeric_id,
            target_env_name=run.target_env_name,
            evidence_digest=run.evidence_digest,
            expected_target_digest=expected_target_digest,
            operations_digest=candidate.operations_digest,
            operations=candidate.operations,
            inverse_operations=candidate.inverse_operations,
            approved_by=approved_by,
            created_at=now.isoformat().replace("+00:00", "Z"),
            expires_at=expires.isoformat().replace("+00:00", "Z"),
        )
        self.repo.save_approval(approval)
        self.repo.update_run_fields(run_id, state=RunState.APPROVED)
        self.repo.append_event(
            run_id,
            "apply_approved",
            RunState.APPROVED.value,
            f"Human approval {approval.approval_id} recorded for '{candidate.title}' on {run.target_env_name} (expires in {self.settings.approval_ttl_seconds}s).",
            {
                "approval_id": approval.approval_id,
                "candidate_id": candidate.candidate_id,
                "operations_digest": approval.operations_digest,
            },
        )
        return approval

    def apply_approved_change(
        self,
        run_id: str,
        approval_id: str,
        idempotency_key: str,
    ) -> tuple[RunDetail, OperationExecutionRecord]:
        if not idempotency_key.strip():
            raise ApprovalError(400, "MISSING_IDEMPOTENCY_KEY", "idempotency_key is required.")

        # Idempotent replay check before taking write lock or consuming approval
        existing_op = self.repo.get_operation_by_idempotency_key(idempotency_key)
        if existing_op is not None:
            if existing_op.run_id != run_id or existing_op.kind != "apply":
                raise ApprovalError(
                    409,
                    "IDEMPOTENCY_KEY_CONFLICT",
                    "Idempotency key already used for a different run or operation.",
                )
            run = self.repo.get_run(run_id)
            assert run is not None
            return run, existing_op

        if not self.settings.enable_demo_writes:
            raise ApprovalError(
                403,
                "DEMO_WRITES_DISABLED",
                "Target environment writes are disabled (FLAGWITNESS_ENABLE_DEMO_WRITES=false). Enable locally only after policy verification.",
            )

        with self._target_lock:
            run = self.repo.get_run(run_id)
            if not run:
                raise ApprovalError(404, "RUN_NOT_FOUND", f"Run '{run_id}' not found.")
            if run.state == RunState.WRITE_UNKNOWN:
                raise ApprovalError(
                    409,
                    "RECONCILIATION_REQUIRED",
                    "Previous write state is WRITE_UNKNOWN; reconcile live target before any new write.",
                )
            if run.state != RunState.APPROVED:
                raise ApprovalError(
                    409,
                    "INVALID_RUN_STATE",
                    f"Run must be APPROVED before apply (current: {run.state.value}).",
                )

            approval = self.repo.get_approval(approval_id)
            if not approval or approval.run_id != run_id or approval.kind != "apply":
                raise ApprovalError(403, "INVALID_APPROVAL", "Approval token not found for this run.")
            if approval.used_at is not None:
                raise ApprovalError(409, "APPROVAL_ALREADY_USED", "One-use approval has already been consumed.")

            now_iso = utc_now_iso()
            if approval.expires_at <= now_iso:
                raise ApprovalError(409, "APPROVAL_EXPIRED", "Approval has expired; create a fresh approval.")

            candidate = next(
                (c for c in run.candidates if c.candidate_id == approval.candidate_id), None
            )
            if not candidate or candidate.operations_digest != approval.operations_digest:
                raise ApprovalError(
                    409, "DIFF_MISMATCH", "Approved operations digest no longer matches candidate."
                )

            scenario = self.scenarios[run.scenario_id]
            live_before = self.provider.read_snapshot(
                EnvRole.TARGET, feature_names=scenario.allowed_features
            )
            if live_before.digest != approval.expected_target_digest:
                self.repo.update_run_fields(
                    run_id,
                    state=RunState.BLOCKED,
                    blocking_reason=(
                        f"Target '{live_before.env_name}' drifted before apply "
                        f"(expected {approval.expected_target_digest[:12]}, live {live_before.digest[:12]})."
                    ),
                )
                raise ApprovalError(
                    409,
                    "TARGET_DRIFT_DETECTED",
                    f"Target '{live_before.env_name}' changed since approval; refusing mutation.",
                )

            # Atomically consume one-use approval
            if not self.repo.consume_approval_atomically(approval_id, now_iso):
                raise ApprovalError(
                    409, "APPROVAL_CONSUME_FAILED", "Approval was already used or expired."
                )

            # Persist operation record BEFORE external mutation
            op_record = OperationExecutionRecord(
                idempotency_key=idempotency_key,
                run_id=run_id,
                approval_id=approval_id,
                kind="apply",
                state="STARTED",
                before_digest=live_before.digest,
                started_at=now_iso,
            )
            self.repo.create_operation_record(op_record)
            self.repo.update_run_fields(run_id, state=RunState.APPLYING)
            self.repo.append_event(
                run_id,
                "target_applying",
                RunState.APPLYING.value,
                f"Applying {len(approval.operations)} approved operation(s) to demo target '{run.target_env_name}'.",
                {"approval_id": approval_id, "idempotency_key": idempotency_key},
            )

            identities = scenario.identities[: self.settings.max_identities]
            try:
                after_snap = self.provider.apply_operations(
                    env_role=EnvRole.TARGET,
                    operations=approval.operations,
                    expected_digest=approval.expected_target_digest,
                    feature_scope=scenario.allowed_features,
                    sentinel_identities=identities,
                )
            except DriftDetectedError as exc:
                msg = self.settings.redact(str(exc))
                self.repo.update_operation_record(idempotency_key, "FAILED", error_message=msg)
                self.repo.update_run_fields(run_id, state=RunState.BLOCKED, blocking_reason=msg)
                self.repo.append_event(run_id, "apply_blocked", RunState.BLOCKED.value, msg)
                raise ApprovalError(409, "TARGET_DRIFT_DETECTED", msg) from exc
            except AmbiguousWriteError as exc:
                msg = self.settings.redact(str(exc))
                self.repo.update_operation_record(idempotency_key, "WRITE_UNKNOWN", error_message=msg)
                self.repo.update_run_fields(
                    run_id, state=RunState.WRITE_UNKNOWN, blocking_reason=msg
                )
                self.repo.append_event(run_id, "write_unknown", RunState.WRITE_UNKNOWN.value, msg)
                raise ApprovalError(503, "WRITE_UNKNOWN", msg) from exc
            except Exception as exc:
                msg = self.settings.redact(str(exc))
                self.repo.update_operation_record(idempotency_key, "FAILED", error_message=msg)
                self.repo.update_run_fields(run_id, state=RunState.FAILED, blocking_reason=msg)
                self.repo.append_event(run_id, "apply_failed", RunState.FAILED.value, msg)
                raise ApprovalError(503, "APPLY_FAILED", msg) from exc

            # VERIFYING: live Flagsmith SDK + fixture runner against target environment
            self.repo.save_snapshot(run_id, "post_apply_target", after_snap)
            self.repo.update_run_fields(
                run_id, state=RunState.VERIFYING, post_apply_digest=after_snap.digest
            )
            self.repo.append_event(
                run_id,
                "target_verifying",
                RunState.VERIFYING.value,
                f"Verifying live Flagsmith evaluation on '{run.target_env_name}' ({len(identities)} synthetic identities).",
                {"post_apply_digest": after_snap.digest},
            )

            resolutions = self.provider.resolve_identities(
                EnvRole.TARGET, identities, scenario.allowed_features
            )
            verify_checks: list[CheckResult] = self.runner.execute_batch(
                scenario, f"verify-{candidate.candidate_id}", resolutions
            )
            verify_failed = sum(1 for c in verify_checks if c.status == CheckStatus.FAIL)
            verify_unknown = sum(1 for c in verify_checks if c.status == CheckStatus.UNKNOWN)
            digest_ok = (
                candidate.resulting_digest is None
                or after_snap.digest == candidate.resulting_digest
            )
            verified = verify_failed == 0 and verify_unknown == 0 and digest_ok

            if verified:
                self.repo.update_operation_record(
                    idempotency_key,
                    "SUCCEEDED",
                    after_digest=after_snap.digest,
                    verification_passed=True,
                )
                self.repo.update_run_fields(
                    run_id,
                    state=RunState.APPLIED,
                    post_apply_digest=after_snap.digest,
                    post_apply_checks=verify_checks,
                    blocking_reason=None,
                )
                self.repo.append_event(
                    run_id,
                    "target_applied_verified",
                    RunState.APPLIED.value,
                    f"Applied & verified on '{run.target_env_name}': {len(verify_checks)}/{len(verify_checks)} checks passed (digest {after_snap.digest[:12]}).",
                    {"post_apply_digest": after_snap.digest},
                )
            else:
                reason = (
                    f"Post-apply verification diverged on '{run.target_env_name}': "
                    f"{verify_failed} failed, {verify_unknown} unknown, digest_match={digest_ok}. "
                    "Further writes blocked; review rollback immediately."
                )
                self.repo.update_operation_record(
                    idempotency_key,
                    "FAILED",
                    after_digest=after_snap.digest,
                    verification_passed=False,
                    error_message=reason,
                )
                self.repo.update_run_fields(
                    run_id,
                    state=RunState.ROLLBACK_REVIEW,
                    post_apply_digest=after_snap.digest,
                    post_apply_checks=verify_checks,
                    blocking_reason=reason,
                )
                self.repo.append_event(
                    run_id,
                    "post_apply_verification_failed",
                    RunState.ROLLBACK_REVIEW.value,
                    reason,
                )

            updated_run = self.repo.get_run(run_id)
            updated_op = self.repo.get_operation_by_idempotency_key(idempotency_key)
            assert updated_run is not None and updated_op is not None
            return updated_run, updated_op

    def approve_rollback(
        self,
        run_id: str,
        expected_current_digest: str,
        approved_by: str = "local-reviewer",
    ) -> ApprovalRecord:
        run = self.repo.get_run(run_id)
        if not run:
            raise ApprovalError(404, "RUN_NOT_FOUND", f"Run '{run_id}' not found.")
        if run.state not in (RunState.APPLIED, RunState.ROLLBACK_REVIEW):
            raise ApprovalError(
                409,
                "INVALID_RUN_STATE",
                f"Run is in state '{run.state.value}'; must be APPLIED or ROLLBACK_REVIEW to approve rollback.",
            )
        if not run.post_apply_digest or run.post_apply_digest != expected_current_digest:
            raise ApprovalError(
                409,
                "CURRENT_DIGEST_MISMATCH",
                "Expected current digest does not match recorded post-apply digest.",
            )

        apply_approval = next(
            (a for a in reversed(run.approvals) if a.kind == "apply" and a.used_at is not None),
            None,
        )
        if not apply_approval:
            raise ApprovalError(
                409, "NO_APPLIED_CHANGE", "No executed apply record found to invert."
            )

        scenario = self.scenarios[run.scenario_id]
        live_target = self.provider.read_snapshot(
            EnvRole.TARGET, feature_names=scenario.allowed_features
        )
        if live_target.digest != expected_current_digest:
            raise ApprovalError(
                409,
                "ROLLBACK_DRIFT_DETECTED",
                f"Demo target '{live_target.env_name}' drifted since apply (expected {expected_current_digest[:12]}, live {live_target.digest[:12]}). Reconcile before rollback.",
            )

        now = datetime.now(UTC)
        expires = now + timedelta(seconds=self.settings.approval_ttl_seconds)
        rollback_approval = ApprovalRecord(
            approval_id=f"rba-{uuid.uuid4().hex[:12]}",
            run_id=run_id,
            kind="rollback",
            candidate_id=apply_approval.candidate_id,
            target_env_numeric_id=run.target_env_numeric_id,
            target_env_name=run.target_env_name,
            evidence_digest=run.evidence_digest or "",
            expected_target_digest=expected_current_digest,
            operations_digest=compute_operations_digest(apply_approval.inverse_operations),
            operations=apply_approval.inverse_operations,
            inverse_operations=apply_approval.operations,
            approved_by=approved_by,
            created_at=now.isoformat().replace("+00:00", "Z"),
            expires_at=expires.isoformat().replace("+00:00", "Z"),
        )
        self.repo.save_approval(rollback_approval)
        self.repo.update_run_fields(run_id, state=RunState.ROLLBACK_REVIEW)
        self.repo.append_event(
            run_id,
            "rollback_approved",
            RunState.ROLLBACK_REVIEW.value,
            f"Human rollback approval {rollback_approval.approval_id} recorded for '{run.target_env_name}'.",
            {"approval_id": rollback_approval.approval_id},
        )
        return rollback_approval

    def execute_rollback(
        self,
        run_id: str,
        approval_id: str,
        idempotency_key: str,
    ) -> tuple[RunDetail, OperationExecutionRecord]:
        if not idempotency_key.strip():
            raise ApprovalError(400, "MISSING_IDEMPOTENCY_KEY", "idempotency_key is required.")

        existing_op = self.repo.get_operation_by_idempotency_key(idempotency_key)
        if existing_op is not None:
            if existing_op.run_id != run_id or existing_op.kind != "rollback":
                raise ApprovalError(
                    409,
                    "IDEMPOTENCY_KEY_CONFLICT",
                    "Idempotency key already used for a different run or operation.",
                )
            run = self.repo.get_run(run_id)
            assert run is not None
            return run, existing_op

        if not self.settings.enable_demo_writes:
            raise ApprovalError(
                403,
                "DEMO_WRITES_DISABLED",
                "Target environment writes are disabled (FLAGWITNESS_ENABLE_DEMO_WRITES=false).",
            )

        with self._target_lock:
            run = self.repo.get_run(run_id)
            if not run:
                raise ApprovalError(404, "RUN_NOT_FOUND", f"Run '{run_id}' not found.")
            if run.state != RunState.ROLLBACK_REVIEW:
                raise ApprovalError(
                    409,
                    "INVALID_RUN_STATE",
                    f"Run must be in ROLLBACK_REVIEW to execute rollback (current: {run.state.value}).",
                )

            approval = self.repo.get_approval(approval_id)
            if not approval or approval.run_id != run_id or approval.kind != "rollback":
                raise ApprovalError(403, "INVALID_APPROVAL", "Rollback approval not found.")
            if approval.used_at is not None:
                raise ApprovalError(409, "APPROVAL_ALREADY_USED", "Rollback approval already used.")
            now_iso = utc_now_iso()
            if approval.expires_at <= now_iso:
                raise ApprovalError(409, "APPROVAL_EXPIRED", "Rollback approval expired.")

            scenario = self.scenarios[run.scenario_id]
            live_before = self.provider.read_snapshot(
                EnvRole.TARGET, feature_names=scenario.allowed_features
            )
            if live_before.digest != approval.expected_target_digest:
                raise ApprovalError(
                    409,
                    "ROLLBACK_DRIFT_DETECTED",
                    f"Target '{live_before.env_name}' drifted before rollback; refusing overwrite.",
                )

            if not self.repo.consume_approval_atomically(approval_id, now_iso):
                raise ApprovalError(409, "APPROVAL_CONSUME_FAILED", "Could not consume rollback approval.")

            op_rec = OperationExecutionRecord(
                idempotency_key=idempotency_key,
                run_id=run_id,
                approval_id=approval_id,
                kind="rollback",
                state="STARTED",
                before_digest=live_before.digest,
                started_at=now_iso,
            )
            self.repo.create_operation_record(op_rec)
            self.repo.update_run_fields(run_id, state=RunState.ROLLING_BACK)
            self.repo.append_event(
                run_id,
                "rollback_executing",
                RunState.ROLLING_BACK.value,
                f"Executing {len(approval.operations)} inverse operation(s) on '{run.target_env_name}'.",
            )

            identities = scenario.identities[: self.settings.max_identities]
            try:
                restored_snap = self.provider.apply_operations(
                    env_role=EnvRole.TARGET,
                    operations=approval.operations,
                    expected_digest=approval.expected_target_digest,
                    feature_scope=scenario.allowed_features,
                    sentinel_identities=identities,
                )
            except AmbiguousWriteError as exc:
                msg = self.settings.redact(str(exc))
                self.repo.update_operation_record(idempotency_key, "WRITE_UNKNOWN", error_message=msg)
                self.repo.update_run_fields(
                    run_id, state=RunState.WRITE_UNKNOWN, blocking_reason=msg
                )
                self.repo.append_event(run_id, "rollback_unknown", RunState.WRITE_UNKNOWN.value, msg)
                raise ApprovalError(503, "WRITE_UNKNOWN", msg) from exc
            except Exception as exc:
                msg = self.settings.redact(str(exc))
                self.repo.update_operation_record(idempotency_key, "FAILED", error_message=msg)
                self.repo.update_run_fields(
                    run_id, state=RunState.ROLLBACK_FAILED, blocking_reason=msg
                )
                self.repo.append_event(run_id, "rollback_failed", RunState.ROLLBACK_FAILED.value, msg)
                raise ApprovalError(503, "ROLLBACK_FAILED", msg) from exc

            self.repo.save_snapshot(run_id, "post_rollback_target", restored_snap)
            resolutions = self.provider.resolve_identities(
                EnvRole.TARGET, identities, scenario.allowed_features
            )
            rb_checks = self.runner.execute_batch(scenario, "rollback-verify", resolutions)
            rb_failed = sum(1 for c in rb_checks if c.status == CheckStatus.FAIL)
            rb_unknown = sum(1 for c in rb_checks if c.status == CheckStatus.UNKNOWN)
            digest_restored = restored_snap.digest == run.baseline_digest

            if digest_restored and rb_failed == 0 and rb_unknown == 0:
                self.repo.update_operation_record(
                    idempotency_key,
                    "SUCCEEDED",
                    after_digest=restored_snap.digest,
                    verification_passed=True,
                )
                self.repo.update_run_fields(
                    run_id,
                    state=RunState.ROLLED_BACK,
                    post_rollback_checks=rb_checks,
                    blocking_reason=None,
                )
                self.repo.append_event(
                    run_id,
                    "rollback_verified",
                    RunState.ROLLED_BACK.value,
                    f"Rollback verified on '{run.target_env_name}': exact baseline digest {restored_snap.digest[:12]} restored and {len(rb_checks)}/{len(rb_checks)} checks passed.",
                )
            else:
                reason = (
                    f"Rollback verification failed: digest_restored={digest_restored} "
                    f"(got {restored_snap.digest[:12]}, expected {(run.baseline_digest or '')[:12]}), "
                    f"failed={rb_failed}, unknown={rb_unknown}."
                )
                self.repo.update_operation_record(
                    idempotency_key,
                    "FAILED",
                    after_digest=restored_snap.digest,
                    verification_passed=False,
                    error_message=reason,
                )
                self.repo.update_run_fields(
                    run_id,
                    state=RunState.ROLLBACK_FAILED,
                    post_rollback_checks=rb_checks,
                    blocking_reason=reason,
                )
                self.repo.append_event(
                    run_id, "rollback_failed", RunState.ROLLBACK_FAILED.value, reason
                )

            updated_run = self.repo.get_run(run_id)
            updated_op = self.repo.get_operation_by_idempotency_key(idempotency_key)
            assert updated_run is not None and updated_op is not None
            return updated_run, updated_op

    def reconcile_unknown_state(self, run_id: str) -> RunDetail:
        """Read fresh live target snapshot to resolve WRITE_UNKNOWN without blind mutation."""
        run = self.repo.get_run(run_id)
        if not run:
            raise ApprovalError(404, "RUN_NOT_FOUND", f"Run '{run_id}' not found.")
        scenario = self.scenarios[run.scenario_id]
        live = self.provider.read_snapshot(EnvRole.TARGET, feature_names=scenario.allowed_features)
        self.repo.save_snapshot(run_id, "reconcile_target", live)

        if live.digest == run.baseline_digest:
            new_state = RunState.REVIEW_READY
            msg = f"Reconciliation confirmed '{live.env_name}' still matches baseline digest {live.digest[:12]}."
            self.repo.update_run_fields(run_id, state=new_state, blocking_reason=None)
        else:
            new_state = RunState.ROLLBACK_REVIEW
            msg = (
                f"Reconciliation read live digest {live.digest[:12]} on '{live.env_name}' "
                f"(differs from baseline {(run.baseline_digest or '')[:12]}). Review rollback or fresh run."
            )
            self.repo.update_run_fields(
                run_id,
                state=new_state,
                post_apply_digest=live.digest,
                blocking_reason=msg,
            )
        self.repo.append_event(run_id, "reconciled", new_state.value, msg, {"live_digest": live.digest})
        updated = self.repo.get_run(run_id)
        assert updated is not None
        return updated
