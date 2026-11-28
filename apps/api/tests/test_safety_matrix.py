"""Unit safety regression matrix covering all 13 mandatory guardrails (docs/TESTING.md).

Uses an explicit in-memory FakeFlagProvider (unit test ONLY; never presented as live).
"""

from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from flagwitness.config import Settings, load_settings
from flagwitness.domain.digest import compute_snapshot_digest
from flagwitness.domain.models import (
    EnvironmentInfo,
    EnvironmentSnapshot,
    EnvRole,
    FeatureConfig,
    FixtureIdentitySpec,
    FlagOperation,
    IdentityResolution,
    OperationAction,
    ResolvedFlag,
    RunState,
    SegmentCondition,
    SegmentDefinition,
    SegmentOverrideState,
    SegmentRule,
    StrategyKind,
)
from flagwitness.fixtures_loader import load_seed_manifest
from flagwitness.integrations.flagsmith import (
    AmbiguousWriteError,
    DriftDetectedError,
    ProviderHealth,
    ProviderStats,
    predict_feature_enabled_for_traits,
)
from flagwitness.persistence.database import RunRepository
from flagwitness.services.approvals import ApprovalError, ApprovalService
from flagwitness.services.orchestrator import RunOrchestrator

REPO_ROOT = Path(__file__).resolve().parents[3]


def _make_fake_segments_and_features() -> tuple[list[SegmentDefinition], dict[str, FeatureConfig]]:
    seed = load_seed_manifest(REPO_ROOT)
    segments: list[SegmentDefinition] = []
    seg_id_by_name: dict[str, int] = {}
    for idx, s in enumerate(seed["segments"], start=100):
        seg_id_by_name[s["name"]] = idx
        rules = []
        for r in s["rules"]:
            nested = [
                SegmentRule(
                    type=nr["type"],
                    conditions=[SegmentCondition(**c) for c in nr.get("conditions", [])],
                )
                for nr in r.get("rules", [])
            ]
            rules.append(SegmentRule(type=r["type"], rules=nested))
        segments.append(
            SegmentDefinition(
                segment_id=idx,
                name=s["name"],
                description=s.get("description", ""),
                rules=rules,
            )
        )

    features: dict[str, FeatureConfig] = {}
    for idx, f in enumerate(seed["features"], start=200):
        ovs = [
            SegmentOverrideState(
                segment_id=seg_id_by_name[ov["segment_name"]],
                segment_name=ov["segment_name"],
                priority=ov.get("priority", 0),
                enabled=ov["enabled"],
            )
            for ov in f.get("segment_overrides", [])
        ]
        features[f["name"]] = FeatureConfig(
            feature_id=idx,
            name=f["name"],
            enabled=f["default_enabled"],
            segment_overrides=ovs,
        )
    return segments, features


