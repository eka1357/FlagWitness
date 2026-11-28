"""Unit tests for reference fixtures, canonical digest, policy validation, ranking, and redaction."""

from __future__ import annotations

from pathlib import Path

import pytest

from flagwitness.config import load_settings
from flagwitness.domain.digest import compute_operations_digest, compute_snapshot_digest
from flagwitness.domain.models import (
    CheckResult,
    CheckStatus,
    EnvironmentSnapshot,
    EnvRole,
    FeatureConfig,
    FlagOperation,
    IdentityResolution,
    OperationAction,
    ProposedCandidate,
    ResolvedFlag,
    SegmentCondition,
    SegmentDefinition,
    SegmentOverrideState,
    SegmentRule,
)
from flagwitness.domain.policy import (
    EvaluationStatsInput,
    PolicyValidationError,
    build_candidate_evaluation,
    compute_inverse_operations,
    rank_candidates,
    validate_operations,
)
from flagwitness.fixtures_loader import load_scenarios
from flagwitness.runner.executor import RestrictedFixtureRunner

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_allowlist_rejects_same_sandbox_and_target() -> None:
    cfg = load_settings(
        override_env={
            "FLAGSMITH_PROJECT_ID": "123",
            "FLAGSMITH_TARGET_ENV_ID": "same-key-abc",
            "FLAGSMITH_SANDBOX_ENV_ID": "same-key-abc",
            "FLAGSMITH_TARGET_SDK_KEY": "sdk-1",
            "FLAGSMITH_SANDBOX_SDK_KEY": "sdk-2",
        }
    )
    with pytest.raises(ValueError, match="sandbox environment cannot equal"):
        cfg.validate_allowlist()


def test_redaction_scrubs_all_secrets_and_headers() -> None:
    cfg = load_settings(
        override_env={
            "FLAGSMITH_MANAGEMENT_TOKEN": "super-secret-mgmt-token-999",
            "FLAGSMITH_TARGET_ENV_ID": "env-target-key-secret-888",
            "FLAGSMITH_SANDBOX_ENV_ID": "env-sandbox-key-secret-777",
            "GEMINI_API_KEY": "AIzaSySecretKeyForUnitTestsOnly1234",
        }
    )
    raw = (
        "Authorization: Api-Key super-secret-mgmt-token-999 "
        "env=env-target-key-secret-888 gemini=AIzaSySecretKeyForUnitTestsOnly1234"
    )
    scrubbed = cfg.redact(raw)
    assert "super-secret-mgmt-token-999" not in scrubbed
    assert "env-target-key-secret-888" not in scrubbed
    assert "AIzaSySecretKeyForUnitTestsOnly1234" not in scrubbed
    assert "[REDACTED]" in scrubbed


def test_canonical_digest_respects_override_priority_order() -> None:
    seg_a = SegmentDefinition(segment_id=1, name="seg_a")
    seg_b = SegmentDefinition(segment_id=2, name="seg_b")
    f1 = FeatureConfig(
        feature_id=10,
        name="flag_x",
        enabled=False,
        segment_overrides=[
            SegmentOverrideState(segment_id=1, segment_name="seg_a", priority=0, enabled=True),
            SegmentOverrideState(segment_id=2, segment_name="seg_b", priority=1, enabled=False),
        ],
    )
    f2 = FeatureConfig(
        feature_id=99,  # different internal ID must not change semantic digest
        name="flag_x",
        enabled=False,
        segment_overrides=[
            SegmentOverrideState(segment_id=1, segment_name="seg_a", priority=0, enabled=True),
            SegmentOverrideState(segment_id=2, segment_name="seg_b", priority=1, enabled=False),
        ],
    )
    f_reordered = FeatureConfig(
        feature_id=10,
        name="flag_x",
        enabled=False,
        segment_overrides=[
            SegmentOverrideState(segment_id=2, segment_name="seg_b", priority=0, enabled=False),
            SegmentOverrideState(segment_id=1, segment_name="seg_a", priority=1, enabled=True),
        ],
    )
    assert compute_snapshot_digest([f1], [seg_a, seg_b]) == compute_snapshot_digest(
        [f2], [seg_b, seg_a]
    )
    assert compute_snapshot_digest([f1], [seg_a, seg_b]) != compute_snapshot_digest(
        [f_reordered], [seg_a, seg_b]
    )


