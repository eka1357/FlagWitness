# Architecture decision log

| ID | Decision | Rationale / trade-off |
|---|---|---|
| ADR-01 | FlagWitness; Track 02 only | Evidence-centric name; no guaranteed safety implication; name availability not checked. |
| ADR-02 | Flagsmith Cloud first, two disposable environments | Fastest setup; real integration; plan availability unverified; self-host fallback. |
| ADR-03 | Remote SDK evaluation, no percentage rollout in MVP | Comparable fixture cohorts and manageable readback; quota/latency trade-off. |
| ADR-04 | Typed model proposals, deterministic runner/policy | LLM useful but cannot authorize writes or fake test proof. |
| ADR-05 | Next.js + FastAPI + SQLite | Familiar solo stack, straightforward UI and Python tests; two local processes, no queue infrastructure. |
| ADR-06 | Fixed reviewed fixtures, no arbitrary repo execution | Security and deadline; narrower generalization claims. |
| ADR-07 | Explicit approve and rollback on exact digests | Safer demo; no claim atomic provider writes. |
| ADR-08 | Local write-enabled demo, optional static public viewer | No exposed tokens/unauthenticated mutations; hosted app not required by rules checked. |
| ADR-09 | Light mode, shadcn + CSS + small Motion | Readability and speed; no excessive animations or template clutter. |
| ADR-10 | One root AGENTS.md, separate start prompt | Antigravity auto-discovers root instructions; avoids duplicated GEMINI.md and inconsistent rules. |
| ADR-11 | Runtime Google Gemini if available | IDE model is not API entitlement; exact model verified M0, alternative documented if needed. |
| ADR-12 | Flagsmith v2 unified `/api/__future__/environments/{key}/features/{id}/` for reads/writes (2026-11-28, ACCEPTED) | Both disposable environments (`121876`, `121877`) have `use_v2_feature_versioning: True`; legacy `/features/feature-segments/` returns 403 and v1 writes fail on v2 environments. Verified live `GET` and `PUT` toggle+restore with `~2.1s` Edge SDK propagation. |
| ADR-13 | Redact env API keys & use `transient=True` SDK evals (2026-11-28, ACCEPTED) | Configured `FLAGSMITH_*_ENV_ID` values are client-side environment keys; redacted everywhere while exposing only numeric env IDs and names (`fw-sandbox`, `fw-target`). `Flagsmith.get_identity_flags(..., transient=True)` prevents 24+ synthetic identities from polluting project state or leaking traits across runs. |
| ADR-14 | Default runtime LLM `gemini-3.8-flash` via `google-genai` (2026-11-28, ACCEPTED) | `gemini-2.5-flash`/`pro` return 404 for new users; `gemini-3.8-flash` verified live with Pydantic `response_schema` structured JSON and `max_output_tokens=4096` to accommodate internal reasoning tokens without truncation. |

Append dated decisions with status, alternatives, evidence, trade-offs and affected docs. Entries ADR-01 through ADR-14 verified in M0.
