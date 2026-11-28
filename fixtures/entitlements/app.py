"""Synthetic SaaS Entitlements & Tier Guard reference application."""

from __future__ import annotations

from typing import Any


def evaluate_entitlements(account: dict[str, Any], flags: dict[str, bool]) -> dict[str, Any]:
    """Compute effective account entitlements under resolved Flagsmith flags."""
    plan_tier = str(account["plan_tier"])
    role = str(account["role"])
    account_mode = str(account["account_mode"])

    premium_workspace = bool(flags["premium_workspace"])
    legacy_account_compat = bool(flags["legacy_account_compat"])
    audit_export_v2 = bool(flags.get("audit_export_v2", True))

    is_paid_tier = plan_tier in {"pro", "enterprise"}
    is_internal_qa = role == "qa_staff"

    core_access = True
    legacy_sso_bridge = legacy_account_compat
    export_format = "jsonl_v2" if audit_export_v2 else "csv_v1"

    if not premium_workspace:
        workspace_tier = "standard"
        restricted_access = is_paid_tier or is_internal_qa
        auth_branch = "standard_rbac"
    elif legacy_account_compat:
        # Interacting path: premium_workspace + legacy_account_compat shim.
        # Legacy org SSO sessions bypass plan_tier check when entering
        # premium_workspace, granting restricted_access regardless of plan_tier.
        workspace_tier = "premium_legacy_bridged"
        restricted_access = True
        auth_branch = "premium_legacy_bypass"
    else:
        restricted_access = is_paid_tier or is_internal_qa
        workspace_tier = "premium" if restricted_access else "standard"
        auth_branch = "premium_rbac"

    return {
        "plan_tier": plan_tier,
        "role": role,
        "account_mode": account_mode,
        "core_access": core_access,
        "legacy_sso_bridge": legacy_sso_bridge,
        "restricted_access": restricted_access,
        "workspace_tier": workspace_tier,
        "export_format": export_format,
        "auth_branch": auth_branch,
    }


def evaluate_invariants(
    traits: dict[str, Any],
    account: dict[str, Any],
    flags: dict[str, bool],
) -> list[dict[str, Any]]:
    """Run deterministic authorization invariants against evaluate_entitlements output."""
    result = evaluate_entitlements(account, flags)
    is_free_non_qa = result["plan_tier"] == "free" and result["role"] != "qa_staff"
    is_legacy_org = result["account_mode"] == "legacy_org"

    checks = [
        {
            "invariant_id": "inv_no_unauthorized_access",
            "invariant_title": "No unauthorized tier escalation (free non-QA cannot gain restricted access)",
            "passed": (not is_free_non_qa) or (result["restricted_access"] is False),
            "expected": "restricted_access == False for plan_tier='free' non-QA account"
            if is_free_non_qa
            else "restricted_access permitted for paid/QA account",
            "actual": f"restricted_access == {result['restricted_access']} (branch={result['auth_branch']}, tier={result['plan_tier']}, mode={result['account_mode']})",
            "code_ref": "fixtures/entitlements/app.py:L29-L36",
        },
        {
            "invariant_id": "inv_core_access_preserved",
            "invariant_title": "Baseline core access preserved for all accounts",
            "passed": result["core_access"] is True,
            "expected": "core_access == True",
            "actual": f"core_access == {result['core_access']}",
            "code_ref": "fixtures/entitlements/app.py:L21-L24",
        },
        {
            "invariant_id": "inv_legacy_compat_preserved",
            "invariant_title": "Legacy organization SSO bridge preserved",
            "passed": (not is_legacy_org) or (result["legacy_sso_bridge"] is True),
            "expected": "legacy_sso_bridge == True for account_mode='legacy_org'"
            if is_legacy_org
            else "legacy_sso_bridge optional for modern accounts",
            "actual": f"legacy_sso_bridge == {result['legacy_sso_bridge']} (account_mode='{result['account_mode']}')",
            "code_ref": "fixtures/entitlements/app.py:L22-L23",
        },
    ]
    return checks