def test_policy_rejects_disallowed_flags_segments_and_duplicates() -> None:
    snap = EnvironmentSnapshot(
        env_role=EnvRole.SANDBOX,
        env_numeric_id=1,
        env_name="fw-sandbox",
        project_id=1,
        features=[FeatureConfig(feature_id=1, name="new_checkout", enabled=False)],
        segments=[
            SegmentDefinition(
                segment_id=10,
                name="legacy_tax_region",
                rules=[
                    SegmentRule(
                        type="ALL",
                        conditions=[
                            SegmentCondition(
                                property="tax_regime", operator="EQUAL", value="legacy_vat"
                            )
                        ],
                    )
                ],
            )
        ],
        digest="abc",
    )
    with pytest.raises(PolicyValidationError, match="not in scenario allowlist"):
        validate_operations(
            [FlagOperation(action=OperationAction.SET_DEFAULT, feature_name="rm -rf /", enabled=True)],
            snap,
            {"new_checkout"},
            {"legacy_tax_region"},
        )
    with pytest.raises(PolicyValidationError, match="not in scenario allowlist"):
        validate_operations(
            [
                FlagOperation(
                    action=OperationAction.UPSERT_SEGMENT_OVERRIDE,
                    feature_name="new_checkout",
                    segment_name="evil_segment",
                    enabled=False,
                )
            ],
            snap,
            {"new_checkout"},
            {"legacy_tax_region"},
        )
    with pytest.raises(PolicyValidationError, match="Duplicate operation"):
        validate_operations(
            [
                FlagOperation(action=OperationAction.SET_DEFAULT, feature_name="new_checkout", enabled=True),
                FlagOperation(action=OperationAction.SET_DEFAULT, feature_name="new_checkout", enabled=False),
            ],
            snap,
            {"new_checkout"},
            {"legacy_tax_region"},
        )


def test_inverse_operations_restore_exact_baseline() -> None:
    baseline = EnvironmentSnapshot(
        env_role=EnvRole.SANDBOX,
        env_numeric_id=1,
        env_name="fw-sandbox",
        project_id=1,
        features=[
            FeatureConfig(
                feature_id=1,
                name="new_checkout",
                enabled=False,
                segment_overrides=[],
            )
        ],
        segments=[SegmentDefinition(segment_id=10, name="legacy_tax_region")],
        digest="base",
    )
    ops = [
        FlagOperation(action=OperationAction.SET_DEFAULT, feature_name="new_checkout", enabled=True),
        FlagOperation(
            action=OperationAction.UPSERT_SEGMENT_OVERRIDE,
            feature_name="new_checkout",
            segment_name="legacy_tax_region",
            enabled=False,
            priority=0,
        ),
    ]
    inv = compute_inverse_operations(ops, baseline)
    assert len(inv) == 2
    assert inv[0].action == OperationAction.DELETE_SEGMENT_OVERRIDE
    assert inv[0].segment_name == "legacy_tax_region"
    assert inv[1].action == OperationAction.SET_DEFAULT
    assert inv[1].enabled is False


