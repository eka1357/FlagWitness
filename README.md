# FlagWitness

**Prove it before you flip it.**

An AI-assisted, evidence-driven feature flag change reviewer for **Flagsmith**, built for **Toggle Wars (WeMakeDevs × Flagsmith) — Track 02: AI Agents and Feature Flags**.

[![Flagsmith API v2 & Python SDK](https://img.shields.io/badge/Flagsmith-Management%20API%20v2%20%2B%20SDK%205.5-5C4EE5)](#how-flagsmith-powers-flagwitness)
[![Runtime AI: Gemini 3.8 Flash](https://img.shields.io/badge/Runtime%20AI-Gemini%203.8%20Flash-2454C5)](#live-benchmark-results)
[![Tests: 26 Backend + 3 Live E2E](https://img.shields.io/badge/Verified-26%20Backend%20%2B%20Live%20E2E%20%2B%20Axe%20AA-17653D)](#verified-test-suite)
[![License: MIT](https://img.shields.io/badge/License-MIT-142033)](LICENSE)

---

## Why FlagWitness Exists (In Plain English)

Turning on a feature flag is like flipping a light switch without rewiring the house: **no code is deployed, so your CI pipeline never runs**—yet two switches that were never tested together can quietly trip the breaker for a specific group of customers.

For example, enabling `new_checkout` works cleanly for standard shoppers—until a customer in a legacy tax region (`legacy_tax` already active) checks out and gets overcharged by an unitemized rounding surcharge.

**FlagWitness stops those silent rollouts before they hit users:**
1. **Mirrors & Probes Safely:** Copies the proposed change into a dedicated **Flagsmith sandbox (`fw-sandbox`)**—never touching the target environment—and evaluates synthetic test customers through the real Flagsmith Edge SDK.
2. **Proves What Breaks:** Executes real application logic in an isolated subprocess and captures concrete failing receipts (*"witnesses"*) showing exact expected vs. actual numbers, resolved flags, offending source code lines, and a one-line local replay command.
3. **Proposes & Verifies Safer Alternatives:** Asks a bounded runtime AI (`gemini-3.8-flash`) to diagnose the interaction and propose targeted Flagsmith alternatives (e.g., enabling the feature globally while excluding the conflicting segment), then **independently tests every alternative live in Flagsmith**—the AI never decides what is safe.
4. **Enforces Human Approval & Rollback:** Presents the exact diff, prevented failures, retained exposure, and precomputed inverse rollback plan to a human reviewer. Only after explicit single-use approval does FlagWitness update the demo target (`fw-target`), verify live evaluation, and keep one-click verified rollback ready.

![FlagWitness Executive Verdict, Requested vs Verified Alternative Comparison, and Human Approval Gate](docs/screenshots/04-review-ready-1440.png)

---

## How Flagsmith Powers FlagWitness

> **The Toggle Wars Core Test:** *"If you delete Flagsmith from this project, does it still work?"* **No.** Flagsmith is the system of record, targeting engine, and execution surface at every stage:

| Stage | Flagsmith Interface Used | Exact Behavior |
|---|---|---|
| **Environment Provisioning & Parity** | Management API `POST /api/v1/projects/{id}/segments/`, `POST /api/v1/projects/{id}/features/` | Programmatically seeds 12 shared trait segments and 9 feature flags across `fw-sandbox` and `fw-target`; verifies identical canonical SHA-256 baseline digests before every run. |
| **Feature Versioning v2 Reads & Writes** | Unified v2 API `GET` / `PUT /api/__future__/environments/{env_key}/features/{feature_id}/` | Atomically updates `environment_default` and priority-ordered `segment_overrides` per feature without mutating project-wide segment definitions. |
| **Live Synthetic Identity Resolution** | Official Python SDK (`flagsmith==5.5.0`) `get_identity_flags(..., transient=True)` via `edge.api.flagsmith.com` | Resolves 24 synthetic identities with inline traits per configuration without polluting persisted identities or leaking traits across runs; polls Edge convergence (`~2.1s` measured) before executing checks. |
| **Approval-Gated Target Apply & Rollback** | Management API v2 + Edge SDK live verification on `fw-target` | Re-reads live `fw-target` digest to block drift (`409`), applies approved diff, runs 72 live verification checks directly against `fw-target`, and supports explicit inverse rollback restoring the exact baseline digest. |

---

## Architecture & Workflow

```mermaid
flowchart LR
    UI["Next.js 15 Workspace<br/>(127.0.0.1:3000)"] -->|"Same-origin proxy<br/>(/api/fw/*, zero tokens)"| API["FastAPI Loopback<br/>(127.0.0.1:8000)"]
    API -->|"Management v2 API<br/>& SDK transient eval"| SB["Flagsmith fw-sandbox<br/>(Isolated Probing)"]
    API -->|"Pydantic schema-only<br/>(zero write tools)"| LLM["Gemini 3.8 Flash<br/>(google-genai)"]
    API -->|"python -I subprocess<br/>(zero secrets/network)"| RUN["Restricted Fixture Runner<br/>(Deterministic Invariants)"]
    API -->|"SQLite WAL<br/>(digests, approvals, events)"| DB[("Local Evidence Store")]
    API -->|"Human-approved diff<br/>+ inverse rollback"| TGT["Flagsmith fw-target<br/>(Disposable Demo Target)"]
```

### Approval & Rollback Custody State Machine

```mermaid
flowchart LR
    D["DRAFT"] --> B["BASELINING<br/>(Parity Check)"]
    B --> P["PROBING<br/>(Requested Diff)"]
    P --> C["COMPARING<br/>(AI Alternatives)"]
    C --> R["REVIEW_READY<br/>(Eligible Ranked)"]
    C --> BLK["BLOCKED / FAILED"]
    R -->|"Single-use 300s Approval<br/>(Exact Digests)"| A["APPROVED"]
    A --> AP["APPLYING → VERIFYING<br/>(Live fw-target)"]
    AP -->|"72/72 Pass"| LIVE["APPLIED"]
    AP -->|"Timeout / Ambiguous"| UNK["WRITE_UNKNOWN<br/>(Reconcile Required)"]
    LIVE -->|"Explicit Rollback Approval"| RB["ROLLING_BACK → ROLLED_BACK<br/>(Exact Baseline Restored)"]
```

---

## Product Walkthrough (Actual Live Screenshots)

### 1. Start Screen & Live Flagsmith Baseline
Choose from three synthetic scenarios—including a **held-out** evaluation scenario—or enter custom natural-language release intents while inspecting live `fw-target` defaults and segment overrides.

![FlagWitness Start Screen and Scenario Composer](docs/screenshots/01-start-1440.png)

### 2. Executable Witness Inspector
Clicking any failure opens the Witness Inspector with exact `expected` vs `actual` integer-cent output, resolved Flagsmith flag chips, synthetic traits, exact source file lines, and a copyable zero-credential CLI replay command (`scripts/replay_witness.py`).

![FlagWitness Witness Inspector Drawer](docs/screenshots/05-witness-inspector-1440.png)

### 3. Explicit Human Approval, Live Verification, & Verified Rollback
Every target mutation requires explicit confirmation of the exact Flagsmith operations, target environment (`fw-target #121877`), expected target digest, and evidence digest. After live `72/72` verification on `fw-target`, rollback restores the exact baseline digest and `Parity OK`.

| Explicit Approval Dialog | Applied & Verified (`72/72`) | Verified Rollback Restored |
|---|---|---|
| ![Approval Dialog](docs/screenshots/06-approval-dialog-1440.png) | ![Applied and Verified](docs/screenshots/07-applied-verified-1440.png) | ![Verified Rollback](docs/screenshots/08-rolled-back-1440.png) |

---

## Live Benchmark Results

All 9 benchmark runs executed live against **Flagsmith Cloud v2** (`api.flagsmith.com` / `edge.api.flagsmith.com`) and **Gemini `gemini-3.8-flash`** under identical synthetic identities (`24` identities × `3` invariants = `72` checks per candidate), identical Flagsmith baseline snapshots, and an identical `4`-candidate sandbox budget (`N=1` live run per strategy/scenario; raw artifacts in `artifacts/benchmark_results.json`, sanitized ledger in [docs/evidence/benchmark.md](docs/evidence/benchmark.md)).

The third scenario (**`refund_settlement_guard`**) is **held out**: its name, flags, segments, and failure mode never appear in any LLM prompt or example. The runtime agent discovers the bug purely from sanitized runtime source code, live Flagsmith inventory, and failing witnesses.

```mermaid
xychart-beta
    title "Safe Eligible Feature Exposure Achieved with Zero Failures (%)"
    x-axis ["Checkout Tax v2", "Entitlements RBAC", "Refunds (HELD-OUT)"]
    y-axis "Retained Eligible Exposure (%)" 0 --> 100
    bar [0, 0, 0]
    bar [25, 86, 25]
    bar [67, 100, 67]
```
> *Bar order per scenario: `proposed_only` (0% safe — all blocked due to invariant failures) · `deterministic_baseline` (25%, 86%, 25%) · `ai_guided` (`gemini-3.8-flash`: **67%**, **100%**, **67%**).*

| Scenario | Held-Out | Strategy | Outcome | Top Candidate Found | Checks Passed | Failures | Retained Safe Exposure | Ops | SDK Evals | LLM Calls / Tokens | Duration | Sandbox Restored |
|---|---|---|---|---|---:|---:|---|---:|---:|---|---:|---|
| `checkout_tax_v2` | No | `proposed_only` | `BLOCKED` | Requested Change (Unsafe) | 60/72 | 12 | 0% safe (`24/24` broken) | 1 | 54 | 0 / — | 27.7s | YES |
| `checkout_tax_v2` | No | `deterministic_baseline` | `REVIEW_READY` | Scope `new_checkout` to `beta_cohort` | 72/72 | 0 | 25% (`6/24`) | 1 | 174 | 0 / — | 93.4s | YES |
| `checkout_tax_v2` | No | **`ai_guided`** | **`REVIEW_READY`** | **Enable `new_checkout` + exclude `legacy_tax_region`** | **72/72** | **0** | **67% (`16/24`)** | **2** | **149** | **2 / 7,911** | **73.8s** | **YES** |
| `entitlements_tier_guard` | No | `proposed_only` | `BLOCKED` | Requested Change (Unsafe) | 67/72 | 5 | 0% safe (`14/14` leaked) | 1 | 57 | 0 / — | 31.1s | YES |
| `entitlements_tier_guard` | No | `deterministic_baseline` | `REVIEW_READY` | Scope `premium_workspace` to `paid_pro_tiers` | 72/72 | 0 | 86% (`12/14`) | 1 | 174 | 0 / — | 100.6s | YES |
| `entitlements_tier_guard` | No | **`ai_guided`** | **`REVIEW_READY`** | **Scope `premium_workspace` to `paid_pro_tiers` + `internal_qa`** | **72/72** | **0** | **100% (`14/14`)** | **2** | **144** | **2 / 6,539** | **108.9s** | **YES** |
| `refund_settlement_guard` | **YES** | `proposed_only` | `BLOCKED` | Requested Change (Unsafe) | 66/72 | 6 | 0% safe (`24/24` broken) | 1 | 54 | 0 / — | 38.0s | YES |
| `refund_settlement_guard` | **YES** | `deterministic_baseline` | `REVIEW_READY` | Scope `instant_refund_v2` to `cod_payment_orders` | 72/72 | 0 | 25% (`6/24`) | 1 | 174 | 0 / — | 86.2s | YES |
| `refund_settlement_guard` | **YES** | **`ai_guided`** | **`REVIEW_READY`** | **Enable `instant_refund_v2` + exclude `split_shipment_orders`** | **72/72** | **0** | **67% (`16/24`)** | **2** | **144** | **2 / 7,013** | **85.5s** | **YES** |

### Fairness Disclosure on the Deterministic Baseline
To keep evaluation honest:
- `deterministic_baseline` (`generate_deterministic_candidates` in [llm.py](apps/api/flagwitness/integrations/llm.py)) enumerates single-segment positive allowlist rollouts in alphabetical segment order under the **same 4-candidate sandbox budget** and **same independent verifier**.
- It does **not** brute-force 2-operation global+exclusion patterns or multi-segment unions. On small 4-segment projects, an exhaustive non-LLM enumerator given a larger budget (8–16 live sandbox runs) could also discover single-segment exclusions without an LLM.
- The AI planner's measured benefit is proposing high-exposure multi-operation fixes (`+42 pp`, `+14 pp`, and `+42 pp` on the held-out scenario) **inside a tight 4-candidate live sandbox budget**, using **fewer Flagsmith SDK evaluations** (`144–149` vs `174`), while surfacing a plain-English root-cause explanation—an advantage that scales combinatorially as real projects add more interacting flags and segments.
- Sample size is `N=1` live run per strategy/scenario on synthetic fixtures; no statistical significance or production-wide generalization is claimed.

---

## Security & Reliability Controls

Full policy in [SECURITY.md](SECURITY.md). Key enforced controls (all covered by automated safety regressions in [test_safety_matrix.py](apps/api/tests/test_safety_matrix.py)):
- **Zero credentials in browser/logs/exports:** Same-origin Next.js server proxy (`/api/fw/*`), loopback-only API (`127.0.0.1`), cross-origin mutation blocking (`403`), and automatic secret scrubbing across logs, HTTP errors, and JSON/Markdown reports.
- **Strict environment allowlists:** Only two explicitly configured disposable environments (`fw-sandbox != fw-target`); arbitrary environment IDs or URLs rejected before any request.
- **Untrusted-input isolation:** Source code and intents wrapped in untrusted delimiters; LLM outputs strictly validated Pydantic schemas with zero shell, network, or write tool access; fixture checks run inside `python -I` with minimal scrubbed environment.
- **Fail-closed mutation guardrails:** Single-use `300s` expiring approvals bound to exact `candidate_id`, `evidence_digest`, `expected_target_digest`, and `operations_digest`; idempotency keys preventing duplicate writes; `409` drift rejection before apply or rollback; `WRITE_UNKNOWN` crash/timeout reconciliation without blind retries; fail-closed `UNKNOWN` on missing flags or SDK timeouts.

---

## Quick Start & Reproducibility

### Prerequisites
- Python `3.12` and [`uv`](https://docs.astral.sh/uv/)
- Node.js `22+` and `npm`
- A disposable Flagsmith project with two separate environments (`fw-sandbox`, `fw-target`) and an Organisation API Key
- A Google AI Studio Gemini API key (`GEMINI_API_KEY`)

### 1. Clone & Configure `.env`
```powershell
git clone <your-public-repo-url>
cd flagwitness
Copy-Item .env.example .env   # macOS/Linux: cp .env.example .env
# Populate your disposable Flagsmith project/env keys and GEMINI_API_KEY inside .env (gitignored).
git check-ignore .env
```

### 2. Install Locked Dependencies
```powershell
# Backend (Python 3.12 via locked uv.lock)
cd apps/api
uv sync --locked --python 3.12

# Frontend (Next.js 15 via locked package-lock.json)
cd ../web
npm ci
```

### 3. Verify Connectivity & Seed Flagsmith Environments
```powershell
cd apps/api
uv run python ../../scripts/verify_env.py
uv run python ../../scripts/seed_demo.py --env both --verify-baseline
```

### 4. Start FlagWitness Locally
```powershell
# Windows PowerShell (from repo root)
./scripts/dev.ps1 -EnableDemoWrites
```
Or start both processes manually (any OS):
```bash
# Terminal 1 — FastAPI loopback API
cd apps/api
FLAGWITNESS_ENABLE_DEMO_WRITES=true uv run uvicorn flagwitness.main:get_app --factory --host 127.0.0.1 --port 8000

# Terminal 2 — Next.js workspace
cd apps/web
npm run dev
```
Open **`http://127.0.0.1:3000`**.

---

## Verified Test Suite

Every command below has been executed directly against this codebase (exact ledger in [STATUS.md](STATUS.md)):

```powershell
# 1. Backend lint (Ruff) & 26 unit + safety regression + prompt-injection tests
cd apps/api
uv run ruff check flagwitness tests ../../fixtures ../../scripts
uv run pytest -v

# 2. Zero-credential offline witness replay (reproduces exact failing receipt in 1ms)
cd ../..
uv run --project apps/api python scripts/replay_witness.py --scenario checkout_tax_v2 --identity syn-chk-17 --flags new_checkout=true legacy_tax=true promo_stacking=true

# 3. Live Flagsmith + Gemini end-to-end roundtrip smoke (sandbox -> approve -> fw-target -> verify -> rollback)
cd apps/api
uv run python ../../scripts/smoke.py --scenario checkout_tax_v2 --execute-target-roundtrip

# 4. Live 3-scenario x 3-strategy benchmark (including held-out refund_settlement_guard)
uv run python ../../scripts/benchmark.py --repeats 1

# 5. Frontend strict TypeScript, zero-warning ESLint, Next.js 15.5.29 build, and live Playwright E2E + Axe WCAG 2.1 AA
cd ../web
npm run typecheck
npm run lint
npm run build
npm run test:e2e

# 6. Restore both disposable Flagsmith environments back to clean baseline parity
cd ../api
uv run python ../../scripts/reset_demo.py --env both --verify-baseline
```

---

## Honest Limitations & Non-Goals
- **Synthetic fixtures only:** All identities, traits, carts, accounts, and refund orders are synthetic test data. Zero observed failures proves only that declared invariants passed for the tested synthetic identities; it is **not** a production-wide safety guarantee.
- **No public writable deployment:** Management tokens and Flagsmith write flows stay strictly on local loopback (`127.0.0.1`). Do not deploy an unauthenticated management backend publicly.
- **No atomic multi-feature CAS in Flagsmith Cloud:** External writers racing between readback and write remain theoretically possible if an environment is shared; FlagWitness mitigates this with an exclusive disposable demo environment, per-feature atomic v2 `PUT`, pre/post SHA-256 digest checks, and `WRITE_UNKNOWN` reconciliation.
- **No percentage rollouts or arbitrary repository execution in MVP:** Percentage rollouts are disabled to keep sandbox and target evaluations comparable, and only reviewed in-repo fixtures run in the isolated subprocess.
- **AI disclosure:** Built with Google Antigravity (Gemini 4 Neon) as coding assistant; runtime AI uses Google Gemini Developer API (`gemini-3.8-flash`). Full attribution in [docs/ATTRIBUTION.md](docs/ATTRIBUTION.md).
