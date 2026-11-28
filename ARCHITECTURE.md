# Architecture | v0.1 proposed

## Stack
Next.js App Router / React / TypeScript / Tailwind / shadcn (one primitive family) / Lucide; Motion only for limited transitions. Python 3.12 / FastAPI / Pydantic / official Flagsmith Python SDK / HTTP client for documented management API (or constrained CLI adapter) / google-genai for runtime model / SQLite via stdlib with migrations / pytest / Ruff. Node 22 or 24 LTS, use supported installed version; npm lockfile and uv or pip reproducible lock. Docker restricted runner when available, otherwise a reviewed fixed local fixture runner with documented weaker isolation. No Celery, Redis, vector DB, multi-agent frameworks, heavy charting library. Native CSS bars/table suffice.

## Proposed layout (not created yet)
```
apps/web/          # App Router, components, domain API client, e2e
apps/api/          # FastAPI, schemas, services, adapters, persistence, tests
  flagwitness/
    domain/       # typed immutable config/intent/evidence, policy
    integrations/ # flagsmith, llm
    runner/       # bounded test executor; no arbitrary commands
    services/     # run orchestrator, candidate search, approvals
    routes/       # request validation and HTTP surface
fixtures/         # owned synthetic application paths + case manifests
scripts/          # verify-env, seed-demo, reset-demo, smoke, benchmark
artifacts/        # generated evidence; gitignored by default
```

Browser → same-origin Next server proxy → FastAPI (loopback) → Flagsmith management API/CLI + SDK, model provider, reviewed runner, SQLite. Browser never holds write tokens. Public demo, if any, serves only sanitized immutable recorded evidence, clearly labeled; no exposed mutation routes. Local working demo remains the primary submission.

## Adapter contracts
`FlagProvider` exposes read_snapshot(env), resolve_identity(env, id, traits), apply_operations(env, operations, expected_digest), readback(env). Actual management and SDK methods verified in M0. Management reads normalize relevant enabled state, values, targeting rules/order, overrides, rollout percentages, project-level segment definitions, mapping and identity overrides. Use canonical sorted JSON for state digest; exclude volatile timestamps, retain meaningful order. Persist snapshot and inverse operations before writes. Prefer one operation per MVP change or strictly serial bounded operations with per-step verification; no claim of atomicity. No environment-wide destructive replace or segment definition mutation in MVP. Pre-create exclusion segments if needed. Avoid real production and arbitrary project-wide changes.

`Planner` receives bounded sanitized inventory, intent, baseline and previous evidence; outputs typed `Hypothesis{flag_names, cohort_predicate, invariant_ids, reason}` and `Candidate{operations, reason}`. Validate schema, flag names, segment IDs, action enums, range, max candidates; allow operations only enable/disable/update an existing segment override on allowlisted feature. No generated shell, code or free-form API requests. Invalid suggestions rejected and logged, limited retry. A deterministic enumerator supplies comparison/fallback candidates; label fallback explicitly, never claim AI use for a fallback-only run.

`Runner` receives only resolved flags + fixture IDs, no credentials. Executes checked-in code and invariant assertions against resolved values. Returns typed per-check result PASS/FAIL/UNKNOWN, expected, actual, source reference, runtime and reproducible test ID. No access to network, host secrets or mutable repo; use subprocess timeout and bounded output, preferably Docker read-only filesystem, no mounts except reviewed fixtures/output, non-root, no network, CPU/memory limits. Tests do not contain fixed verdicts keyed to flag names; actual application behavior produces the result.

## Workflow/state machine
DRAFT → BASELINING → PROBING → COMPARING → REVIEW_READY or BLOCKED/FAILED. `REVIEW_READY` requires complete evidence, eligible candidate, rollback ops and unchanged baseline target. → APPROVED → APPLYING → VERIFYING → APPLIED or WRITE_UNKNOWN/FAILED. → ROLLBACK_REVIEW → ROLLING_BACK → ROLLED_BACK or ROLLBACK_FAILED. No automatic retry of ambiguous mutation. Reconciliation requires fresh read, explicit approval. Single writer per target, server-side lock and one-use expiring approval; check digest at apply. External writers can race between read and write if provider lacks CAS: document limitation, use dedicated exclusive demo project, verify after each write. Never call this atomic.

## Testing comparability
Seed target and sandbox from same manifest (or clone if supported); compare semantic config and resolved baseline per identity before tests. Project-level segment definitions shared: never edit them during candidate runs. Use stable synthetic IDs and traits; disable percentage rollout in MVP to avoid clone allocation differences. For each candidate restore sandbox baseline, apply diff, wait bounded polling for SDK/readback consistency, evaluate identity and invoke fixture code. Reject stale cache, absent flag, failed restoration or drift. Candidate exposure = count of eligible test identities with intended flag state / eligible tested identities, not estimated population reach. Fail closed on missing or partial results. After apply compare target results to candidate evidence; if diverged, block, show rollback path.

## API contract (planned)
| Method/path | Semantics |
|---|---|
| GET /health | process + dependency states, no secrets |
| GET /v1/demo | allowlisted environments and fixture catalog |
| POST /v1/runs | validate scenario and intent; return run_id, 202 |
| GET /v1/runs/{id} | status, evidence, candidates, coverage |
| GET /v1/runs/{id}/events?after=seq | ordered redacted events; polling 1s while active (SSE optional) |
| POST /v1/runs/{id}/approve | exact candidate_id, evidence_digest, expected_target_digest; creates one-use approval |
| POST /v1/runs/{id}/apply | approval_id, idempotency_key; no new diff |
| POST /v1/runs/{id}/rollback/approve | expected current digest + inverse diff preview |
| POST /v1/runs/{id}/rollback | rollback approval_id + idempotency_key |
| GET /v1/runs/{id}/report | sanitized JSON/Markdown |

Errors: 400 validation; 409 stale or conflicting state; 403 policy violation; 503 dependency unavailable; typed code, request ID and safe message. Persist run transitions before and after external effects; startup marks interrupted writes UNKNOWN until reconciled. Polling is enough; use thread/background task with bounded queue for local run; SQLite WAL, single worker, explicit transactions, recover interrupted jobs. Bind localhost; same-origin request checks, no wildcard CORS; local write guard. Never claim multi-user durability.

## Data model
`runs` (id, state, scenario, intent, repo_revision, target_id, sandbox_id, baseline_digest, created_at); `snapshots` (id, run_id, env_role, digest, sanitized config); `candidates` (id, run_id, operations, inverse, coverage, status, exposure); `checks` (run, candidate, identity, invariant, result, expected, actual, evidence_ref); `events` (run, seq, type, timestamp, redacted_payload); `approvals` (id, run, candidate/diff digest, expected digest, evidence digest, expiry, used_at); `operations` (idempotency key, state, before/after digest, outcome); schema version. No credentials, raw provider headers or PII. Retain generated evidence locally; export with schema version.

## Limits (initial defaults)
24–48 fixture identities per scenario; max 4 candidate configs + baseline/proposed; max 4 LLM calls/run; 180s run target (configurable), 10s provider request timeout, 2 retries for safe reads only; 5s per fixture execution batch or measured adjusted limit. Respect provider quota; rate limit and stop on 429 budget exhaustion. Use bounded parallelism only for read-only evaluation when safe. Actual timings measured, not promised.
