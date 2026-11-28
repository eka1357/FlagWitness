"""Configuration loader and secret redaction utilities for FlagWitness."""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, Field, SecretStr, field_validator


def _find_repo_root() -> Path:
    """Locate the flagwitness repository root (containing AGENTS.md / fixtures/)."""
    here = Path(__file__).resolve()
    for parent in [here.parent, *here.parents]:
        if (parent / "AGENTS.md").exists() or (parent / "fixtures").exists():
            return parent
    return Path.cwd()


def _find_env_file(repo_root: Path) -> Path | None:
    """Locate .env in repo root first, then immediate parent folder."""
    candidates = [
        repo_root / ".env",
        repo_root.parent / ".env",
        Path.cwd() / ".env",
    ]
    for path in candidates:
        if path.is_file():
            return path
    return None


def _parse_dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        val = val.strip()
        if len(val) >= 2 and ((val[0] == val[-1] == '"') or (val[0] == val[-1] == "'")):
            val = val[1:-1]
        values[key.strip()] = val
    return values


class Settings(BaseModel):
    """Application settings with strict secret encapsulation and safe defaults."""

    repo_root: Path
    env_file_path: Path | None = None

    flagsmith_management_api_url: str = "https://api.flagsmith.com/api/v1"
    flagsmith_sdk_api_url: str = "https://edge.api.flagsmith.com/api/v1"
    flagsmith_management_token: SecretStr = SecretStr("")
    flagsmith_project_id: int = 0
    flagsmith_target_env_id: SecretStr = SecretStr("")
    flagsmith_target_sdk_key: SecretStr = SecretStr("")
    flagsmith_sandbox_env_id: SecretStr = SecretStr("")
    flagsmith_sandbox_sdk_key: SecretStr = SecretStr("")

    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-3.8-flash"

    enable_demo_writes: bool = False
    host: str = "127.0.0.1"
    port: int = 8000
    db_path: Path = Path("./.local/flagwitness.sqlite3")
    approval_ttl_seconds: int = Field(default=300, ge=30, le=3600)
    max_identities: int = Field(default=48, ge=1, le=64)
    max_candidates: int = Field(default=4, ge=1, le=8)
    max_llm_calls: int = Field(default=4, ge=0, le=10)
    run_timeout_seconds: int = Field(default=180, ge=15, le=600)
    provider_timeout_seconds: float = Field(default=12.0, ge=2.0, le=60.0)
    readback_timeout_seconds: float = Field(default=15.0, ge=2.0, le=60.0)
    api_url: str = "http://127.0.0.1:8000"
    web_origin: str = "http://127.0.0.1:3000"

    @field_validator("flagsmith_management_api_url", "flagsmith_sdk_api_url")
    @classmethod
    def _validate_provider_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("Provider URL must be a valid http(s) URL")
        return cleaned

    @property
    def management_base_origin(self) -> str:
        parsed = urlparse(self.flagsmith_management_api_url)
        return f"{parsed.scheme}://{parsed.netloc}"

    @property
    def management_host(self) -> str:
        return urlparse(self.flagsmith_management_api_url).netloc

    @property
    def sdk_host(self) -> str:
        return urlparse(self.flagsmith_sdk_api_url).netloc

    def validate_allowlist(self) -> None:
        """Enforce hard security invariant: sandbox != target and both configured."""
        t_env = self.flagsmith_target_env_id.get_secret_value().strip()
        s_env = self.flagsmith_sandbox_env_id.get_secret_value().strip()
        t_sdk = self.flagsmith_target_sdk_key.get_secret_value().strip()
        s_sdk = self.flagsmith_sandbox_sdk_key.get_secret_value().strip()

        if self.flagsmith_project_id <= 0:
            raise ValueError("FLAGSMITH_PROJECT_ID must be a positive integer.")
        if not t_env or not s_env:
            raise ValueError("Both target and sandbox environment identifiers must be set.")
        if not t_sdk or not s_sdk:
            raise ValueError("Both target and sandbox SDK keys must be set.")
        if t_env == s_env or t_sdk == s_sdk:
            raise ValueError(
                "Policy violation: sandbox environment cannot equal demo target environment."
            )

    def secret_values(self) -> list[str]:
        """Return non-empty secret strings to scrub from logs/errors/exports."""
        raw = [
            self.flagsmith_management_token.get_secret_value(),
            self.flagsmith_target_env_id.get_secret_value(),
            self.flagsmith_target_sdk_key.get_secret_value(),
            self.flagsmith_sandbox_env_id.get_secret_value(),
            self.flagsmith_sandbox_sdk_key.get_secret_value(),
            self.gemini_api_key.get_secret_value(),
        ]
        return sorted({s for s in raw if s and len(s) >= 6}, key=len, reverse=True)

    def redact(self, text: str) -> str:
        """Scrub all configured secret values and common auth headers from text."""
        if not text:
            return text
        out = text
        for secret in self.secret_values():
            out = out.replace(secret, "[REDACTED]")
        out = re.sub(
            r"(?i)(authorization|x-environment-key|x-goog-api-key)\s*[:=]\s*[^\s,;\"']+",
            r"\1=[REDACTED]",
            out,
        )
        out = re.sub(r"(?i)(api-key|token|bearer)\s+[a-zA-Z0-9._\-]{8,}", r"\1 [REDACTED]", out)
        return out

    def redact_obj(self, value: Any) -> Any:
        if isinstance(value, str):
            return self.redact(value)
        if isinstance(value, dict):
            redacted: dict[str, Any] = {}
            for k, v in value.items():
                kl = str(k).lower()
                if any(s in kl for s in ("token", "secret", "api_key", "sdk_key", "authorization")):
                    redacted[k] = "[REDACTED]"
                else:
                    redacted[k] = self.redact_obj(v)
            return redacted
        if isinstance(value, list):
            return [self.redact_obj(item) for item in value]
        return value


