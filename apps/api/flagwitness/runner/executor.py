"""Restricted subprocess executor for reviewed FlagWitness fixture suites.

Security guarantees:
- Executes ONLY `fixtures/runner_entry.py` via explicit argument list (no shell).
- Passes minimal scrubbed environment (zero Flagsmith or Gemini secrets).
- Enforces bounded wall-clock timeout and bounded output size.
- Fails closed to CheckStatus.UNKNOWN on missing flags, timeout, or runner error.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from flagwitness.domain.models import (
    CheckResult,
    CheckStatus,
    IdentityResolution,
    ScenarioManifest,
)
from flagwitness.fixtures_loader import read_code_excerpt_for_ref

MAX_OUTPUT_BYTES = 2 * 1024 * 1024  # 2 MiB bounded stdout


def _make_witness_id(
    scenario_id: str,
    candidate_id: str,
    identity_id: str,
    invariant_id: str,
) -> str:
    raw = f"{scenario_id}:{candidate_id}:{identity_id}:{invariant_id}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:10]
    return f"wit-{digest}"


def _build_replay_command(scenario_id: str, identity_id: str, flags: dict[str, bool]) -> str:
    flag_pairs = " ".join(f"{k}={str(v).lower()}" for k, v in sorted(flags.items()))
    return (
        f"uv run --project apps/api python scripts/replay_witness.py "
        f"--scenario {scenario_id} --identity {identity_id} --flags {flag_pairs}"
    )


def _minimal_subprocess_env() -> dict[str, str]:
    """Minimal safe env without credentials or proxy overrides."""
    keep_keys = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG", "PYTHONIOENCODING")
    env = {k: os.environ[k] for k in keep_keys if k in os.environ}
    env["PYTHONNOUSERSITE"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["FLAGWITNESS_RUNNER_ISOLATED"] = "1"
    return env


class RestrictedFixtureRunner:
    """Executes checked-in application fixture checks inside an isolated subprocess."""

    def __init__(self, repo_root: Path, timeout_seconds: float = 10.0) -> None:
        self.repo_root = repo_root
        self.timeout_seconds = timeout_seconds
        self.entry_script = (repo_root / "fixtures" / "runner_entry.py").resolve()

    def execute_batch(
        self,
        scenario: ScenarioManifest,
        candidate_id: str,
        resolutions: list[IdentityResolution],
    ) -> list[CheckResult]:
        """Run fixture invariants for every resolved identity; fail closed to UNKNOWN."""
        ident_by_id = {i.identity_id: i for i in scenario.identities}
        res_by_id = {r.identity_id: r for r in resolutions}

        valid_cases: list[dict] = []
        unknown_checks: list[CheckResult] = []

        for ident in scenario.identities:
            res = res_by_id.get(ident.identity_id)
            if res is None or not res.ok:
                err_msg = (
                    res.error if res and res.error else "Missing identity resolution from Flagsmith."
                )
                for inv in scenario.invariants:
                    unknown_checks.append(
                        CheckResult(
                            witness_id=_make_witness_id(
                                scenario.scenario_id,
                                candidate_id,
                                ident.identity_id,
                                inv.invariant_id,
                            ),
                            scenario_id=scenario.scenario_id,
                            candidate_id=candidate_id,
                            identity_id=ident.identity_id,
                            identity_label=ident.label,
                            cohort_tags=ident.cohort_tags,
                            traits=dict(ident.traits),
                            resolved_flags={},
                            invariant_id=inv.invariant_id,
                            invariant_title=inv.title,
                            status=CheckStatus.UNKNOWN,
                            expected=inv.description,
                            actual="UNKNOWN (flag evaluation incomplete)",
                            code_ref=inv.code_ref,
                            code_excerpt=read_code_excerpt_for_ref(self.repo_root, inv.code_ref),
                            replay_command=f"uv run python scripts/replay_witness.py --scenario {scenario.scenario_id} --identity {ident.identity_id}",
                            runtime_ms=res.latency_ms if res else 0,
                            error_detail=err_msg,
                        )
                    )
                continue

            bool_flags = {k: v.enabled for k, v in res.flags.items()}
            valid_cases.append(
                {
                    "identity_id": ident.identity_id,
                    "traits": dict(ident.traits),
                    "flags": bool_flags,
                    "input_data": dict(ident.input_data),
                }
            )

        if not valid_cases:
            return unknown_checks

        payload = json.dumps(
            {
                "app_module": scenario.app_module,
                "cases": valid_cases,
            }
        )

        try:
            proc = subprocess.run(
                [sys.executable, "-I", str(self.entry_script)],
                input=payload.encode("utf-8"),
                capture_output=True,
                timeout=self.timeout_seconds,
                env=_minimal_subprocess_env(),
                cwd=str(self.repo_root),
                check=False,
            )
            if proc.returncode != 0 or len(proc.stdout) > MAX_OUTPUT_BYTES:
                err_text = proc.stderr.decode("utf-8", errors="replace")[:300]
                return unknown_checks + self._mark_cases_unknown(
                    scenario,
                    candidate_id,
                    valid_cases,
                    ident_by_id,
                    f"Fixture runner exited with code {proc.returncode}: {err_text}",
                )
            parsed = json.loads(proc.stdout.decode("utf-8"))
            if not parsed.get("ok"):
                return unknown_checks + self._mark_cases_unknown(
                    scenario,
                    candidate_id,
                    valid_cases,
                    ident_by_id,
                    "Fixture runner returned non-ok status.",
                )
        except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError) as exc:
            return unknown_checks + self._mark_cases_unknown(
                scenario,
                candidate_id,
                valid_cases,
                ident_by_id,
                f"Fixture runner execution failed: {exc}",
            )

        results_by_ident = {item["identity_id"]: item for item in parsed.get("results", [])}
        checks: list[CheckResult] = list(unknown_checks)

        for case in valid_cases:
            ident_id = case["identity_id"]
            ident = ident_by_id[ident_id]
            flags_bool = case["flags"]
            out_case = results_by_ident.get(ident_id)
            if not out_case:
                checks.extend(
                    self._mark_cases_unknown(
                        scenario,
                        candidate_id,
                        [case],
                        ident_by_id,
                        "Fixture runner omitted identity output.",
                    )
                )
                continue

            runtime_ms = int(out_case.get("runtime_ms", 1))
            for chk in out_case.get("checks", []):
                passed = bool(chk["passed"])
                code_ref = str(chk.get("code_ref", ""))
                checks.append(
                    CheckResult(
                        witness_id=_make_witness_id(
                            scenario.scenario_id,
                            candidate_id,
                            ident_id,
                            str(chk["invariant_id"]),
                        ),
                        scenario_id=scenario.scenario_id,
                        candidate_id=candidate_id,
                        identity_id=ident_id,
                        identity_label=ident.label,
                        cohort_tags=ident.cohort_tags,
                        traits=dict(ident.traits),
                        resolved_flags=dict(flags_bool),
                        invariant_id=str(chk["invariant_id"]),
                        invariant_title=str(chk["invariant_title"]),
                        status=CheckStatus.PASS if passed else CheckStatus.FAIL,
                        expected=str(chk["expected"]),
                        actual=str(chk["actual"]),
                        code_ref=code_ref,
                        code_excerpt=read_code_excerpt_for_ref(self.repo_root, code_ref),
                        replay_command=_build_replay_command(
                            scenario.scenario_id, ident_id, flags_bool
                        ),
                        runtime_ms=runtime_ms,
                    )
                )

        return checks

    def _mark_cases_unknown(
        self,
        scenario: ScenarioManifest,
        candidate_id: str,
        cases: list[dict],
        ident_by_id: dict,
        reason: str,
    ) -> list[CheckResult]:
        out: list[CheckResult] = []
        for case in cases:
            ident = ident_by_id[case["identity_id"]]
            for inv in scenario.invariants:
                out.append(
                    CheckResult(
                        witness_id=_make_witness_id(
                            scenario.scenario_id,
                            candidate_id,
                            ident.identity_id,
                            inv.invariant_id,
                        ),
                        scenario_id=scenario.scenario_id,
                        candidate_id=candidate_id,
                        identity_id=ident.identity_id,
                        identity_label=ident.label,
                        cohort_tags=ident.cohort_tags,
                        traits=dict(ident.traits),
                        resolved_flags=dict(case.get("flags", {})),
                        invariant_id=inv.invariant_id,
                        invariant_title=inv.title,
                        status=CheckStatus.UNKNOWN,
                        expected=inv.description,
                        actual="UNKNOWN (runner failure)",
                        code_ref=inv.code_ref,
                        code_excerpt=read_code_excerpt_for_ref(self.repo_root, inv.code_ref),
                        replay_command=_build_replay_command(
                            scenario.scenario_id, ident.identity_id, case.get("flags", {})
                        ),
                        runtime_ms=0,
                        error_detail=reason,
                    )
                )
        return out
