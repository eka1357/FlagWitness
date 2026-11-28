# Implementation plan | timeboxed and evidence-gated

Deadline Sunday 29 Nov 20:00 IST; internal submit by 18:00. Start date Nov 26. Work in vertical slices; do not begin application coding until builder instructs Antigravity to start M0. Time boxes are estimates for planning, not promises. If blocked, record evidence and choose fallback or narrow scope.

| Milestone | Target | Deliverable / exit gate |
|---|---|---|
| M0 | Thu first 1–2h | Verify tools, official docs, disposable Flagsmith project, SDK/CLI/API credentials and two envs; actual read/resolve/write+restore smoke in sandbox with builder permission; runtime LLM test. Confirm quota, cost and model ID. |
| M1 | Thu evening | Initialize repo and lockfiles; reference checkout fixture + test runner; actual baseline and proposed flag eval; reproducible failing witness; restore sandbox. No dashboard yet. |
| M2 | Fri morning | Typed planner, bounded candidate generator, compare baseline/alternatives, evidence storage, drift detection, live logs. One successful scenario via CLI/API. |
| M3 | Fri afternoon/evening | Human approval, allowlist, one-use digest, idempotency, verified apply and rollback in demo target; negative tests (stale/replay/timeout). Add second scenario. |
| M4 | Sat morning | Build light-mode workspace from design spec; end-to-end first review, evidence inspector and approval/rollback; connect actual backend (no static metrics). |
| M5 | Sat afternoon | Freeze held-out fixture, run benchmark and baseline comparison; fix critical bugs; responsive/keyboard checks, clean install, README and screenshots. |
| M6 | Sat evening/Sun morning | Record demo using working system, audit secrets and rules, verify public repo and links, optional read-only hosted artifact, submit early. |

## Order of implementation
1. Check `git`, Node LTS, Python 3.12, uv/pip, Docker availability, Flagsmith CLI and official docs. Record versions. Create source only after successful M0 plan. Do not log tokens.
2. Initialize FastAPI and one executable checkout fixture. Create deterministic tests before LLM. Seed real Flagsmith flag configs via reviewed admin actions or CLI; baseline parity across envs. Run SDK integration.
3. Build provider adapter, state normalization and isolation. Test expected read/write behavior and sandbox reset. Build fixture runner and evidence model. Then implement candidate evaluation loop with safe bounds.
4. Connect separately configured runtime Gemini API. Schema-valid proposals, prompt injection guards, limited retries, tool/evidence trail and deterministic baseline. Verify behavior on a changed fixture.
5. Add SQLite run/approval state, API, locks, stale snapshot checks, explicit human approve, apply/verify/rollback. Tests first for dangerous paths. Then build frontend with actual API.
6. Add second and held-out scenario; run predeclared test manifest; record real metrics and limitations. Finish UI only after core end-to-end reliability. Record video Saturday if possible.

## Cut line
P0 real integration, witness, verified alternative, safe approve/apply/rollback, generalization and reproducibility are the win story. Cut animated flourishes, command palette, auth, public hosting, A/B experimentation, arbitrary repo import, advanced visualizations, history filters first. If clone not supported, manually provision separate disposable sandbox with same manifest; if override operation unavailable, use allowlisted simpler toggles and state limitation. If LLM unavailable, deterministic fallback helps testing but does not satisfy Track 02 AI proof; obtain valid runtime credentials or reconsider entry. If held-out fails, report it and narrow claim rather than fake success. If target mutation cannot be made safe, block it and show verified plan/sandbox evidence, disclose missing feature.

## Suggested commands to implement and verify (not available yet)
`uv sync --locked`; `uv run pytest`; `uv run ruff check .`; `npm ci`; `npm run lint`; `npm run typecheck`; `npm run build`; `npm run test:e2e`; `python scripts/verify_env.py`; `python scripts/seed_demo.py`; `python scripts/smoke.py`; `python scripts/benchmark.py`; `python scripts/reset_demo.py`. Agent must create scripts/manifests and replace these suggestions with actual tested commands in README. Windows PowerShell supported; use documented commands without bash-only assumptions, or use WSL if necessary. Never auto-seed/reset on startup.

Every milestone updates STATUS with commit, command, exit result, evidence path, limitations and next action. Do not use subjective score inflation as a gate.
