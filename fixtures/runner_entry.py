"""Restricted subprocess entrypoint for reviewed FlagWitness fixture checks.

Reads a JSON payload from stdin, executes ONLY reviewed in-repo fixture modules,
and emits deterministic JSON check results to stdout. Accepts zero credentials,
makes zero network calls, and imports no external packages.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from fixtures.checkout import app as checkout_app  # noqa: E402
from fixtures.entitlements import app as entitlements_app  # noqa: E402
from fixtures.refunds import app as refunds_app  # noqa: E402

ALLOWED_MODULES = {
    "checkout": checkout_app,
    "entitlements": entitlements_app,
    "refunds": refunds_app,
}


def main() -> int:
    raw = sys.stdin.read()
    payload: dict[str, Any] = json.loads(raw)
    app_module = str(payload["app_module"])
    if app_module not in ALLOWED_MODULES:
        raise ValueError(f"Disallowed fixture module: {app_module}")

    mod = ALLOWED_MODULES[app_module]
    cases: list[dict[str, Any]] = payload["cases"]
    output_cases: list[dict[str, Any]] = []

    for case in cases:
        t0 = time.perf_counter()
        checks = mod.evaluate_invariants(
            traits=case["traits"],
            flags=case["flags"],
            **{
                "cart"
                if app_module == "checkout"
                else ("account" if app_module == "entitlements" else "order"): case["input_data"]
            },
        )
        elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
        output_cases.append(
            {
                "identity_id": case["identity_id"],
                "runtime_ms": elapsed_ms,
                "checks": checks,
            }
        )

    sys.stdout.write(json.dumps({"ok": True, "results": output_cases}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
