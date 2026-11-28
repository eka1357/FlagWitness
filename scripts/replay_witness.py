"""Deterministic local witness replay CLI (zero credentials, pure fixture code)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parent.parent / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from flagwitness.config import load_settings  # noqa: E402
from flagwitness.domain.models import IdentityResolution, ResolvedFlag  # noqa: E402
from flagwitness.fixtures_loader import load_scenarios  # noqa: E402
from flagwitness.runner.executor import RestrictedFixtureRunner  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Replay a single FlagWitness counterexample locally.")
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--identity", required=True)
    parser.add_argument("--flags", nargs="+", required=True, help="Pairs like new_checkout=true legacy_tax=true")
    args = parser.parse_args()

    settings = load_settings()
    scenarios = load_scenarios(settings.repo_root)
    if args.scenario not in scenarios:
        print(f"Unknown scenario: {args.scenario}", file=sys.stderr)
        return 2
    scenario = scenarios[args.scenario]
    ident = next((i for i in scenario.identities if i.identity_id == args.identity), None)
    if ident is None:
        print(f"Unknown identity: {args.identity}", file=sys.stderr)
        return 2

    parsed_flags: dict[str, ResolvedFlag] = {}
    for pair in args.flags:
        if "=" not in pair:
            print(f"Invalid flag pair: {pair}", file=sys.stderr)
            return 2
        k, v = pair.split("=", 1)
        parsed_flags[k] = ResolvedFlag(name=k, enabled=v.lower() == "true")

    single_scenario = scenario.model_copy(update={"identities": [ident]})
    runner = RestrictedFixtureRunner(settings.repo_root)
    checks = runner.execute_batch(
        single_scenario,
        "replay",
        [IdentityResolution(identity_id=ident.identity_id, traits=ident.traits, flags=parsed_flags, ok=True)],
    )
    print(json.dumps([c.model_dump() for c in checks], indent=2))
    return 0 if all(c.status.value == "PASS" for c in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
