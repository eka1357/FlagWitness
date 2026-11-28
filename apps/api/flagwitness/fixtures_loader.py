"""Fixture manifest loader, manifest hashing, and sanitized source excerpts."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from flagwitness.domain.digest import sha256_canonical
from flagwitness.domain.models import ScenarioManifest

SCENARIO_FILES = (
    "fixtures/checkout/manifest.json",
    "fixtures/entitlements/manifest.json",
    "fixtures/refunds/manifest.json",
)


def load_scenarios(repo_root: Path) -> dict[str, ScenarioManifest]:
    """Load all checked-in synthetic scenario manifests with frozen SHA-256 hashes."""
    scenarios: dict[str, ScenarioManifest] = {}
    for rel_path in SCENARIO_FILES:
        full_path = repo_root / rel_path
        raw = json.loads(full_path.read_text(encoding="utf-8"))
        manifest_hash = sha256_canonical(raw)
        raw["manifest_hash"] = manifest_hash
        manifest = ScenarioManifest.model_validate(raw)
        scenarios[manifest.scenario_id] = manifest
    return scenarios


def load_seed_manifest(repo_root: Path) -> dict:
    return json.loads((repo_root / "fixtures" / "seed_manifest.json").read_text(encoding="utf-8"))


def read_source_excerpts(repo_root: Path, rel_paths: list[str], max_chars: int = 6000) -> str:
    """Read reviewed fixture source code with line numbers for planner context."""
    parts: list[str] = []
    for rel in rel_paths:
        # Strict path containment inside fixtures/
        target = (repo_root / rel).resolve()
        fixtures_root = (repo_root / "fixtures").resolve()
        if not str(target).startswith(str(fixtures_root)) or not target.is_file():
            continue
        lines = target.read_text(encoding="utf-8").splitlines()
        numbered = "\n".join(f"L{idx + 1:02d}: {line}" for idx, line in enumerate(lines))
        parts.append(f"--- FILE: {rel} ---\n{numbered}")
    combined = "\n\n".join(parts)
    return combined[:max_chars]


def read_code_excerpt_for_ref(repo_root: Path, code_ref: str) -> str:
    """Extract a short numbered excerpt for a code_ref like 'fixtures/checkout/app.py:L39-L51'."""
    if ":" not in code_ref:
        return ""
    rel_path, line_spec = code_ref.rsplit(":", 1)
    target = (repo_root / rel_path).resolve()
    fixtures_root = (repo_root / "fixtures").resolve()
    if not str(target).startswith(str(fixtures_root)) or not target.is_file():
        return ""
    try:
        span = line_spec.replace("L", "")
        if "-" in span:
            s_str, e_str = span.split("-", 1)
            start_line, end_line = int(s_str), int(e_str)
        else:
            start_line = end_line = int(span)
    except ValueError:
        return ""
    lines = target.read_text(encoding="utf-8").splitlines()
    start_idx = max(0, start_line - 2)
    end_idx = min(len(lines), end_line + 1)
    return "\n".join(f"L{i + 1:02d} | {lines[i]}" for i in range(start_idx, end_idx))


def get_repo_revision(repo_root: Path) -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        rev = res.stdout.strip()
        return rev if rev else "uncommitted"
    except Exception:
        return "unknown"
