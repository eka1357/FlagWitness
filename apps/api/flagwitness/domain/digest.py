"""Canonical sorted JSON serialization and SHA-256 digests."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from flagwitness.domain.models import (
    CandidateEvaluation,
    FeatureConfig,
    FlagOperation,
    SegmentDefinition,
)


def canonical_json(obj: Any) -> str:
    """Serialize any JSON-compatible structure deterministically."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256_canonical(obj: Any) -> str:
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def compute_snapshot_digest(
    features: list[FeatureConfig],
    segments: list[SegmentDefinition],
) -> str:
    """Compute semantic environment config digest.

    Excludes volatile timestamps and provider-internal IDs that differ across
    environments, while preserving meaningful segment override priority order.
    """
    normalized_features = [
        {
            "name": feat.name,
            "enabled": feat.enabled,
            "value": feat.value,
            # Preserve exact evaluation priority order!
            "segment_overrides": [
                {
                    "segment_name": ov.segment_name,
                    "priority": ov.priority,
                    "enabled": ov.enabled,
                    "value": ov.value,
                }
                for ov in sorted(
                    feat.segment_overrides, key=lambda o: (o.priority, o.segment_name)
                )
            ],
        }
        for feat in sorted(features, key=lambda f: f.name)
    ]

    normalized_segments = [
        {
            "name": seg.name,
            "rules": [r.model_dump() for r in seg.rules],
        }
        for seg in sorted(segments, key=lambda s: s.name)
    ]

    return sha256_canonical(
        {
            "schema": "flagwitness.snapshot.v1",
            "features": normalized_features,
            "segments": normalized_segments,
        }
    )


def compute_operations_digest(operations: list[FlagOperation]) -> str:
    return sha256_canonical(
        {
            "schema": "flagwitness.ops.v1",
            "operations": [op.model_dump() for op in operations],
        }
    )


def compute_evidence_digest(
    scenario_id: str,
    fixture_manifest_hash: str,
    baseline_digest: str,
    candidates: list[CandidateEvaluation],
) -> str:
    return sha256_canonical(
        {
            "schema": "flagwitness.evidence.v1",
            "scenario_id": scenario_id,
            "fixture_manifest_hash": fixture_manifest_hash,
            "baseline_digest": baseline_digest,
            "candidates": [
                {
                    "candidate_id": c.candidate_id,
                    "operations_digest": c.operations_digest,
                    "declared_checks": c.declared_checks,
                    "completed_checks": c.completed_checks,
                    "passed_checks": c.passed_checks,
                    "failed_checks": c.failed_checks,
                    "unknown_checks": c.unknown_checks,
                    "intended_exposed_count": c.intended_exposed_count,
                    "eligible_identities_count": c.eligible_identities_count,
                    "eligible": c.eligible,
                    "witness_ids": sorted(c.witness_ids),
                }
                for c in sorted(candidates, key=lambda item: item.candidate_id)
            ],
        }
    )
