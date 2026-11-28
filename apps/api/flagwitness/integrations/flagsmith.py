"""Flagsmith Management API (v1 + __future__ v2) and official Python SDK adapter."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx
from flagsmith import Flagsmith

from flagwitness.config import Settings
from flagwitness.domain.digest import compute_snapshot_digest
from flagwitness.domain.models import (
    EnvironmentInfo,
    EnvironmentSnapshot,
    EnvRole,
    FeatureConfig,
    FixtureIdentitySpec,
    FlagOperation,
    IdentityResolution,
    OperationAction,
    ResolvedFlag,
    SegmentCondition,
    SegmentDefinition,
    SegmentOverrideState,
    SegmentRule,
)


class ProviderError(RuntimeError):
    """Base scrubbed Flagsmith provider error."""


class DriftDetectedError(ProviderError):
    """Raised when live environment digest does not match expected digest before write."""


class AmbiguousWriteError(ProviderError):
    """Raised when a mutation timed out or failed ambiguously (requires reconciliation)."""


class ReadbackTimeoutError(ProviderError):
    """Raised when Edge SDK readback did not converge within bounded timeout."""


@dataclass
class ProviderStats:
    management_reads: int = 0
    management_writes: int = 0
    provider_evaluations: int = 0


@dataclass
class ProviderHealth:
    connected: bool
    management_host: str
    sdk_host: str
    project_id: int
    project_name: str
    sandbox: EnvironmentInfo | None = None
    target: EnvironmentInfo | None = None
    error: str | None = None


class FlagProvider(Protocol):
    """Provider contract for Flagsmith live adapter and unit-test fakes."""

    stats: ProviderStats

    def check_health(self) -> ProviderHealth: ...

    def get_environment_info(self, env_role: EnvRole) -> EnvironmentInfo: ...

    def read_snapshot(
        self, env_role: EnvRole, feature_names: list[str] | None = None
    ) -> EnvironmentSnapshot: ...

    def apply_operations(
        self,
        env_role: EnvRole,
        operations: list[FlagOperation],
        expected_digest: str | None = None,
        feature_scope: list[str] | None = None,
        sentinel_identities: list[FixtureIdentitySpec] | None = None,
    ) -> EnvironmentSnapshot: ...

    def resolve_identities(
        self,
        env_role: EnvRole,
        identities: list[FixtureIdentitySpec],
        required_flags: list[str],
    ) -> list[IdentityResolution]: ...


def _parse_segment_rule(raw: dict[str, Any]) -> SegmentRule:
    conditions = [
        SegmentCondition(
            property=str(c.get("property", "")),
            operator=str(c.get("operator", "")),
            value=str(c.get("value", "")),
        )
        for c in (raw.get("conditions") or [])
    ]
    nested = [_parse_segment_rule(r) for r in (raw.get("rules") or [])]
    return SegmentRule(
        type=str(raw.get("type", "ALL")),
        conditions=conditions,
        rules=nested,
    )


def _extract_future_value(val_obj: Any) -> str | int | bool | None:
    if val_obj is None:
        return None
    if isinstance(val_obj, dict):
        vtype = val_obj.get("type")
        raw = val_obj.get("value")
        if raw is None:
            return None
        if vtype == "integer":
            try:
                return int(raw)
            except (TypeError, ValueError):
                return raw
        if vtype == "boolean":
            if isinstance(raw, bool):
                return raw
            return str(raw).lower() == "true"
        return str(raw)
    return val_obj


def _encode_future_value(val: str | int | bool | None) -> dict[str, Any] | None:
    if val is None:
        return None
    if isinstance(val, bool):
        return {"type": "boolean", "value": "true" if val else "false"}
    if isinstance(val, int):
        return {"type": "integer", "value": str(val)}
    return {"type": "string", "value": str(val)}


def _eval_rule_locally(rule: SegmentRule, traits: dict[str, Any]) -> bool:
    """Evaluate a Flagsmith segment rule locally solely for sentinel readback checks."""
    cond_results: list[bool] = []
    for cond in rule.conditions:
        val = traits.get(cond.property)
        sval = "" if val is None else str(val)
        if cond.operator == "EQUAL":
            cond_results.append(sval == cond.value)
        elif cond.operator == "NOT_EQUAL":
            cond_results.append(sval != cond.value)
        elif cond.operator == "CONTAINS":
            cond_results.append(cond.value in sval)
        else:
            cond_results.append(False)

    nested_results = [_eval_rule_locally(r, traits) for r in rule.rules]
    all_results = cond_results + nested_results
    if not all_results:
        return True
    rtype = rule.type.upper()
    if rtype == "ALL":
        return all(all_results)
    if rtype == "ANY":
        return any(all_results)
    if rtype == "NONE":
        return not any(all_results)
    return False


def predict_feature_enabled_for_traits(
    feat: FeatureConfig,
    segments_by_name: dict[str, SegmentDefinition],
    traits: dict[str, Any],
) -> bool:
    """Predict expected boolean state for a feature given traits (used to poll Edge convergence)."""
    for ov in sorted(feat.segment_overrides, key=lambda o: o.priority):
        seg = segments_by_name.get(ov.segment_name)
        if seg and seg.rules and all(_eval_rule_locally(r, traits) for r in seg.rules):
            return ov.enabled
    return feat.enabled


@dataclass
class LiveFlagsmithProvider:
    """Real Flagsmith Cloud/Self-Host adapter using Management API + Python SDK."""

    settings: Settings
    stats: ProviderStats = field(default_factory=ProviderStats)
    _env_cache: dict[EnvRole, EnvironmentInfo] = field(default_factory=dict)
    _sdk_clients: dict[EnvRole, Flagsmith] = field(default_factory=dict)
    _http_client: httpx.Client | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        self.settings.validate_allowlist()

    def _client(self) -> httpx.Client:
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.Client(
                timeout=self.settings.provider_timeout_seconds,
                limits=httpx.Limits(max_connections=12, max_keepalive_connections=8),
            )
        return self._http_client

    def _mgmt_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Api-Key {self.settings.flagsmith_management_token.get_secret_value()}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def _env_api_key(self, env_role: EnvRole) -> str:
        if env_role == EnvRole.SANDBOX:
            return self.settings.flagsmith_sandbox_env_id.get_secret_value()
        if env_role == EnvRole.TARGET:
            return self.settings.flagsmith_target_env_id.get_secret_value()
        raise ProviderError(f"Unknown environment role: {env_role}")

    def _sdk_client(self, env_role: EnvRole) -> Flagsmith:
        if env_role not in self._sdk_clients:
            if env_role == EnvRole.SANDBOX:
                sdk_key = self.settings.flagsmith_sandbox_sdk_key.get_secret_value()
            elif env_role == EnvRole.TARGET:
                sdk_key = self.settings.flagsmith_target_sdk_key.get_secret_value()
            else:
                raise ProviderError(f"Unknown environment role: {env_role}")
            self._sdk_clients[env_role] = Flagsmith(
                environment_key=sdk_key,
                api_url=self.settings.flagsmith_sdk_api_url.rstrip("/") + "/",
                request_timeout_seconds=int(self.settings.provider_timeout_seconds),
            )
        return self._sdk_clients[env_role]

    def _safe_get_json(self, url: str, retries: int = 2) -> Any:
        """Bounded retry GET for idempotent reads; fails closed on 429 or persistent errors."""
        last_err: Exception | None = None
        for attempt in range(retries + 1):
            try:
                resp = self._client().get(url, headers=self._mgmt_headers())
                self.stats.management_reads += 1
                if resp.status_code == 429:
                    raise ProviderError(
                        "Flagsmith Management API rate limit (HTTP 429) exceeded."
                    )
                if resp.status_code >= 500 and attempt < retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                if resp.status_code >= 400:
                    body = self.settings.redact(resp.text[:300])
                    raise ProviderError(
                        f"Flagsmith read failed (HTTP {resp.status_code}): {body}"
                    )
                return resp.json()
            except ProviderError:
                raise
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_err = exc
                if attempt < retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
        raise ProviderError(
            f"Flagsmith Management API request failed after retries: {self.settings.redact(str(last_err))}"
        )

    def _get_paginated(self, url: str) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        next_url: str | None = url
        pages = 0
        while next_url and pages < 20:
            data = self._safe_get_json(next_url)
            if isinstance(data, list):
                results.extend(data)
                break
            if isinstance(data, dict):
                results.extend(data.get("results") or [])
                next_url = data.get("next")
            else:
                break
            pages += 1
        return results

    def _load_environments(self) -> tuple[str, dict[EnvRole, EnvironmentInfo]]:
        pid = self.settings.flagsmith_project_id
        mgmt = self.settings.flagsmith_management_api_url
        proj = self._safe_get_json(f"{mgmt}/projects/{pid}/")
        project_name = str(proj.get("name", f"project-{pid}"))

        raw_envs = self._get_paginated(f"{mgmt}/environments/?project={pid}")
        target_key = self.settings.flagsmith_target_env_id.get_secret_value()
        sandbox_key = self.settings.flagsmith_sandbox_env_id.get_secret_value()

        found: dict[EnvRole, EnvironmentInfo] = {}
        for item in raw_envs:
            ak = str(item.get("api_key", ""))
            num_id = int(item["id"])
            if ak == target_key or str(num_id) == target_key:
                found[EnvRole.TARGET] = EnvironmentInfo(
                    role=EnvRole.TARGET,
                    env_numeric_id=num_id,
                    name=str(item.get("name", "fw-target")),
                    project_id=pid,
                    project_name=project_name,
                    use_v2_feature_versioning=bool(item.get("use_v2_feature_versioning", True)),
                )
            elif ak == sandbox_key or str(num_id) == sandbox_key:
                found[EnvRole.SANDBOX] = EnvironmentInfo(
                    role=EnvRole.SANDBOX,
                    env_numeric_id=num_id,
                    name=str(item.get("name", "fw-sandbox")),
                    project_id=pid,
                    project_name=project_name,
                    use_v2_feature_versioning=bool(item.get("use_v2_feature_versioning", True)),
                )

        if EnvRole.TARGET not in found or EnvRole.SANDBOX not in found:
            raise ProviderError(
                "Configured target or sandbox environment not found in allowlisted Flagsmith project."
            )
        if found[EnvRole.TARGET].env_numeric_id == found[EnvRole.SANDBOX].env_numeric_id:
            raise ProviderError("Sandbox and target resolved to the same environment ID.")
        self._env_cache = found
        return project_name, found

    def get_environment_info(self, env_role: EnvRole) -> EnvironmentInfo:
        if env_role not in self._env_cache:
            self._load_environments()
        return self._env_cache[env_role]

    def check_health(self) -> ProviderHealth:
        try:
            project_name, envs = self._load_environments()
            # Also verify live SDK reachability for both environments (transient no-op probe)
            for role in (EnvRole.SANDBOX, EnvRole.TARGET):
                sdk = self._sdk_client(role)
                sdk.get_identity_flags("fw-health-probe", traits={"fw_probe": "true"}, transient=True)
                self.stats.provider_evaluations += 1
            return ProviderHealth(
                connected=True,
                management_host=self.settings.management_host,
                sdk_host=self.settings.sdk_host,
                project_id=self.settings.flagsmith_project_id,
                project_name=project_name,
                sandbox=envs[EnvRole.SANDBOX],
                target=envs[EnvRole.TARGET],
            )
        except Exception as exc:
            return ProviderHealth(
                connected=False,
                management_host=self.settings.management_host,
                sdk_host=self.settings.sdk_host,
                project_id=self.settings.flagsmith_project_id,
                project_name="unknown",
                error=self.settings.redact(str(exc)),
            )

    def _fetch_feature_future_state(
        self,
        env_key: str,
        feature_id: int,
        feature_name: str,
        seg_id_to_name: dict[int, str],
    ) -> FeatureConfig:
        url = (
            f"{self.settings.management_base_origin}/api/__future__/environments/"
            f"{env_key}/features/{feature_id}/"
        )
        data = self._safe_get_json(url)
        env_default = data.get("environment_default") or {}
        raw_overrides = data.get("segment_overrides") or []
        overrides: list[SegmentOverrideState] = []
        for idx, ov in enumerate(raw_overrides):
            raw_seg = ov["segment"]
            seg_id = int(raw_seg["id"]) if isinstance(raw_seg, dict) else int(raw_seg)
            overrides.append(
                SegmentOverrideState(
                    segment_id=seg_id,
                    segment_name=seg_id_to_name.get(seg_id, f"segment-{seg_id}"),
                    priority=int(ov.get("priority", idx)),
                    enabled=bool(ov.get("enabled", False)),
                    value=_extract_future_value(ov.get("value")),
                )
            )
        overrides.sort(key=lambda o: (o.priority, o.segment_name))
        return FeatureConfig(
            feature_id=feature_id,
            name=feature_name,
            enabled=bool(env_default.get("enabled", False)),
            value=_extract_future_value(env_default.get("value")),
            segment_overrides=overrides,
        )

    def read_snapshot(
        self,
        env_role: EnvRole,
        feature_names: list[str] | None = None,
    ) -> EnvironmentSnapshot:
        info = self.get_environment_info(env_role)
        env_key = self._env_api_key(env_role)
        pid = self.settings.flagsmith_project_id
        mgmt = self.settings.flagsmith_management_api_url

        raw_segments = self._get_paginated(f"{mgmt}/projects/{pid}/segments/")
        segments = [
            SegmentDefinition(
                segment_id=int(s["id"]),
                name=str(s["name"]),
                description=str(s.get("description") or ""),
                rules=[_parse_segment_rule(r) for r in (s.get("rules") or [])],
            )
            for s in raw_segments
        ]
        segments.sort(key=lambda s: s.name)
        seg_id_to_name = {s.segment_id: s.name for s in segments}

        raw_features = self._get_paginated(f"{mgmt}/projects/{pid}/features/")
        allowed_set = set(feature_names) if feature_names is not None else None
        selected = [
            f
            for f in raw_features
            if allowed_set is None or str(f["name"]) in allowed_set
        ]

        features: list[FeatureConfig] = []
        with ThreadPoolExecutor(max_workers=min(4, max(1, len(selected)))) as pool:
            futures = [
                pool.submit(
                    self._fetch_feature_future_state,
                    env_key,
                    int(f["id"]),
                    str(f["name"]),
                    seg_id_to_name,
                )
                for f in selected
            ]
            for fut in as_completed(futures):
                features.append(fut.result())

        features.sort(key=lambda f: f.name)
        digest = compute_snapshot_digest(features, segments)
        return EnvironmentSnapshot(
            env_role=env_role,
            env_numeric_id=info.env_numeric_id,
            env_name=info.name,
            project_id=pid,
            features=features,
            segments=segments,
            digest=digest,
        )

    def _put_feature_future_state(
        self,
        env_key: str,
        feature_id: int,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        """Single non-retried write via Flagsmith v2 __future__ endpoint."""
        url = (
            f"{self.settings.management_base_origin}/api/__future__/environments/"
            f"{env_key}/features/{feature_id}/"
        )
        try:
            resp = self._client().put(url, headers=self._mgmt_headers(), json=payload)
            self.stats.management_writes += 1
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise AmbiguousWriteError(
                f"Write transport/timeout error; outcome unknown and requires readback: {self.settings.redact(str(exc))}"
            ) from exc

        if resp.status_code == 429:
            raise ProviderError("Flagsmith write rejected: HTTP 429 rate limit.")
        if resp.status_code >= 500:
            raise AmbiguousWriteError(
                f"Flagsmith returned HTTP {resp.status_code} during write; outcome unknown."
            )
        if resp.status_code >= 400:
            body = self.settings.redact(resp.text[:350])
            raise ProviderError(f"Flagsmith write rejected (HTTP {resp.status_code}): {body}")
        return resp.json()

    def apply_operations(
        self,
        env_role: EnvRole,
        operations: list[FlagOperation],
        expected_digest: str | None = None,
        feature_scope: list[str] | None = None,
        sentinel_identities: list[FixtureIdentitySpec] | None = None,
    ) -> EnvironmentSnapshot:
        """Apply bounded operations, verify Management readback, and poll Edge SDK convergence."""
        if not operations:
            return self.read_snapshot(env_role, feature_names=feature_scope)

        before = self.read_snapshot(env_role, feature_names=feature_scope)
        if expected_digest is not None and before.digest != expected_digest:
            raise DriftDetectedError(
                f"Environment '{before.env_name}' drifted before write: expected {expected_digest[:12]}, got {before.digest[:12]}."
            )

        feature_map = {f.name: f for f in before.features}
        segment_map = {s.name: s for s in before.segments}
        env_key = self._env_api_key(env_role)

        # Group operations by feature so each feature publishes one clean v2 version
        ops_by_feature: dict[str, list[FlagOperation]] = {}
        for op in operations:
            if op.feature_name not in feature_map:
                raise ProviderError(
                    f"Feature '{op.feature_name}' not found in environment '{before.env_name}'."
                )
            ops_by_feature.setdefault(op.feature_name, []).append(op)

        expected_features: dict[str, FeatureConfig] = {}

        for feat_name, feat_ops in ops_by_feature.items():
            current = feature_map[feat_name]
            new_enabled = current.enabled
            new_value = current.value
            overrides_by_seg: dict[str, SegmentOverrideState] = {
                ov.segment_name: ov for ov in current.segment_overrides
            }

            for op in feat_ops:
                if op.action == OperationAction.SET_DEFAULT:
                    assert op.enabled is not None
                    new_enabled = op.enabled
                    if op.value is not None:
                        new_value = op.value
                elif op.action == OperationAction.UPSERT_SEGMENT_OVERRIDE:
                    assert op.segment_name is not None and op.enabled is not None
                    seg_def = segment_map.get(op.segment_name)
                    if seg_def is None:
                        raise ProviderError(f"Segment '{op.segment_name}' not found in project.")
                    existing = overrides_by_seg.get(op.segment_name)
                    prio = (
                        op.priority
                        if op.priority is not None
                        else (existing.priority if existing else len(overrides_by_seg))
                    )
                    val = op.value if op.value is not None else (existing.value if existing else None)
                    overrides_by_seg[op.segment_name] = SegmentOverrideState(
                        segment_id=seg_def.segment_id,
                        segment_name=seg_def.name,
                        priority=prio,
                        enabled=op.enabled,
                        value=val,
                    )
                elif op.action == OperationAction.DELETE_SEGMENT_OVERRIDE:
                    assert op.segment_name is not None
                    overrides_by_seg.pop(op.segment_name, None)

            ordered_overrides = sorted(
                overrides_by_seg.values(), key=lambda o: (o.priority, o.segment_name)
            )
            # Re-normalize sequential priorities 0..N-1 for Flagsmith v2 consistency
            normalized_overrides = [
                SegmentOverrideState(
                    segment_id=ov.segment_id,
                    segment_name=ov.segment_name,
                    priority=idx,
                    enabled=ov.enabled,
                    value=ov.value,
                )
                for idx, ov in enumerate(ordered_overrides)
            ]

            payload = {
                "environment_default": {
                    "enabled": new_enabled,
                    "value": _encode_future_value(new_value),
                },
                "segment_overrides": [
                    {
                        "segment": {"id": ov.segment_id},
                        "priority": ov.priority,
                        "enabled": ov.enabled,
                        "value": _encode_future_value(ov.value),
                    }
                    for ov in normalized_overrides
                ],
            }
            self._put_feature_future_state(env_key, current.feature_id, payload)
            expected_features[feat_name] = FeatureConfig(
                feature_id=current.feature_id,
                name=feat_name,
                enabled=new_enabled,
                value=new_value,
                segment_overrides=normalized_overrides,
            )

        # Management API readback verification
        after = self.read_snapshot(env_role, feature_names=feature_scope)
        after_map = {f.name: f for f in after.features}
        for feat_name, exp in expected_features.items():
            got = after_map.get(feat_name)
            if got is None or got.enabled != exp.enabled or len(got.segment_overrides) != len(exp.segment_overrides):
                raise AmbiguousWriteError(
                    f"Management API readback mismatch on '{feat_name}' after write."
                )

        # Poll Edge SDK convergence on sentinel identities so subsequent evals never see stale cache
        self._wait_for_edge_convergence(
            env_role=env_role,
            expected_features=expected_features,
            segments_by_name=segment_map,
            sentinel_identities=sentinel_identities,
        )
        return after

    def _wait_for_edge_convergence(
        self,
        env_role: EnvRole,
        expected_features: dict[str, FeatureConfig],
        segments_by_name: dict[str, SegmentDefinition],
        sentinel_identities: list[FixtureIdentitySpec] | None = None,
    ) -> None:
        """Poll Edge SDK until modified feature states propagate for sentinel identities."""
        sdk = self._sdk_client(env_role)
        # Pick up to 3 representative sentinels: one matching each touched override + one default
        probes: list[tuple[str, dict[str, Any]]] = []
        if sentinel_identities:
            touched_segments = {
                ov.segment_name
                for feat in expected_features.values()
                for ov in feat.segment_overrides
            }
            picked_ids: set[str] = set()
            for seg_name in sorted(touched_segments):
                seg = segments_by_name.get(seg_name)
                if not seg:
                    continue
                for ident in sentinel_identities:
                    if ident.identity_id not in picked_ids and all(
                        _eval_rule_locally(r, ident.traits) for r in seg.rules
                    ):
                        probes.append((ident.identity_id, dict(ident.traits)))
                        picked_ids.add(ident.identity_id)
                        break
            # Always include one non-overridden default identity if available
            for ident in sentinel_identities:
                if ident.identity_id not in picked_ids:
                    probes.append((ident.identity_id, dict(ident.traits)))
                    picked_ids.add(ident.identity_id)
                    if len(probes) >= 3:
                        break
        if not probes:
            probes = [("fw-edge-sentinel", {"fw_sentinel": "true"})]

        deadline = time.monotonic() + self.settings.readback_timeout_seconds
        while time.monotonic() < deadline:
            all_match = True
            for ident_id, traits in probes:
                try:
                    flags_obj = sdk.get_identity_flags(ident_id, traits=traits, transient=True)
                    self.stats.provider_evaluations += 1
                    for feat_name, exp_feat in expected_features.items():
                        flag = flags_obj.flags.get(feat_name)
                        if flag is None:
                            all_match = False
                            break
                        expected_bool = predict_feature_enabled_for_traits(
                            exp_feat, segments_by_name, traits
                        )
                        if bool(flag.enabled) != expected_bool:
                            all_match = False
                            break
                except Exception:
                    all_match = False
                if not all_match:
                    break
            if all_match:
                return
            time.sleep(0.6)

        raise ReadbackTimeoutError(
            f"Flagsmith Edge SDK did not converge within {self.settings.readback_timeout_seconds:.0f}s."
        )

    def _resolve_single_identity(
        self,
        env_role: EnvRole,
        identity: FixtureIdentitySpec,
        required_flags: list[str],
    ) -> IdentityResolution:
        sdk = self._sdk_client(env_role)
        t0 = time.perf_counter()
        last_err: str | None = None
        for attempt in range(2):
            try:
                flags_obj = sdk.get_identity_flags(
                    identity.identity_id,
                    traits=dict(identity.traits),
                    transient=True,
                )
                self.stats.provider_evaluations += 1
                elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
                resolved: dict[str, ResolvedFlag] = {}
                missing: list[str] = []
                for fname in required_flags:
                    flag = flags_obj.flags.get(fname)
                    if flag is None:
                        missing.append(fname)
                    else:
                        resolved[fname] = ResolvedFlag(
                            name=fname,
                            enabled=bool(flag.enabled),
                            value=flag.value,
                        )
                if missing:
                    return IdentityResolution(
                        identity_id=identity.identity_id,
                        traits=dict(identity.traits),
                        flags=resolved,
                        ok=False,
                        error=f"Missing required flag(s) in SDK response: {', '.join(missing)}",
                        latency_ms=elapsed_ms,
                    )
                return IdentityResolution(
                    identity_id=identity.identity_id,
                    traits=dict(identity.traits),
                    flags=resolved,
                    ok=True,
                    latency_ms=elapsed_ms,
                )
            except Exception as exc:
                last_err = self.settings.redact(str(exc))
                if attempt == 0:
                    time.sleep(0.4)
        elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
        return IdentityResolution(
            identity_id=identity.identity_id,
            traits=dict(identity.traits),
            flags={},
            ok=False,
            error=f"Flagsmith SDK resolution error: {last_err}",
            latency_ms=elapsed_ms,
        )

    def resolve_identities(
        self,
        env_role: EnvRole,
        identities: list[FixtureIdentitySpec],
        required_flags: list[str],
    ) -> list[IdentityResolution]:
        """Resolve all synthetic identities against real Flagsmith Edge SDK using bounded parallelism."""
        results_by_id: dict[str, IdentityResolution] = {}
        workers = min(6, max(1, len(identities)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            future_map = {
                pool.submit(
                    self._resolve_single_identity, env_role, ident, required_flags
                ): ident.identity_id
                for ident in identities
            }
            for fut in as_completed(future_map):
                ident_id = future_map[fut]
                try:
                    results_by_id[ident_id] = fut.result()
                except Exception as exc:
                    results_by_id[ident_id] = IdentityResolution(
                        identity_id=ident_id,
                        traits={},
                        flags={},
                        ok=False,
                        error=self.settings.redact(str(exc)),
                    )
        return [results_by_id[ident.identity_id] for ident in identities]

    def seed_from_manifest(
        self,
        seed_manifest: dict[str, Any],
        env_roles: list[EnvRole],
    ) -> dict[str, Any]:
        """Idempotently provision segments, features, and baseline states on specified demo envs."""
        pid = self.settings.flagsmith_project_id
        mgmt = self.settings.flagsmith_management_api_url
        hdrs = self._mgmt_headers()

        # 1. Ensure all segments exist
        existing_segs = {
            str(s["name"]): int(s["id"])
            for s in self._get_paginated(f"{mgmt}/projects/{pid}/segments/")
        }
        created_segments: list[str] = []
        with httpx.Client(timeout=self.settings.provider_timeout_seconds) as client:
            for seg_spec in seed_manifest["segments"]:
                name = seg_spec["name"]
                if name in existing_segs:
                    continue
                resp = client.post(
                    f"{mgmt}/projects/{pid}/segments/",
                    headers=hdrs,
                    json={
                        "name": name,
                        "description": seg_spec.get("description", ""),
                        "rules": seg_spec["rules"],
                    },
                )
                self.stats.management_writes += 1
                if resp.status_code >= 400:
                    raise ProviderError(
                        f"Failed creating segment '{name}' (HTTP {resp.status_code}): {self.settings.redact(resp.text[:300])}"
                    )
                existing_segs[name] = int(resp.json()["id"])
                created_segments.append(name)

            # 2. Ensure all features exist
            existing_feats = {
                str(f["name"]): int(f["id"])
                for f in self._get_paginated(f"{mgmt}/projects/{pid}/features/")
            }
            created_features: list[str] = []
            for feat_spec in seed_manifest["features"]:
                name = feat_spec["name"]
                if name in existing_feats:
                    continue
                resp = client.post(
                    f"{mgmt}/projects/{pid}/features/",
                    headers=hdrs,
                    json={
                        "name": name,
                        "description": feat_spec.get("description", ""),
                        "type": "STANDARD",
                        "default_enabled": bool(feat_spec.get("default_enabled", False)),
                    },
                )
                self.stats.management_writes += 1
                if resp.status_code >= 400:
                    raise ProviderError(
                        f"Failed creating feature '{name}' (HTTP {resp.status_code}): {self.settings.redact(resp.text[:300])}"
                    )
                existing_feats[name] = int(resp.json()["id"])
                created_features.append(name)

        # 3. Reset baseline states on each requested environment
        env_digests: dict[str, str] = {}
        feature_names = [f["name"] for f in seed_manifest["features"]]
        for role in env_roles:
            env_key = self._env_api_key(role)
            for feat_spec in seed_manifest["features"]:
                feat_id = existing_feats[feat_spec["name"]]
                overrides = [
                    {
                        "segment": {"id": existing_segs[ov["segment_name"]]},
                        "priority": int(ov.get("priority", idx)),
                        "enabled": bool(ov["enabled"]),
                        "value": None,
                    }
                    for idx, ov in enumerate(feat_spec.get("segment_overrides") or [])
                ]
                payload = {
                    "environment_default": {
                        "enabled": bool(feat_spec.get("default_enabled", False)),
                        "value": None,
                    },
                    "segment_overrides": overrides,
                }
                self._put_feature_future_state(env_key, feat_id, payload)
            snap = self.read_snapshot(role, feature_names=feature_names)
            env_digests[role.value] = snap.digest

        return {
            "created_segments": created_segments,
            "created_features": created_features,
            "total_segments": len(existing_segs),
            "total_features": len(existing_feats),
            "env_digests": env_digests,
        }
