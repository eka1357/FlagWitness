# FlagWitness — Toggle Wars Track 02 Submission Packet

Ready-to-paste submission details for **Toggle Wars: The Flagsmith Experimentation Hackathon** (WeMakeDevs × Flagsmith).

---

## 1. Portal Summary Fields

- **Project Name:** FlagWitness
- **Tagline:** Prove it before you flip it — AI-assisted pre-change verification, executable counterexamples, and approval-gated rollback for Flagsmith.
- **Track:** Track 02 — AI Agents and Feature Flags ($1,000)
- **Team:** Solo builder
- **License:** MIT ([LICENSE](LICENSE))
- **Public GitHub Repository:** `<INSERT_PUBLIC_GITHUB_REPO_URL>`
- **Demo Video Link (2:45):** `<INSERT_YOUTUBE_OR_LOOM_UNLISTED_URL>`

---

## 2. Short Description (Portal Overview)

Flipping a feature flag doesn't deploy new code—so normal CI tests never run—yet two interacting flags can silently break checkout totals, leak permissions, or over-refund orders for specific customer segments.

**FlagWitness** is an AI-assisted change reviewer built directly on **Flagsmith**. Before you flip a flag, FlagWitness tests the proposed change inside an isolated Flagsmith sandbox (`fw-sandbox`) using synthetic test customers evaluated via the official Flagsmith SDK. When an invariant breaks, FlagWitness captures an exact executable counterexample ("witness"), uses **Gemini 3.8 Flash** to diagnose the interaction and propose targeted Flagsmith alternatives, independently verifies every candidate live in Flagsmith, and presents the prevented failures and retained exposure to a human reviewer. Only after explicit single-use approval does FlagWitness update the demo target (`fw-target`), verify live behavior, and keep verified one-click rollback ready.

---

## 3. Problem Statement (Non-Technical Explanation)

Modern teams ship features behind feature flags so they can turn them on instantly without redeploying code. That speed creates a blind spot: **flag combinations are rarely tested together across every customer segment.**

Turning on a feature flag is like flipping a light switch without checking what else shares the circuit. A new checkout experience may pass every test for normal customers, yet silently overcharge customers in a legacy VAT tax region when `new_checkout` and `legacy_tax` are active at the same time. Today, teams either discover these bugs in production after real customers complain, or stall launches out of fear.

---

## 4. How Flagsmith Is Used (Core Architecture)

Flagsmith is not a wrapper—FlagWitness cannot run without live Flagsmith APIs and SDK evaluation:

1. **Programmatic Provisioning (`Flagsmith Management API v1`):** `scripts/seed_demo.py` creates 12 shared project-level trait segments and 9 feature flags across two explicitly allowlisted disposable environments (`fw-sandbox` and `fw-target`) and enforces identical canonical SHA-256 baseline digests before every investigation.
2. **Feature Versioning v2 Mutations (`/api/__future__/environments/{env_key}/features/{feature_id}/`):** Both demo environments use Flagsmith Feature Versioning v2. FlagWitness reads and publishes atomic per-feature updates combining `environment_default` and priority-ordered `segment_overrides` without mutating shared project-level segment rules.
3. **Real-Time Synthetic Identity Evaluation (`flagsmith==5.5.0` Python SDK):** Resolves 24 synthetic identities with inline traits per configuration via `get_identity_flags(..., transient=True)` against Flagsmith's Edge API (`edge.api.flagsmith.com`), preventing identity table pollution and cross-run trait leakage while polling Edge convergence (`~2.1s` measured) after every write.
4. **Human-Approved Apply & Verified Rollback:** Re-reads live `fw-target` config to reject external drift (`409`), applies the approved Flagsmith diff, executes 72 live verification checks directly against `fw-target`, and provides explicit approval-gated inverse rollback restoring the exact baseline digest.

---

## 5. AI Agent Architecture, Human-in-the-Loop Safety, & Benchmark Evidence

### Why the AI Is Genuinely Useful (Not Cosmetic)
- **Strict separation of proposal vs. proof:** `gemini-3.8-flash` (`google-genai==1.75.0`) receives only sanitized live Flagsmith inventory, untrusted-delimited fixture source excerpts, and real failing witnesses. It outputs strictly validated Pydantic schemas (`Hypothesis` + `ProposedCandidate`) and has **zero shell, network, or Flagsmith write tools**. Every candidate is independently tested in `fw-sandbox` inside a `python -I` isolated subprocess; eligibility and ranking are 100% deterministic.
- **Unseen Held-Out Generalization:** We authored a third scenario—**`refund_settlement_guard`** (shipping & split-parcel refund settlement)—and kept its name, flags, segments, and bug completely absent from all LLM prompts and examples. At runtime, the agent discovered the `instant_refund_v2 × split_shipment_ledger` bug from source + witnesses and proposed a verified exclusion config.

