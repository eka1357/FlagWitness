"""FastAPI HTTP contract, same-origin guard, and scrubbed report export tests."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from flagwitness.config import load_settings
from flagwitness.domain.models import StrategyKind
from flagwitness.main import create_app
from tests.test_safety_matrix import FakeFlagProvider


def _make_client(tmp_path: Path, enable_writes: bool = True) -> TestClient:
    cfg = load_settings(
        override_env={
            "FLAGSMITH_PROJECT_ID": "999",
            "FLAGSMITH_MANAGEMENT_TOKEN": "secret-token-should-never-appear-123",
            "FLAGSMITH_TARGET_ENV_ID": "secret-target-env-id-456",
            "FLAGSMITH_SANDBOX_ENV_ID": "secret-sandbox-env-id-789",
            "FLAGSMITH_TARGET_SDK_KEY": "secret-target-sdk-456",
            "FLAGSMITH_SANDBOX_SDK_KEY": "secret-sandbox-sdk-789",
            "GEMINI_API_KEY": "AIzaSecretUnitTestKey999999",
            "FLAGWITNESS_ENABLE_DEMO_WRITES": "true" if enable_writes else "false",
            "FLAGWITNESS_DB_PATH": str(tmp_path / "api_test.sqlite3"),
        }
    )
    app = create_app(settings=cfg, provider=FakeFlagProvider())
    return TestClient(app)


def test_health_and_demo_catalog_contain_no_secrets(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"
    assert "secret-token" not in h.text
    assert "secret-target-env-id" not in h.text
    assert "AIzaSecret" not in h.text

    d = client.get("/v1/demo")
    assert d.status_code == 200
    body = d.json()
    assert len(body["scenarios"]) == 3
    assert any(s["held_out"] for s in body["scenarios"])
    assert "secret-token" not in d.text
    assert "secret-target-env-id" not in d.text


def test_cross_origin_mutation_blocked(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    r = client.post(
        "/v1/runs",
        headers={"Origin": "https://evil.example.com"},
        json={"scenario_id": "checkout_tax_v2", "intent": "Enable new_checkout", "strategy": "deterministic_baseline"},
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "ORIGIN_FORBIDDEN"


def test_report_export_json_and_markdown_scrubbed(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    container = client.app.state.container
    run = container.orchestrator.create_and_start_run(
        "checkout_tax_v2",
        "Enable new_checkout globally",
        strategy=StrategyKind.DETERMINISTIC_BASELINE,
        sync=True,
    )
    rep_json = client.get(f"/v1/runs/{run.run_id}/report?format=json")
    assert rep_json.status_code == 200
    assert rep_json.json()["schema_version"] == "flagwitness.report.v1"
    for leak in ("secret-token-should-never-appear-123", "secret-target-env-id-456", "AIzaSecretUnitTestKey999999"):
        assert leak not in rep_json.text

    rep_md = client.get(f"/v1/runs/{run.run_id}/report?format=markdown")
    assert rep_md.status_code == 200
    assert "# FlagWitness Evidence Report" in rep_md.text
    for leak in ("secret-token-should-never-appear-123", "secret-target-env-id-456", "AIzaSecretUnitTestKey999999"):
        assert leak not in rep_md.text