def load_settings(override_env: dict[str, str] | None = None) -> Settings:
    """Load settings from process environment and local .env file."""
    repo_root = _find_repo_root()
    env_file = _find_env_file(repo_root)
    merged: dict[str, str] = {}
    if env_file is not None:
        merged.update(_parse_dotenv(env_file))
    # Process environment overrides .env file
    for key, val in os.environ.items():
        if key.startswith(("FLAGSMITH_", "GEMINI_", "FLAGWITNESS_")):
            merged[key] = val
    if override_env:
        merged.update(override_env)

    def _get(name: str, default: str = "") -> str:
        val = merged.get(name, "").strip()
        return val if val else default

    def _bool(name: str, default: bool = False) -> bool:
        val = merged.get(name, "").strip().lower()
        if not val:
            return default
        return val in {"1", "true", "yes", "on"}

    def _int(name: str, default: int) -> int:
        val = merged.get(name, "").strip()
        return int(val) if val else default

    raw_db = Path(_get("FLAGWITNESS_DB_PATH", "./.local/flagwitness.sqlite3"))
    db_path = raw_db if raw_db.is_absolute() else (repo_root / raw_db).resolve()

    return Settings(
        repo_root=repo_root,
        env_file_path=env_file,
        flagsmith_management_api_url=_get(
            "FLAGSMITH_MANAGEMENT_API_URL", "https://api.flagsmith.com/api/v1"
        ),
        flagsmith_sdk_api_url=_get(
            "FLAGSMITH_SDK_API_URL", "https://edge.api.flagsmith.com/api/v1"
        ),
        flagsmith_management_token=SecretStr(_get("FLAGSMITH_MANAGEMENT_TOKEN")),
        flagsmith_project_id=_int("FLAGSMITH_PROJECT_ID", 0),
        flagsmith_target_env_id=SecretStr(_get("FLAGSMITH_TARGET_ENV_ID")),
        flagsmith_target_sdk_key=SecretStr(_get("FLAGSMITH_TARGET_SDK_KEY")),
        flagsmith_sandbox_env_id=SecretStr(_get("FLAGSMITH_SANDBOX_ENV_ID")),
        flagsmith_sandbox_sdk_key=SecretStr(_get("FLAGSMITH_SANDBOX_SDK_KEY")),
        gemini_api_key=SecretStr(_get("GEMINI_API_KEY")),
        gemini_model=_get("GEMINI_MODEL", "gemini-3.8-flash"),
        enable_demo_writes=_bool("FLAGWITNESS_ENABLE_DEMO_WRITES", False),
        host=_get("FLAGWITNESS_HOST", "127.0.0.1"),
        port=_int("FLAGWITNESS_PORT", 8000),
        db_path=db_path,
        approval_ttl_seconds=_int("FLAGWITNESS_APPROVAL_TTL_SECONDS", 300),
        max_identities=_int("FLAGWITNESS_MAX_IDENTITIES", 48),
        max_candidates=_int("FLAGWITNESS_MAX_CANDIDATES", 4),
        max_llm_calls=_int("FLAGWITNESS_MAX_LLM_CALLS", 4),
        run_timeout_seconds=_int("FLAGWITNESS_RUN_TIMEOUT_SECONDS", 180),
        api_url=_get("FLAGWITNESS_API_URL", "http://127.0.0.1:8000"),
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()