### Measured Live Benchmark (`N=1` per strategy/scenario, Flagsmith Cloud v2 + `gemini-3.8-flash`)

| Scenario | Held-Out | Unmitigated (`proposed_only`) | Fixed Checklist (`deterministic_baseline`) | AI-Guided (`gemini-3.8-flash`) |
|---|---|---|---|---|
| `checkout_tax_v2` | No | `BLOCKED` (12 failures) | 72/72 pass · **25%** (`6/24`) exposed · 174 SDK evals | 72/72 pass · **67%** (`16/24`) exposed · 149 SDK evals · 73.8s |
| `entitlements_tier_guard` | No | `BLOCKED` (5 failures) | 72/72 pass · **86%** (`12/14`) exposed · 174 SDK evals | 72/72 pass · **100%** (`14/14`) exposed · 144 SDK evals · 108.9s |
| `refund_settlement_guard` | **YES** | `BLOCKED` (6 failures) | 72/72 pass · **25%** (`6/24`) exposed · 174 SDK evals | 72/72 pass · **67%** (`16/24`) exposed · 144 SDK evals · 85.5s |

*Fairness disclosure:* Both strategies share the exact same 24 synthetic identities, baseline snapshot, independent verifier, and 4-candidate sandbox budget. The deterministic baseline enumerates single-segment allowlists alphabetically (it does not brute-force multi-operation exclusions/unions); on small 4-segment projects a larger brute-force budget (8–16 sandbox runs) could find single-segment exclusions without an LLM, whereas the AI planner finds multi-operation solutions inside the tight 4-candidate budget using fewer Flagsmith SDK evaluations while explaining the root cause in plain language. Full evidence in [docs/evidence/benchmark.md](docs/evidence/benchmark.md).

### Track 02 Human-in-the-Loop Safeguards
- Single-use, `300s` expiring approvals bound to exact `candidate_id`, `evidence_digest`, `expected_target_digest`, and `operations_digest`.
- Idempotency keys prevent duplicate target writes; drift checks (`409`) block stale approvals or unsafe rollbacks; ambiguous timeouts transition to `WRITE_UNKNOWN` requiring explicit readback reconciliation instead of blind retry.
- Same-origin Next.js server proxy ensures zero Flagsmith or Gemini keys ever enter the browser.

---

## 6. Tech Stack & Verification Summary

- **Backend:** Python 3.12 (`uv`), FastAPI, Pydantic v2, Official Flagsmith Python SDK (`5.5.0`), HTTPX, Google GenAI SDK (`1.75.0` / `gemini-3.8-flash`), SQLite WAL.
- **Frontend:** Next.js 15.5.29 (App Router), React 19, strict TypeScript, Tailwind CSS 4, Lucide, reduced-motion-safe Motion.
- **Verification Evidence:**
  - `26/26` backend pytest tests passing (all 13 mandatory safety regression cases, all 3 reference fixtures, unseen custom intents, prompt-injection defense) + `ruff check` (`0` errors).
  - `tsc --noEmit`, `eslint --max-warnings=0`, and `next build` (`0` errors, `0` warnings).
  - `3/3` live Playwright E2E tests passing against real Flagsmith Cloud + Gemini 3.8 Flash (`0` console/page errors, `0` Next.js dev overlay issues, `0` critical/serious `@axe-core/playwright` WCAG 2.1 AA violations, `0` horizontal overflow at `1440`/`1024`/`390`/`360`).
  - Full repo secret scan (`0` leaked credentials) and clean-clone reproducibility verified.

---

## 7. AI Disclosure & Honest Limitations

- **Coding Assistant:** Google Antigravity (Gemini 4 Neon) assisted with architecture review, implementation, and verification; all code, tests, and live outputs were reviewed and verified by the builder.
- **Runtime Model:** Google Gemini Developer API (`gemini-3.8-flash`), bounded strictly to typed JSON schema proposals.
- **Limitations:** Synthetic demo fixtures only (not a production-wide safety guarantee); local loopback execution only (no public unauthenticated management endpoint); percentage rollouts and arbitrary external repo execution are out of scope for MVP.

---

## 8. Final Pre-Submit Portal Checklist

- [ ] Push clean local Git repository to a public GitHub URL and replace `<INSERT_PUBLIC_GITHUB_REPO_URL>` above.
- [ ] Verify the public GitHub repository opens in an incognito window with all 6 screenshots in `README.md` rendering cleanly and zero `.env` or secret files present.
- [ ] Record the 2:45 demo video following [DEMO_SCRIPT.md](DEMO_SCRIPT.md), upload (public or unlisted), test playback in an incognito window, and paste URL above.
- [ ] Submit to Toggle Wars Track 02 on WeMakeDevs before the **2026-11-29 20:00 IST** deadline (internal cutoff **18:00 IST**).