class FakeFlagProvider:
    """In-memory deterministic FlagProvider strictly for unit safety regression tests."""

    def __init__(self) -> None:
        self.stats = ProviderStats()
        segs, feats = _make_fake_segments_and_features()
        self.segments = segs
        self.envs: dict[EnvRole, dict[str, FeatureConfig]] = {
            EnvRole.SANDBOX: deepcopy(feats),
            EnvRole.TARGET: deepcopy(feats),
        }
        self.fail_resolve_flag: str | None = None
        self.raise_ambiguous_on_target_write: bool = False
        self.target_corrupt_after_apply: bool = False
        self.target_write_count: int = 0

    def check_health(self) -> ProviderHealth:
        return ProviderHealth(
            connected=True,
            management_host="unit.fake.local",
            sdk_host="unit.fake.local",
            project_id=999,
            project_name="UnitFake",
            sandbox=self.get_environment_info(EnvRole.SANDBOX),
            target=self.get_environment_info(EnvRole.TARGET),
        )

    def get_environment_info(self, env_role: EnvRole) -> EnvironmentInfo:
        return EnvironmentInfo(
            role=env_role,
            env_numeric_id=1 if env_role == EnvRole.SANDBOX else 2,
            name="fw-sandbox" if env_role == EnvRole.SANDBOX else "fw-target",
            project_id=999,
            project_name="UnitFake",
        )

    def read_snapshot(
        self, env_role: EnvRole, feature_names: list[str] | None = None
    ) -> EnvironmentSnapshot:
        self.stats.management_reads += 1
        feats = [
            f
            for name, f in sorted(self.envs[env_role].items())
            if feature_names is None or name in feature_names
        ]
        digest = compute_snapshot_digest(feats, self.segments)
        info = self.get_environment_info(env_role)
        return EnvironmentSnapshot(
            env_role=env_role,
            env_numeric_id=info.env_numeric_id,
            env_name=info.name,
            project_id=999,
            features=deepcopy(feats),
            segments=deepcopy(self.segments),
            digest=digest,
        )

    def apply_operations(
        self,
        env_role: EnvRole,
        operations: list[FlagOperation],
        expected_digest: str | None = None,
        feature_scope: list[str] | None = None,
        sentinel_identities: list[FixtureIdentitySpec] | None = None,
    ) -> EnvironmentSnapshot:
        before = self.read_snapshot(env_role, feature_names=feature_scope)
        if expected_digest is not None and before.digest != expected_digest:
            raise DriftDetectedError("Fake provider detected drift before write.")
        if env_role == EnvRole.TARGET and self.raise_ambiguous_on_target_write:
            raise AmbiguousWriteError("Simulated timeout after sending target mutation.")

        self.stats.management_writes += 1
        if env_role == EnvRole.TARGET:
            self.target_write_count += 1
        seg_by_name = {s.name: s for s in self.segments}
        env_feats = self.envs[env_role]

        for op in operations:
            cur = env_feats[op.feature_name]
            ovs = {ov.segment_name: ov for ov in cur.segment_overrides}
            new_enabled = cur.enabled
            if op.action == OperationAction.SET_DEFAULT:
                assert op.enabled is not None
                new_enabled = op.enabled
            elif op.action == OperationAction.UPSERT_SEGMENT_OVERRIDE:
                assert op.segment_name is not None and op.enabled is not None
                seg = seg_by_name[op.segment_name]
                ovs[op.segment_name] = SegmentOverrideState(
                    segment_id=seg.segment_id,
                    segment_name=seg.name,
                    priority=op.priority if op.priority is not None else len(ovs),
                    enabled=op.enabled,
                )
            elif op.action == OperationAction.DELETE_SEGMENT_OVERRIDE:
                assert op.segment_name is not None
                ovs.pop(op.segment_name, None)

            norm = [
                SegmentOverrideState(
                    segment_id=ov.segment_id,
                    segment_name=ov.segment_name,
                    priority=i,
                    enabled=ov.enabled,
                )
                for i, ov in enumerate(sorted(ovs.values(), key=lambda o: (o.priority, o.segment_name)))
            ]
            env_feats[op.feature_name] = cur.model_copy(
                update={"enabled": new_enabled, "segment_overrides": norm}
            )

        if env_role == EnvRole.TARGET and self.target_corrupt_after_apply:
            # Force target to a broken state (enable new_checkout globally without override)
            cur = env_feats["new_checkout"]
            env_feats["new_checkout"] = cur.model_copy(update={"enabled": True, "segment_overrides": []})

        return self.read_snapshot(env_role, feature_names=feature_scope)

    def resolve_identities(
        self,
        env_role: EnvRole,
        identities: list[FixtureIdentitySpec],
        required_flags: list[str],
    ) -> list[IdentityResolution]:
        seg_by_name = {s.name: s for s in self.segments}
        env_feats = self.envs[env_role]
        out: list[IdentityResolution] = []
        for ident in identities:
            self.stats.provider_evaluations += 1
            if self.fail_resolve_flag:
                out.append(
                    IdentityResolution(
                        identity_id=ident.identity_id,
                        traits=ident.traits,
                        flags={},
                        ok=False,
                        error=f"Simulated missing flag {self.fail_resolve_flag}",
                    )
                )
                continue
            resolved: dict[str, ResolvedFlag] = {}
            for fname in required_flags:
                feat = env_feats[fname]
                enabled = predict_feature_enabled_for_traits(feat, seg_by_name, ident.traits)
                resolved[fname] = ResolvedFlag(name=fname, enabled=enabled)
            out.append(
                IdentityResolution(
                    identity_id=ident.identity_id,
                    traits=ident.traits,
                    flags=resolved,
                    ok=True,
                )
            )
        return out


