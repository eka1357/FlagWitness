"""Idempotently seed Flagsmith disposable demo environments (fw-sandbox & fw-target) from manifest."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

API_DIR = Path(__file__).resolve().parent.parent / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from flagwitness.config import load_settings  # noqa: E402
from flagwitness.domain.models import EnvRole  # noqa: E402
from flagwitness.fixtures_loader import load_scenarios, load_seed_manifest  # noqa: E402
from flagwitness.integrations.flagsmith import LiveFlagsmithProvider  # noqa: E402
from flagwitness.runner.executor import RestrictedFixtureRunner  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed FlagWitness disposable Flagsmith environments.")
    parser.add_argument(
        "--env",
        choices=["both", "sandbox", "target"],
        default="both",
        help="Which allowlisted demo environment(s) to seed/reset.",
    )
    parser.add_argument(
        "--verify-baseline",
        action="store_true",
        help="Wait for Edge propagation and verify all 3 scenarios pass baseline invariants.",
    )
    args = parser.parse_args()

    settings = load_settings()
    settings.validate_allowlist()
    provider = LiveFlagsmithProvider(settings)
    seed_manifest = load_seed_manifest(settings.repo_root)

    roles = (
        [EnvRole.SANDBOX, EnvRole.TARGET]
        if args.env == "both"
        else ([EnvRole.SANDBOX] if args.env == "sandbox" else [EnvRole.TARGET])
    )
    result = provider.seed_from_manifest(seed_manifest, env_roles=roles)

    parity = None
    if EnvRole.SANDBOX.value in result["env_digests"] and EnvRole.TARGET.value in result["env_digests"]:
        parity = result["env_digests"]["sandbox"] == result["env_digests"]["target"]
    result["baseline_parity"] = parity

    if args.verify_baseline:
        # Allow Edge propagation after fresh seed
        time.sleep(3.0)
        scenarios = load_scenarios(settings.repo_root)
        runner = RestrictedFixtureRunner(settings.repo_root)
        baseline_checks: dict[str, dict[str, int]] = {}
        for sc_id, sc in scenarios.items():
            resolutions = provider.resolve_identities(EnvRole.SANDBOX, sc.identities, sc.allowed_features)
            checks = runner.execute_batch(sc, "baseline", resolutions)
            baseline_checks[sc_id] = {
                "pass": sum(1 for c in checks if c.status.value == "PASS"),
                "fail": sum(1 for c in checks if c.status.value == "FAIL"),
                "unknown": sum(1 for c in checks if c.status.value == "UNKNOWN"),
            }
        result["sandbox_baseline_verification"] = baseline_checks

    print(json.dumps(result, indent=2))
    if parity is False:
        return 1
    if args.verify_baseline:
        for counts in result["sandbox_baseline_verification"].values():
            if counts["fail"] > 0 or counts["unknown"] > 0:
                return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
