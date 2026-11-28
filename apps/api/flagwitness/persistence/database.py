"""SQLite WAL storage with schema migrations, atomic approval consumption, and crash recovery."""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from flagwitness.domain.models import (
    ApprovalRecord,
    CandidateEvaluation,
    CheckResult,
    EnvironmentSnapshot,
    FlagOperation,
    Hypothesis,
    OperationExecutionRecord,
    ParsedIntent,
    PlannerTraceEntry,
    RunDetail,
    RunEvent,
    RunMetrics,
    RunState,
    RunSummary,
    StrategyKind,
    utc_now_iso,
)
from flagwitness.domain.policy import rank_candidates

SCHEMA_VERSION = 1

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    state TEXT NOT NULL,
    scenario_id TEXT NOT NULL,
    scenario_title TEXT NOT NULL,
    held_out INTEGER NOT NULL,
    synthetic INTEGER NOT NULL DEFAULT 1,
    fixture_manifest_hash TEXT NOT NULL,
    strategy TEXT NOT NULL,
    raw_intent TEXT NOT NULL,
    parsed_intent_json TEXT,
    repo_revision TEXT NOT NULL,
    target_env_numeric_id INTEGER NOT NULL,
    target_env_name TEXT NOT NULL,
    sandbox_env_numeric_id INTEGER NOT NULL,
    sandbox_env_name TEXT NOT NULL,
    runtime_model TEXT NOT NULL,
    used_fallback INTEGER NOT NULL DEFAULT 0,
    baseline_digest TEXT,
    post_apply_digest TEXT,
    evidence_digest TEXT,
    recommended_candidate_id TEXT,
    blocking_reason TEXT,
    hypotheses_json TEXT NOT NULL DEFAULT '[]',
    planner_trace_json TEXT NOT NULL DEFAULT '[]',
    post_apply_checks_json TEXT NOT NULL DEFAULT '[]',
    post_rollback_checks_json TEXT NOT NULL DEFAULT '[]',
    metrics_json TEXT NOT NULL DEFAULT '{}',
    limitations_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS snapshots (
    snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    env_role TEXT NOT NULL,
    stage TEXT NOT NULL,
    digest TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    captured_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS candidates (
    run_id TEXT NOT NULL,
    candidate_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    PRIMARY KEY (run_id, candidate_id)
);

CREATE TABLE IF NOT EXISTS checks (
    run_id TEXT NOT NULL,
    candidate_id TEXT NOT NULL,
    witness_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    PRIMARY KEY (run_id, candidate_id, witness_id)
);

CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    stage TEXT NOT NULL,
    message TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    timestamp TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_run_seq ON events(run_id, seq);

CREATE TABLE IF NOT EXISTS approvals (
    approval_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    candidate_id TEXT NOT NULL,
    target_env_numeric_id INTEGER NOT NULL,
    target_env_name TEXT NOT NULL,
    evidence_digest TEXT NOT NULL,
    expected_target_digest TEXT NOT NULL,
    operations_digest TEXT NOT NULL,
    operations_json TEXT NOT NULL,
    inverse_operations_json TEXT NOT NULL,
    approved_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT
);

CREATE TABLE IF NOT EXISTS operations (
    idempotency_key TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    approval_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    state TEXT NOT NULL,
    before_digest TEXT NOT NULL,
    after_digest TEXT,
    verification_passed INTEGER,
    error_message TEXT,
    started_at TEXT NOT NULL,
    completed_at TEXT
);
"""


class RunRepository:
    """Thread-safe SQLite repository using WAL mode and explicit transactions."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._write_lock = threading.RLock()
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._write_lock, self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            row = conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()
            if not row or row["v"] is None:
                conn.execute(
                    "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                    (SCHEMA_VERSION, utc_now_iso()),
                )

    def reconcile_interrupted_on_startup(self) -> int:
        """Mark interrupted mutations WRITE_UNKNOWN and interrupted analyses FAILED on startup."""
        now = utc_now_iso()
        updated = 0
        with self._write_lock, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                cur = conn.execute(
                    """
                    UPDATE runs
                    SET state = ?, blocking_reason = ?, updated_at = ?
                    WHERE state IN (?, ?)
                    """,
                    (
                        RunState.WRITE_UNKNOWN.value,
                        "Process restarted during external Flagsmith mutation; readback reconciliation required before any further writes.",
                        now,
                        RunState.APPLYING.value,
                        RunState.ROLLING_BACK.value,
                    ),
                )
                updated += cur.rowcount

                cur2 = conn.execute(
                    """
                    UPDATE runs
                    SET state = ?, blocking_reason = ?, updated_at = ?
                    WHERE state IN (?, ?, ?)
                    """,
                    (
                        RunState.FAILED.value,
                        "Analysis interrupted by backend restart.",
                        now,
                        RunState.BASELINING.value,
                        RunState.PROBING.value,
                        RunState.COMPARING.value,
                    ),
                )
                updated += cur2.rowcount

                conn.execute(
                    """
                    UPDATE operations
                    SET state = 'WRITE_UNKNOWN', error_message = 'Interrupted during execution', completed_at = ?
                    WHERE state = 'STARTED'
                    """,
                    (now,),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        return updated

    def create_run(self, run: RunDetail) -> None:
        with self._write_lock, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    INSERT INTO runs (
                        run_id, state, scenario_id, scenario_title, held_out, synthetic,
                        fixture_manifest_hash, strategy, raw_intent, parsed_intent_json,
                        repo_revision, target_env_numeric_id, target_env_name,
                        sandbox_env_numeric_id, sandbox_env_name, runtime_model,
                        used_fallback, baseline_digest, post_apply_digest, evidence_digest,
                        recommended_candidate_id, blocking_reason, hypotheses_json,
                        planner_trace_json, post_apply_checks_json, post_rollback_checks_json,
                        metrics_json, limitations_json, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run.run_id,
                        run.state.value,
                        run.scenario_id,
                        run.scenario_title,
                        int(run.held_out),
                        int(run.synthetic),
                        run.fixture_manifest_hash,
                        run.strategy.value,
                        run.raw_intent,
                        run.parsed_intent.model_dump_json() if run.parsed_intent else None,
                        run.repo_revision,
                        run.target_env_numeric_id,
                        run.target_env_name,
                        run.sandbox_env_numeric_id,
                        run.sandbox_env_name,
                        run.runtime_model,
                        int(run.used_fallback),
                        run.baseline_digest,
                        run.post_apply_digest,
                        run.evidence_digest,
                        run.recommended_candidate_id,
                        run.blocking_reason,
                        json.dumps([h.model_dump() for h in run.hypotheses]),
                        json.dumps([t.model_dump() for t in run.planner_trace]),
                        json.dumps([c.model_dump() for c in run.post_apply_checks]),
                        json.dumps([c.model_dump() for c in run.post_rollback_checks]),
                        run.metrics.model_dump_json(),
                        json.dumps(run.limitations),
                        run.created_at,
                        run.updated_at,
                    ),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def update_run_fields(self, run_id: str, **fields: Any) -> None:
        if not fields:
            return
        fields["updated_at"] = utc_now_iso()
        serialized: dict[str, Any] = {}
        for k, v in fields.items():
            if k == "state" and isinstance(v, RunState):
                serialized[k] = v.value
            elif k == "parsed_intent":
                serialized["parsed_intent_json"] = v.model_dump_json() if v else None
            elif k == "hypotheses":
                serialized["hypotheses_json"] = json.dumps([h.model_dump() for h in v])
            elif k == "planner_trace":
                serialized["planner_trace_json"] = json.dumps([t.model_dump() for t in v])
            elif k == "post_apply_checks":
                serialized["post_apply_checks_json"] = json.dumps([c.model_dump() for c in v])
            elif k == "post_rollback_checks":
                serialized["post_rollback_checks_json"] = json.dumps([c.model_dump() for c in v])
            elif k == "metrics":
                serialized["metrics_json"] = v.model_dump_json()
            elif k == "limitations":
                serialized["limitations_json"] = json.dumps(v)
            elif isinstance(v, bool):
                serialized[k] = int(v)
            else:
                serialized[k] = v

        allowed_cols = {
            "state",
            "parsed_intent_json",
            "used_fallback",
            "baseline_digest",
            "post_apply_digest",
            "evidence_digest",
            "recommended_candidate_id",
            "blocking_reason",
            "hypotheses_json",
            "planner_trace_json",
            "post_apply_checks_json",
            "post_rollback_checks_json",
            "metrics_json",
            "limitations_json",
            "updated_at",
        }
        invalid_cols = set(serialized.keys()) - allowed_cols
        if invalid_cols:
            raise ValueError(f"Disallowed update column(s): {sorted(invalid_cols)}")

        cols = ", ".join(f"{col} = ?" for col in serialized)
        vals = list(serialized.values()) + [run_id]
        with self._write_lock, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(f"UPDATE runs SET {cols} WHERE run_id = ?", vals)  # noqa: S608
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def save_snapshot(self, run_id: str, stage: str, snapshot: EnvironmentSnapshot) -> None:
        with self._write_lock, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    INSERT INTO snapshots(run_id, env_role, stage, digest, payload_json, captured_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        snapshot.env_role.value,
                        stage,
                        snapshot.digest,
                        snapshot.model_dump_json(),
                        snapshot.captured_at,
                    ),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def upsert_candidate(self, run_id: str, candidate: CandidateEvaluation) -> None:
        with self._write_lock, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO candidates(run_id, candidate_id, payload_json)
                    VALUES (?, ?, ?)
                    """,
                    (run_id, candidate.candidate_id, candidate.model_dump_json()),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def replace_candidates(self, run_id: str, candidates: list[CandidateEvaluation]) -> None:
        with self._write_lock, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute("DELETE FROM candidates WHERE run_id = ?", (run_id,))
                conn.executemany(
                    "INSERT INTO candidates(run_id, candidate_id, payload_json) VALUES (?, ?, ?)",
                    [(run_id, c.candidate_id, c.model_dump_json()) for c in candidates],
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def save_checks(self, run_id: str, checks: list[CheckResult]) -> None:
        if not checks:
            return
        with self._write_lock, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO checks(run_id, candidate_id, witness_id, payload_json)
                    VALUES (?, ?, ?, ?)
                    """,
                    [(run_id, c.candidate_id, c.witness_id, c.model_dump_json()) for c in checks],
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def append_event(
        self,
        run_id: str,
        event_type: str,
        stage: str,
        message: str,
        payload: dict[str, Any] | None = None,
    ) -> RunEvent:
        now = utc_now_iso()
        data = payload or {}
        with self._write_lock, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                cur = conn.execute(
                    """
                    INSERT INTO events(run_id, event_type, stage, message, payload_json, timestamp)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (run_id, event_type, stage, message, json.dumps(data), now),
                )
                seq = int(cur.lastrowid or 0)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        return RunEvent(
            seq=seq,
            run_id=run_id,
            event_type=event_type,
            stage=stage,
            message=message,
            payload=data,
            timestamp=now,
        )

    def list_events(self, run_id: str, after_seq: int = 0) -> list[RunEvent]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT seq, run_id, event_type, stage, message, payload_json, timestamp
                FROM events
                WHERE run_id = ? AND seq > ?
                ORDER BY seq ASC
                """,
                (run_id, after_seq),
            ).fetchall()
        return [
            RunEvent(
                seq=int(r["seq"]),
                run_id=r["run_id"],
                event_type=r["event_type"],
                stage=r["stage"],
                message=r["message"],
                payload=json.loads(r["payload_json"]),
                timestamp=r["timestamp"],
            )
            for r in rows
        ]

    def save_approval(self, approval: ApprovalRecord) -> None:
        with self._write_lock, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    INSERT INTO approvals(
                        approval_id, run_id, kind, candidate_id, target_env_numeric_id,
                        target_env_name, evidence_digest, expected_target_digest,
                        operations_digest, operations_json, inverse_operations_json,
                        approved_by, created_at, expires_at, used_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        approval.approval_id,
                        approval.run_id,
                        approval.kind,
                        approval.candidate_id,
                        approval.target_env_numeric_id,
                        approval.target_env_name,
                        approval.evidence_digest,
                        approval.expected_target_digest,
                        approval.operations_digest,
                        json.dumps([op.model_dump() for op in approval.operations]),
                        json.dumps([op.model_dump() for op in approval.inverse_operations]),
                        approval.approved_by,
                        approval.created_at,
                        approval.expires_at,
                        approval.used_at,
                    ),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def get_approval(self, approval_id: str) -> ApprovalRecord | None:
        with self._connect() as conn:
            r = conn.execute(
                "SELECT * FROM approvals WHERE approval_id = ?", (approval_id,)
            ).fetchone()
        return self._row_to_approval(r) if r else None

    def consume_approval_atomically(self, approval_id: str, now_iso: str) -> bool:
        """Atomically mark an unused, non-expired approval as used. Returns True if consumed."""
        with self._write_lock, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                cur = conn.execute(
                    """
                    UPDATE approvals
                    SET used_at = ?
                    WHERE approval_id = ? AND used_at IS NULL AND expires_at > ?
                    """,
                    (now_iso, approval_id, now_iso),
                )
                conn.execute("COMMIT")
                return cur.rowcount == 1
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def get_operation_by_idempotency_key(
        self, idempotency_key: str
    ) -> OperationExecutionRecord | None:
        with self._connect() as conn:
            r = conn.execute(
                "SELECT * FROM operations WHERE idempotency_key = ?", (idempotency_key,)
            ).fetchone()
        return self._row_to_operation(r) if r else None

    def create_operation_record(self, rec: OperationExecutionRecord) -> None:
        with self._write_lock, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    INSERT INTO operations(
                        idempotency_key, run_id, approval_id, kind, state, before_digest,
                        after_digest, verification_passed, error_message, started_at, completed_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        rec.idempotency_key,
                        rec.run_id,
                        rec.approval_id,
                        rec.kind,
                        rec.state,
                        rec.before_digest,
                        rec.after_digest,
                        None if rec.verification_passed is None else int(rec.verification_passed),
                        rec.error_message,
                        rec.started_at,
                        rec.completed_at,
                    ),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def update_operation_record(
        self,
        idempotency_key: str,
        state: str,
        after_digest: str | None = None,
        verification_passed: bool | None = None,
        error_message: str | None = None,
    ) -> None:
        with self._write_lock, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    UPDATE operations
                    SET state = ?, after_digest = ?, verification_passed = ?,
                        error_message = ?, completed_at = ?
                    WHERE idempotency_key = ?
                    """,
                    (
                        state,
                        after_digest,
                        None if verification_passed is None else int(verification_passed),
                        error_message,
                        utc_now_iso(),
                        idempotency_key,
                    ),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def list_runs(self, limit: int = 30) -> list[RunSummary]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT run_id, state, scenario_id, scenario_title, held_out, strategy,
                       raw_intent, target_env_name, sandbox_env_name, runtime_model,
                       recommended_candidate_id, created_at, updated_at
                FROM runs
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            RunSummary(
                run_id=r["run_id"],
                state=RunState(r["state"]),
                scenario_id=r["scenario_id"],
                scenario_title=r["scenario_title"],
                held_out=bool(r["held_out"]),
                strategy=StrategyKind(r["strategy"]),
                raw_intent=r["raw_intent"],
                target_env_name=r["target_env_name"],
                sandbox_env_name=r["sandbox_env_name"],
                runtime_model=r["runtime_model"],
                recommended_candidate_id=r["recommended_candidate_id"],
                created_at=r["created_at"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]

    def get_run(self, run_id: str) -> RunDetail | None:
        with self._connect() as conn:
            r = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
            if not r:
                return None
            cand_rows = conn.execute(
                "SELECT payload_json FROM candidates WHERE run_id = ?", (run_id,)
            ).fetchall()
            check_rows = conn.execute(
                "SELECT payload_json FROM checks WHERE run_id = ?", (run_id,)
            ).fetchall()
            approval_rows = conn.execute(
                "SELECT * FROM approvals WHERE run_id = ? ORDER BY created_at ASC", (run_id,)
            ).fetchall()
            op_rows = conn.execute(
                "SELECT * FROM operations WHERE run_id = ? ORDER BY started_at ASC", (run_id,)
            ).fetchall()

        candidates = rank_candidates(
            [CandidateEvaluation.model_validate_json(cr["payload_json"]) for cr in cand_rows]
        )
        checks = [CheckResult.model_validate_json(chr_["payload_json"]) for chr_ in check_rows]
        approvals = [self._row_to_approval(ar) for ar in approval_rows]
        operations = [self._row_to_operation(opr) for opr in op_rows]

        return RunDetail(
            run_id=r["run_id"],
            state=RunState(r["state"]),
            scenario_id=r["scenario_id"],
            scenario_title=r["scenario_title"],
            held_out=bool(r["held_out"]),
            synthetic=bool(r["synthetic"]),
            fixture_manifest_hash=r["fixture_manifest_hash"],
            strategy=StrategyKind(r["strategy"]),
            raw_intent=r["raw_intent"],
            parsed_intent=(
                ParsedIntent.model_validate_json(r["parsed_intent_json"])
                if r["parsed_intent_json"]
                else None
            ),
            repo_revision=r["repo_revision"],
            target_env_numeric_id=int(r["target_env_numeric_id"]),
            target_env_name=r["target_env_name"],
            sandbox_env_numeric_id=int(r["sandbox_env_numeric_id"]),
            sandbox_env_name=r["sandbox_env_name"],
            runtime_model=r["runtime_model"],
            used_fallback=bool(r["used_fallback"]),
            baseline_digest=r["baseline_digest"],
            post_apply_digest=r["post_apply_digest"],
            evidence_digest=r["evidence_digest"],
            recommended_candidate_id=r["recommended_candidate_id"],
            blocking_reason=r["blocking_reason"],
            hypotheses=[Hypothesis.model_validate(h) for h in json.loads(r["hypotheses_json"])],
            candidates=candidates,
            checks=checks,
            planner_trace=[
                PlannerTraceEntry.model_validate(t) for t in json.loads(r["planner_trace_json"])
            ],
            approvals=approvals,
            operation_executions=operations,
            post_apply_checks=[
                CheckResult.model_validate(c) for c in json.loads(r["post_apply_checks_json"])
            ],
            post_rollback_checks=[
                CheckResult.model_validate(c) for c in json.loads(r["post_rollback_checks_json"])
            ],
            metrics=RunMetrics.model_validate_json(r["metrics_json"])
            if r["metrics_json"] and r["metrics_json"] != "{}"
            else RunMetrics(),
            limitations=json.loads(r["limitations_json"]),
            created_at=r["created_at"],
            updated_at=r["updated_at"],
        )

    def _row_to_approval(self, r: sqlite3.Row) -> ApprovalRecord:
        return ApprovalRecord(
            approval_id=r["approval_id"],
            run_id=r["run_id"],
            kind=r["kind"],
            candidate_id=r["candidate_id"],
            target_env_numeric_id=int(r["target_env_numeric_id"]),
            target_env_name=r["target_env_name"],
            evidence_digest=r["evidence_digest"],
            expected_target_digest=r["expected_target_digest"],
            operations_digest=r["operations_digest"],
            operations=[FlagOperation.model_validate(o) for o in json.loads(r["operations_json"])],
            inverse_operations=[
                FlagOperation.model_validate(o) for o in json.loads(r["inverse_operations_json"])
            ],
            approved_by=r["approved_by"],
            created_at=r["created_at"],
            expires_at=r["expires_at"],
            used_at=r["used_at"],
        )

    def _row_to_operation(self, r: sqlite3.Row) -> OperationExecutionRecord:
        return OperationExecutionRecord(
            idempotency_key=r["idempotency_key"],
            run_id=r["run_id"],
            approval_id=r["approval_id"],
            kind=r["kind"],
            state=r["state"],
            before_digest=r["before_digest"],
            after_digest=r["after_digest"],
            verification_passed=(
                None if r["verification_passed"] is None else bool(r["verification_passed"])
            ),
            error_message=r["error_message"],
            started_at=r["started_at"],
            completed_at=r["completed_at"],
        )