@pytest.mark.parametrize(
    ("scenario_id", "baseline_flags_fn", "failing_flags_fn", "safe_flags_fn"),
    [
        (
            "checkout_tax_v2",
            lambda t: {"new_checkout": False, "legacy_tax": t["tax_regime"] == "legacy_vat", "promo_stacking": True},
            lambda t: {"new_checkout": True, "legacy_tax": t["tax_regime"] == "legacy_vat", "promo_stacking": True},
            lambda t: {
                "new_checkout": t["tax_regime"] != "legacy_vat",
                "legacy_tax": t["tax_regime"] == "legacy_vat",
                "promo_stacking": True,
            },
        ),
        (
            "entitlements_tier_guard",
            lambda t: {
                "premium_workspace": False,
                "legacy_account_compat": t["account_mode"] == "legacy_org",
                "audit_export_v2": True,
            },
            lambda t: {
                "premium_workspace": True,
                "legacy_account_compat": t["account_mode"] == "legacy_org",
                "audit_export_v2": True,
            },
            lambda t: {
                "premium_workspace": t["plan_tier"] != "free",
                "legacy_account_compat": t["account_mode"] == "legacy_org",
                "audit_export_v2": True,
            },
        ),
        (
            "refund_settlement_guard",
            lambda t: {
                "instant_refund_v2": False,
                "split_shipment_ledger": t["fulfillment_type"] == "split_parcel",
                "carrier_label_auto": True,
            },
            lambda t: {
                "instant_refund_v2": True,
                "split_shipment_ledger": t["fulfillment_type"] == "split_parcel",
                "carrier_label_auto": True,
            },
            lambda t: {
                "instant_refund_v2": t["fulfillment_type"] != "split_parcel",
                "split_shipment_ledger": t["fulfillment_type"] == "split_parcel",
                "carrier_label_auto": True,
            },
        ),
    ],
)
def test_all_three_reference_fixtures_reproduce_real_interactions(
    scenario_id: str,
    baseline_flags_fn,
    failing_flags_fn,
    safe_flags_fn,
) -> None:
    scenarios = load_scenarios(REPO_ROOT)
    sc = scenarios[scenario_id]
    runner = RestrictedFixtureRunner(REPO_ROOT)

    def _run_with(fn, cand_id: str) -> list[CheckResult]:
        res = [
            IdentityResolution(
                identity_id=ident.identity_id,
                traits=ident.traits,
                flags={k: ResolvedFlag(name=k, enabled=v) for k, v in fn(ident.traits).items()},
                ok=True,
            )
            for ident in sc.identities
        ]
        return runner.execute_batch(sc, cand_id, res)

    base_checks = _run_with(baseline_flags_fn, "baseline")
    assert all(c.status == CheckStatus.PASS for c in base_checks)

    fail_checks = _run_with(failing_flags_fn, "requested")
    assert any(c.status == CheckStatus.FAIL for c in fail_checks)
    assert all(c.status != CheckStatus.UNKNOWN for c in fail_checks)

    safe_checks = _run_with(safe_flags_fn, "safe-alt")
    assert all(c.status == CheckStatus.PASS for c in safe_checks)


def test_missing_flag_resolution_fails_closed_to_unknown() -> None:
    scenarios = load_scenarios(REPO_ROOT)
    sc = scenarios["checkout_tax_v2"]
    runner = RestrictedFixtureRunner(REPO_ROOT)
    resolutions = [
        IdentityResolution(
            identity_id=sc.identities[0].identity_id,
            traits=sc.identities[0].traits,
            flags={},
            ok=False,
            error="Missing required flag(s): new_checkout",
        )
    ]
    checks = runner.execute_batch(
        sc.model_copy(update={"identities": [sc.identities[0]]}),
        "cand-x",
        resolutions,
    )
    assert len(checks) == len(sc.invariants)
    assert all(c.status == CheckStatus.UNKNOWN for c in checks)


