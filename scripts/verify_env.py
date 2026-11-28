"""Verify local FlagWitness configuration, Flagsmith connectivity, and Gemini runtime model."""

from __future__ import annotations

import json
import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parent.parent / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from google import genai  # noqa: E402
from google.genai import types  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from flagwitness.config import load_settings  # noqa: E402
from flagwitness.integrations.flagsmith import LiveFlagsmithProvider  # noqa: E402


class _GeminiProbe(BaseModel):
    ok: bool


def main() -> int:
    settings = load_settings()
    settings.validate_allowlist()

    provider = LiveFlagsmithProvider(settings)
    health = provider.check_health()

    gemini_ok = False
    gemini_error: str | None = None
    gemini_tokens: int | None = None
    try:
        client = genai.Client(api_key=settings.gemini_api_key.get_secret_value())
        resp = client.models.generate_content(
            model=settings.gemini_model,
            contents='Return JSON {"ok": true}',
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=_GeminiProbe,
                temperature=0.0,
                max_output_tokens=1024,
            ),
        )
        parsed = _GeminiProbe.model_validate_json(resp.text)
        gemini_ok = parsed.ok
        if resp.usage_metadata:
            gemini_tokens = resp.usage_metadata.total_token_count
    except Exception as exc:
        gemini_error = settings.redact(str(exc))

    report = {
        "flagsmith": {
            "connected": health.connected,
            "management_host": health.management_host,
            "sdk_host": health.sdk_host,
            "project_id": health.project_id,
            "project_name": health.project_name,
            "sandbox": health.sandbox.model_dump() if health.sandbox else None,
            "target": health.target.model_dump() if health.target else None,
            "error": health.error,
        },
        "gemini": {
            "connected": gemini_ok,
            "model": settings.gemini_model,
            "tokens": gemini_tokens,
            "error": gemini_error,
        },
        "demo_writes_enabled": settings.enable_demo_writes,
    }
    print(json.dumps(report, indent=2))
    return 0 if (health.connected and gemini_ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
