# FlagWitness — Demo Video Script & Director's Guide

**Target Duration:** **2:45** (165 seconds — squarely inside Toggle Wars' recommended 2–3 minute window).  
**Format:** 1080p or 1440×900, light mode, clean browser profile, clear voice narration, zero background music over speech.

---

## Pre-Recording Checklist (3 Minutes Before Rolling)

1. **Restore clean Flagsmith baseline parity** (both `fw-sandbox` and `fw-target` identical):
   ```powershell
   cd apps/api
   uv run python ../../scripts/reset_demo.py --env both --verify-baseline
   ```
2. **Start FlagWitness cleanly with demo target writes enabled** (from repo root):
   ```powershell
   ./scripts/dev.ps1 -EnableDemoWrites
   ```
3. **Prepare 2 clean browser tabs** (incognito or clean profile, bookmarks bar hidden, 100% zoom at `1440×900`):
   - **Tab 1:** `http://127.0.0.1:3000` (FlagWitness Start Screen — confirm green **`Parity OK`** and **`Flagsmith Live`** badges in top bar).
   - **Tab 2:** Your Flagsmith Cloud dashboard open to **Project `FlagWitness` → Environment `fw-target` → Features** (showing `new_checkout` currently **OFF**, `legacy_tax` **OFF** with 1 segment override on `legacy_tax_region`). **Never open API Keys / Settings tabs while recording.**
4. **Optional Tab 3 (Benchmark evidence):** `docs/evidence/benchmark.md` rendered nicely in GitHub or VS Code preview, ready for the 2:05–2:28 benchmark beat.
5. **Privacy check:** Close notifications, hide email/API key windows, confirm zero tokens visible anywhere.

---

## Shot-by-Shot Script & Word-for-Word Narration

### Scene 1 — The Problem in Plain English (`0:00 – 0:18`, 18s)
- **Screen:** Start on **Tab 1** (`http://127.0.0.1:3000` — Start Screen showing the 3 scenario cards and live Flagsmith `fw-target` baseline on the right). Hover briefly over `new_checkout (default: false)` and `legacy_tax (seg:legacy_tax_region = true)`.
- **Narration:**
  > "Feature flags let teams turn on new features instantly without deploying code. That speed has a hidden trap: because no code is deployed, your CI tests never run—and flipping one switch can clash with another flag already turned on for a specific group of customers. That's why we built **FlagWitness**: *prove it before you flip it.*"

---

### Scene 2 — Live Flagsmith Setup & Proposed Dangerous Rollout (`0:18 – 0:40`, 22s)
- **Screen:**
  - `0:18`: Briefly switch to **Tab 2 (Flagsmith Dashboard — `fw-target`)** showing `new_checkout` OFF and `legacy_tax` overriding `legacy_tax_region`.
  - `0:26`: Switch back to **Tab 1 (FlagWitness)**. Point to the top bar (`target fw-target / sandbox fw-sandbox`, `Parity OK`, `Flagsmith Live`).
  - `0:31`: Keep **Checkout v2 & Legacy VAT Interaction** selected, intent *"Enable new_checkout globally for all customers."*, strategy **`AI-Guided (gemini-3.8-flash)`**. Click **`Run sandbox investigation →`**.
- **Narration:**
  > "Here is our live Flagsmith project with two separate environments: a release target (`fw-target`) and an isolated mirror (`fw-sandbox`). Notice `new_checkout` is off, while `legacy_tax` is enabled for customers in our legacy VAT region. Suppose a developer asks to enable `new_checkout` globally for everyone. Instead of flipping it blind, FlagWitness runs the investigation inside `fw-sandbox` first."

---

### Scene 3 — Live Investigation & Executable Failure Witness (`0:40 – 1:15`, 35s)
- **Screen:**
  - `0:40`: Watch live stage transitions (`Baseline → Probe → Compare`) and live activity events streaming in real time. *(Note for editing: the real live sandbox loop with 144+ Flagsmith SDK evaluations and Gemini 3.8 Flash takes ~65–80 seconds; cleanly speed up the middle wait with a subtle on-screen label **`Live sandbox run — 4× time-lapse (68s actual)`** so viewers see genuine execution with zero dead air!)*
  - `0:52`: Landing on **`Review ready`**! Pause 3 seconds so judges immediately absorb the **Executive Investigation Verdict** (`Prevented failures: 12`, `Retained safe exposure: 67% (16/24)`, `149 SDK evals`) and the **Requested Rollout vs Verified Alternative** side-by-side comparison.
  - `1:02`: Click **`Inspect failing witness (syn-chk-18)`**. The right-side **Witness Inspector** slides open showing `Expected: total_cents == 91200` vs `Actual: total_cents == 93575 (+2375 cents)`, resolved Flagsmith flags (`new_checkout: true`, `legacy_tax: true`), exact source code lines (`fixtures/checkout/app.py:L39-L51`), and the copyable replay command.
- **Narration:**
  > "FlagWitness verifies baseline parity across Flagsmith, resolves 24 synthetic customer profiles through the live Flagsmith Edge SDK using transient identities, and runs our real checkout calculation inside an isolated subprocess. Immediately, it catches **12 invariant failures** in `legacy_tax_region`. Opening a witness shows the exact broken receipt: expected 91,200 cents, actual 93,575—a 23-dollar overcharge caused when `new_checkout` and `legacy_tax` interact, pinned to the exact source lines with a one-line offline replay command."

---

### Scene 4 — AI-Generated Alternative Verified Independently (`1:15 – 1:38`, 23s)
- **Screen:**
  - `1:15`: Close the Witness Inspector (`Esc`) and frame the **Requested rollout vs verified alternative** card and the **Verified candidate comparison** table below.
  - `1:24`: Expand **Cohort breakdown** on Candidate `#1` briefly (showing `legacy_tax_region: 0/8 exposed`, `standard_vat: 16/16 exposed`).
- **Narration:**
  > "Next, Gemini 3.8 Flash reads the live Flagsmith inventory, sanitized code excerpt, and failing witnesses—with zero write permissions—and proposes concrete alternatives. FlagWitness independently tests every alternative live in `fw-sandbox`. The winning configuration enables `new_checkout` globally while adding a priority-zero Flagsmith segment override excluding `legacy_tax_region`. That prevents **all 12 failures** while still shipping the feature to **67% of eligible customers**—zero AI guesswork, 100% verified by execution."

---

### Scene 5 — Human-in-the-Loop Approval & Live Flagsmith Apply (`1:38 – 2:05`, 27s)
- **Screen:**
  - `1:38`: Click **`Review & approve for fw-target →`**. The **Approve & apply to fw-target** dialog opens showing the exact 2 Flagsmith operations, `72/72 pass · 16/24 exposed`, `Expected target digest`, and `Evidence digest`.
  - `1:45`: Check the confirmation box and click **`Confirm & apply to fw-target`**.
  - `1:53`: Dialog closes → green **`Applied & verified on fw-target: 72/72 live checks passed`** banner and Custody Steps 1–3 checked green!
  - `1:58`: Switch to **Tab 2 (Flagsmith Dashboard — `fw-target`)** and refresh: show `new_checkout` is now **ON** with **1 Segment Override** (`legacy_tax_region = false`) live inside Flagsmith!
- **Narration:**
  > "Nothing touches the target environment automatically. Our approval gate binds a single-use, expiring approval token to the exact diff and live target digest. I review the two Flagsmith operations and confirm. FlagWitness checks for drift, writes the v2 feature version to `fw-target`, and runs 72 live verification checks directly against `fw-target`—all passing. Switching to the real Flagsmith dashboard, there is `new_checkout` enabled with the `legacy_tax_region` exclusion live."

---

### Scene 6 — Explicit Verified Rollback (`2:05 – 2:22`, 17s)
- **Screen:**
  - `2:05`: Switch back to **Tab 1 (FlagWitness)** and click **`Review & approve rollback →`**. Show the precomputed inverse operations (`REMOVE OVERRIDE`, `SET DEFAULT = false`) and exact post-apply digest check.
  - `2:11`: Check the box and click **`Confirm rollback on fw-target`**.
  - `2:17`: Green **`Rollback verified on fw-target: exact baseline digest restored & 72/72 live checks passed`** banner + all 4 custody steps green + top bar returns to **`Parity OK`**!
- **Narration:**
  > "Need to undo? FlagWitness precomputes the exact inverse operations. One explicit rollback approval checks that nobody modified `fw-target` externally, restores the exact baseline digest, re-verifies all 72 checks, and brings both Flagsmith environments right back to parity."

---

### Scene 7 — Held-Out Generalization & Live Benchmarks (`2:22 – 2:45`, 23s)
- **Screen:**
  - `2:22`: Switch to **Tab 3** (`README.md` / `docs/evidence/benchmark.md` benchmark table & exposure chart) showing all 3 scenarios—highlighting **`refund_settlement_guard (HELD-OUT)`** (`67%` AI-guided vs `25%` deterministic checklist, `0` failures, `144` vs `174` SDK evals).
  - `2:36`: Return briefly to **Tab 1** (`FlagWitness` header & verdict) for the closing line.
- **Narration:**
  > "To prove this isn't a hardcoded demo, we ran a live Flagsmith benchmark across three domains—including a **held-out shipping and refund scenario** completely absent from all AI prompts. Under the same four-candidate sandbox budget, AI-guided review outperformed a fixed non-LLM rollout checklist on every scenario—from 25% to 67% safe exposure on checkout and held-out refunds, and 86% to 100% on entitlements—using fewer Flagsmith SDK calls. All tests use synthetic fixtures, not production traffic. **FlagWitness: prove it before you flip it.**"

---

## Recording & Editing Guardrails
- **Honest editing only:** Speeding up the ~65s live Flagsmith sandbox wait is fine *only* if clearly labeled (`4× time-lapse — 68s actual`). Never splice mock data or hide failures.
- **Audio & readability:** Record narration with a clear mic, zoom browser slightly (`100%` at `1440×900` or `110%` at `1920×1080`) so diff lines and metrics stay readable on laptop screens.
- **Fallback readiness:** If internet/Flagsmith has a transient hiccup during recording, you can also show a saved completed run from **Review history** (explicitly stating it was recorded earlier) or reset parity cleanly via `scripts/reset_demo.py --env both`.