def test_eligibility_ranking_prefers_higher_exposure_then_fewer_ops() -> None:
    sc = load_scenarios(REPO_ROOT)["checkout_tax_v2"]
    idents = sc.identities[:4]
    base_flags = {i.identity_id: {"new_checkout": False} for i in idents}

    def _make_checks(cand_id: str, fail_one: bool = False, unknown_one: bool = False) -> list[CheckResult]:
        out = []
        for idx, i in enumerate(idents):
            st = CheckStatus.PASS
            if fail_one and idx == 0:
                st = CheckStatus.FAIL
            elif unknown_one and idx == 0:
                st = CheckStatus.UNKNOWN
            out.append(
                CheckResult(
                    witness_id=f"w-{cand_id}-{idx}",
                    scenario_id=sc.scenario_id,
                    candidate_id=cand_id,
                    identity_id=i.identity_id,
                    identity_label=i.label,
                    traits=i.traits,
                    resolved_flags={"new_checkout": True},
                    invariant_id="inv_1",
                    invariant_title="inv",
                    status=st,
                    expected="ok",
                    actual="ok",
                    code_ref="fixtures/checkout/app.py:L1-L2",
                    replay_command="replay",
                )
            )
        return out

    op1 = [FlagOperation(action=OperationAction.SET_DEFAULT, feature_name="new_checkout", enabled=True)]
    op2 = [
        FlagOperation(action=OperationAction.SET_DEFAULT, feature_name="new_checkout", enabled=True),
        FlagOperation(
            action=OperationAction.UPSERT_SEGMENT_OVERRIDE,
            feature_name="new_checkout",
            segment_name="legacy_tax_region",
            enabled=False,
        ),
    ]

    c_high = build_candidate_evaluation(
        EvaluationStatsInput(
            candidate_id="cand-high",
            proposal=ProposedCandidate(title="High Exposure", operations=op2, reason="safe high", source="llm"),
            inverse_operations=[],
            resulting_digest="d1",
            identities=idents,
            declared_checks=4,
            checks=_make_checks("cand-high"),
            resolved_target_flags={i.identity_id: (idx < 3) for idx, i in enumerate(idents)},
            baseline_resolved_flags=base_flags,
            current_resolved_flags={i.identity_id: {"new_checkout": idx < 3} for idx, i in enumerate(idents)},
            baseline_failed_keys=set(),
            baseline_exposed_count=0,
            baseline_has_failures=False,
            intent_direction="enable",
            duration_ms=10,
        )
    )
    c_low = build_candidate_evaluation(
        EvaluationStatsInput(
            candidate_id="cand-low",
            proposal=ProposedCandidate(title="Low Exposure", operations=op1, reason="safe low", source="llm"),
            inverse_operations=[],
            resulting_digest="d2",
            identities=idents,
            declared_checks=4,
            checks=_make_checks("cand-low"),
            resolved_target_flags={i.identity_id: (idx < 1) for idx, i in enumerate(idents)},
            baseline_resolved_flags=base_flags,
            current_resolved_flags={i.identity_id: {"new_checkout": idx < 1} for idx, i in enumerate(idents)},
            baseline_failed_keys=set(),
            baseline_exposed_count=0,
            baseline_has_failures=False,
            intent_direction="enable",
            duration_ms=10,
        )
    )
    c_unk = build_candidate_evaluation(
        EvaluationStatsInput(
            candidate_id="cand-unk",
            proposal=ProposedCandidate(title="Unknown Check", operations=op1, reason="incomplete", source="llm"),
            inverse_operations=[],
            resulting_digest="d3",
            identities=idents,
            declared_checks=4,
            checks=_make_checks("cand-unk", unknown_one=True),
            resolved_target_flags={i.identity_id: True for i in idents},
            baseline_resolved_flags=base_flags,
            current_resolved_flags={i.identity_id: {"new_checkout": True} for i in idents},
            baseline_failed_keys=set(),
            baseline_exposed_count=0,
            baseline_has_failures=False,
            intent_direction="enable",
            duration_ms=10,
        )
    )
    assert c_high.eligible is True
    assert c_low.eligible is True
    assert c_unk.eligible is False
    ranked = rank_candidates([c_unk, c_low, c_high])
    assert ranked[0].candidate_id == "cand-high"
    assert ranked[0].rank == 1
    assert ranked[1].candidate_id == "cand-low"
    assert ranked[1].rank == 2
    assert ranked[2].rank is None
    assert compute_operations_digest(op1) != compute_operations_digest(op2)