def _make_settings(tmp_path: Path, enable_writes: bool = True, ttl: int = 300) -> Settings:
    return load_settings(
        override_env={
            "FLAGSMITH_PROJECT_ID": "999",
            "FLAGSMITH_TARGET_ENV_ID": "fake-target-key-111",
            "FLAGSMITH_SANDBOX_ENV_ID": "fake-sandbox-key-222",
            "FLAGSMITH_TARGET_SDK_KEY": "fake-target-sdk-111",
            "FLAGSMITH_SANDBOX_SDK_KEY": "fake-sandbox-sdk-222",
            "GEMINI_API_KEY": "",
            "FLAGWITNESS_ENABLE_DEMO_WRITES": "true" if enable_writes else "false",
            "FLAGWITNESS_DB_PATH": str(tmp_path / "test.sqlite3"),
            "FLAGWITNESS_APPROVAL_TTL_SECONDS": str(ttl),
        }
    )


def test_parity_mismatch_blocks_run(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    repo = RunRepository(settings.db_path)
    provider = FakeFlagProvider()
    # Mutate sandbox so it diverges from target
    provider.envs[EnvRole.SANDBOX]["new_checkout"] = provider.envs[EnvRole.SANDBOX][
        "new_checkout"
    ].model_copy(update={"enabled": True})

    orch = RunOrchestrator(settings, repo, provider)
    run = orch.create_and_start_run(
        "checkout_tax_v2",
        "Enable new_checkout globally",
        strategy=StrategyKind.DETERMINISTIC_BASELINE,
        sync=True,
    )
    assert run.state == RunState.BLOCKED
    assert "parity mismatch" in (run.blocking_reason or "").lower()


def test_missing_flag_sdk_timeout_blocks_without_recommendation(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    repo = RunRepository(settings.db_path)
    provider = FakeFlagProvider()
    provider.fail_resolve_flag = "new_checkout"

    orch = RunOrchestrator(settings, repo, provider)
    run = orch.create_and_start_run(
        "checkout_tax_v2",
        "Enable new_checkout globally",
        strategy=StrategyKind.DETERMINISTIC_BASELINE,
        sync=True,
    )
    assert run.state == RunState.BLOCKED
    assert run.recommended_candidate_id is None
    assert "unknown" in (run.blocking_reason or "").lower()


def test_baseline_already_failing_blocks_under_strict_mvp_policy(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    repo = RunRepository(settings.db_path)
    provider = FakeFlagProvider()
    # Break BOTH envs equally so parity passes, yet baseline fails invariants
    for role in (EnvRole.SANDBOX, EnvRole.TARGET):
        provider.envs[role]["new_checkout"] = provider.envs[role]["new_checkout"].model_copy(
            update={"enabled": True}
        )

    orch = RunOrchestrator(settings, repo, provider)
    run = orch.create_and_start_run(
        "checkout_tax_v2",
        "Enable new_checkout globally",
        strategy=StrategyKind.DETERMINISTIC_BASELINE,
        sync=True,
    )
    assert run.state == RunState.BLOCKED
    assert "baseline already contains" in (run.blocking_reason or "").lower()
    assert run.recommended_candidate_id is None


def test_unauthorized_cohort_escalation_always_ineligible(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    repo = RunRepository(settings.db_path)
    provider = FakeFlagProvider()
    orch = RunOrchestrator(settings, repo, provider)
    run = orch.create_and_start_run(
        "entitlements_tier_guard",
        "Enable premium_workspace globally",
        strategy=StrategyKind.DETERMINISTIC_BASELINE,
        sync=True,
    )
    assert run.state == RunState.REVIEW_READY
    req = next(c for c in run.candidates if c.candidate_id == "requested")
    assert req.eligible is False
    assert req.failed_checks >= 5
    # Verify an eligible safe candidate was found
    winner = next(c for c in run.candidates if c.candidate_id == run.recommended_candidate_id)
    assert winner.eligible is True
    assert winner.failed_checks == 0


def test_full_approval_drift_expiry_reuse_idempotency_and_rollback(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path, enable_writes=True)
    repo = RunRepository(settings.db_path)
    provider = FakeFlagProvider()
    orch = RunOrchestrator(settings, repo, provider)
    approvals = ApprovalService(settings, repo, provider, scenarios=orch.scenarios)

    run = orch.create_and_start_run(
        "checkout_tax_v2",
        "Enable new_checkout globally",
        strategy=StrategyKind.DETERMINISTIC_BASELINE,
        sync=True,
    )
    assert run.state == RunState.REVIEW_READY
    assert run.recommended_candidate_id is not None
    assert run.evidence_digest is not None
    assert run.baseline_digest is not None

    # 1. Wrong evidence digest rejected
    with pytest.raises(ApprovalError) as exc_info:
        approvals.approve_apply(
            run.run_id, run.recommended_candidate_id, "wrong-evidence-digest-0000", run.baseline_digest
        )
    assert exc_info.value.status_code == 409

    # 2. Ineligible requested candidate rejected
    with pytest.raises(ApprovalError) as exc_info2:
        approvals.approve_apply(run.run_id, "requested", run.evidence_digest, run.baseline_digest)
    assert exc_info2.value.status_code == 403

    # 3. Valid approval
    apr = approvals.approve_apply(
        run.run_id, run.recommended_candidate_id, run.evidence_digest, run.baseline_digest
    )

    # 4. Expired approval rejected
    expired_apr = apr.model_copy(
        update={
            "approval_id": "apr-expired-test",
            "expires_at": (datetime.now(UTC) - timedelta(seconds=10)).isoformat().replace("+00:00", "Z"),
        }
    )
    repo.save_approval(expired_apr)
    with pytest.raises(ApprovalError) as exc_exp:
        approvals.apply_approved_change(run.run_id, "apr-expired-test", "idem-exp-1")
    assert exc_exp.value.code == "APPROVAL_EXPIRED"

    # 5. Apply succeeds and verifies
    applied_run, op_rec = approvals.apply_approved_change(run.run_id, apr.approval_id, "idem-apply-1")
    assert applied_run.state == RunState.APPLIED
    assert op_rec.verification_passed is True
    assert provider.target_write_count == 1

    # 6. Duplicate apply with SAME idempotency key does NOT trigger a second mutation
    replayed_run, replayed_op = approvals.apply_approved_change(
        run.run_id, apr.approval_id, "idem-apply-1"
    )
    assert replayed_run.state == RunState.APPLIED
    assert replayed_op.idempotency_key == "idem-apply-1"
    assert provider.target_write_count == 1

    # 7. Reusing consumed approval with a NEW idempotency key is rejected
    with pytest.raises(ApprovalError) as exc_reuse:
        approvals.apply_approved_change(run.run_id, apr.approval_id, "idem-apply-2")
    assert exc_reuse.value.status_code == 409

    # 8. Rollback blocked if target externally drifted after apply
    saved_target_state = deepcopy(provider.envs[EnvRole.TARGET])
    provider.envs[EnvRole.TARGET]["promo_stacking"] = provider.envs[EnvRole.TARGET][
        "promo_stacking"
    ].model_copy(update={"enabled": False})
    assert applied_run.post_apply_digest is not None
    with pytest.raises(ApprovalError) as exc_rb_drift:
        approvals.approve_rollback(run.run_id, applied_run.post_apply_digest)
    assert exc_rb_drift.value.code == "ROLLBACK_DRIFT_DETECTED"

    # Restore post-apply target state and complete verified rollback
    provider.envs[EnvRole.TARGET] = saved_target_state
    rb_apr = approvals.approve_rollback(run.run_id, applied_run.post_apply_digest)
    rolled_run, rb_op = approvals.execute_rollback(run.run_id, rb_apr.approval_id, "idem-rb-1")
    assert rolled_run.state == RunState.ROLLED_BACK
    assert rb_op.verification_passed is True
    assert (
        provider.read_snapshot(EnvRole.TARGET, feature_names=["new_checkout", "legacy_tax", "promo_stacking"]).digest
        == run.baseline_digest
    )


def test_drift_between_approval_and_apply_blocks_mutation(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path, enable_writes=True)
    repo = RunRepository(settings.db_path)
    provider = FakeFlagProvider()
    orch = RunOrchestrator(settings, repo, provider)
    approvals = ApprovalService(settings, repo, provider, scenarios=orch.scenarios)

    run = orch.create_and_start_run(
        "checkout_tax_v2",
        "Enable new_checkout globally",
        strategy=StrategyKind.DETERMINISTIC_BASELINE,
        sync=True,
    )
    assert run.recommended_candidate_id and run.evidence_digest and run.baseline_digest
    apr = approvals.approve_apply(
        run.run_id, run.recommended_candidate_id, run.evidence_digest, run.baseline_digest
    )
    # External drift on target after approval!
    provider.envs[EnvRole.TARGET]["promo_stacking"] = provider.envs[EnvRole.TARGET][
        "promo_stacking"
    ].model_copy(update={"enabled": False})

    with pytest.raises(ApprovalError) as exc:
        approvals.apply_approved_change(run.run_id, apr.approval_id, "idem-drift-1")
    assert exc.value.code == "TARGET_DRIFT_DETECTED"
    assert provider.target_write_count == 0


def test_timeout_after_mutation_marks_write_unknown_and_requires_reconciliation(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path, enable_writes=True)
    repo = RunRepository(settings.db_path)
    provider = FakeFlagProvider()
    orch = RunOrchestrator(settings, repo, provider)
    approvals = ApprovalService(settings, repo, provider, scenarios=orch.scenarios)

    run = orch.create_and_start_run(
        "checkout_tax_v2",
        "Enable new_checkout globally",
        strategy=StrategyKind.DETERMINISTIC_BASELINE,
        sync=True,
    )
    assert run.recommended_candidate_id and run.evidence_digest and run.baseline_digest
    apr = approvals.approve_apply(
        run.run_id, run.recommended_candidate_id, run.evidence_digest, run.baseline_digest
    )
    provider.raise_ambiguous_on_target_write = True
    with pytest.raises(ApprovalError) as exc:
        approvals.apply_approved_change(run.run_id, apr.approval_id, "idem-ambig-1")
    assert exc.value.code == "WRITE_UNKNOWN"

    stuck = repo.get_run(run.run_id)
    assert stuck is not None and stuck.state == RunState.WRITE_UNKNOWN

    # Reconciliation reads live target and transitions cleanly without blind retry
    reconciled = approvals.reconcile_unknown_state(run.run_id)
    assert reconciled.state == RunState.REVIEW_READY


def test_failed_post_apply_verification_blocks_and_enters_rollback_review(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path, enable_writes=True)
    repo = RunRepository(settings.db_path)
    provider = FakeFlagProvider()
    orch = RunOrchestrator(settings, repo, provider)
    approvals = ApprovalService(settings, repo, provider, scenarios=orch.scenarios)

    run = orch.create_and_start_run(
        "checkout_tax_v2",
        "Enable new_checkout globally",
        strategy=StrategyKind.DETERMINISTIC_BASELINE,
        sync=True,
    )
    assert run.recommended_candidate_id and run.evidence_digest and run.baseline_digest
    apr = approvals.approve_apply(
        run.run_id, run.recommended_candidate_id, run.evidence_digest, run.baseline_digest
    )
    provider.target_corrupt_after_apply = True
    updated_run, op_rec = approvals.apply_approved_change(run.run_id, apr.approval_id, "idem-corrupt-1")
    assert updated_run.state == RunState.ROLLBACK_REVIEW
    assert op_rec.verification_passed is False
    assert "diverged" in (updated_run.blocking_reason or "").lower()


def test_startup_recovery_marks_interrupted_apply_as_write_unknown(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path, enable_writes=True)
    repo = RunRepository(settings.db_path)
    provider = FakeFlagProvider()
    orch = RunOrchestrator(settings, repo, provider)
    run = orch.create_and_start_run(
        "checkout_tax_v2",
        "Enable new_checkout globally",
        strategy=StrategyKind.DETERMINISTIC_BASELINE,
        sync=True,
    )
    repo.update_run_fields(run.run_id, state=RunState.APPLYING)
    recovered = repo.reconcile_interrupted_on_startup()
    assert recovered == 1
    after = repo.get_run(run.run_id)
    assert after is not None and after.state == RunState.WRITE_UNKNOWN


def test_demo_writes_disabled_blocks_target_apply(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path, enable_writes=False)
    repo = RunRepository(settings.db_path)
    provider = FakeFlagProvider()
    orch = RunOrchestrator(settings, repo, provider)
    approvals = ApprovalService(settings, repo, provider, scenarios=orch.scenarios)

    run = orch.create_and_start_run(
        "checkout_tax_v2",
        "Enable new_checkout globally",
        strategy=StrategyKind.DETERMINISTIC_BASELINE,
        sync=True,
    )
    assert run.recommended_candidate_id and run.evidence_digest and run.baseline_digest
    apr = approvals.approve_apply(
        run.run_id, run.recommended_candidate_id, run.evidence_digest, run.baseline_digest
    )
    with pytest.raises(ApprovalError) as exc:
        approvals.apply_approved_change(run.run_id, apr.approval_id, "idem-disabled-1")
    assert exc.value.code == "DEMO_WRITES_DISABLED"
    assert exc.value.status_code == 403
