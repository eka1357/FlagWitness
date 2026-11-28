# FlagWitness | Product requirements

**Prove it before you flip it.** An evidence-driven feature flag change reviewer that answers: who changes, what breaks, and what alternative preserves the intended release? Track 02, Toggle Wars, $1,000; solo builder. Status: proposed, not implemented. Original implementation inspired by counterexample-driven verification and agentic release safety; no copying of winning submissions.

## User and problem
Primary user: developer or release engineer preparing a feature flag change in a service with interacting flags and segment targeting. Existing tests often exercise only default cohorts; changing flags without deploying code can expose an untested branch. Existing rollout and observability tools already address parts of release risk; our differentiated demo is pre-change executable witnesses plus verified alternatives using real Flagsmith evaluation.

## Product flow
1. Open a dedicated demo project; show verified target and sandbox names, connection, repo revision, synthetic fixture count. Target is never real production.
2. Choose a reference scenario and enter a bounded request (e.g. enable new checkout globally). Display parsed intent, scope and proposed diff; user confirms analysis intent, not write permission.
3. Read current flag and segment state, inventory code references, baseline test and map synthetic cohorts. Agent ranks hypotheses based on reviewed repo context and baseline evidence.
4. In sandbox only, test requested configuration and alternatives, resolve each identity via Flagsmith, execute the corresponding app behavior and invariants. Stream actual progress and report failures, unknowns and changed users.
5. Show reproducible witnesses: identity traits, resolved flag values, invariant, expected/actual output, code reference, test command and evidence ID. Compare baseline vs requested vs alternatives with same fixture set.
6. Rank eligible candidates by no newly observed violations, required invariant coverage, then maximum intended feature exposure, then smallest change. Require at least one eligible candidate; otherwise abstain.
7. User reviews exact diff, target, evidence digest and rollback plan. Explicit approval authorizes this one operation. Re-read configuration, reject drift, apply only to demo target, verify readback and behavior. Rollback requires its own explicit approval and fresh state.
8. Export scrubbed evidence JSON/Markdown. Re-run or inspect historical runs locally.

## Scope and acceptance
| ID | Requirement | Acceptance |
|---|---|---|
| P0-1 | Live integration | CLI/API read and SDK evaluation against disposable Flagsmith; visible provider evidence, no fallback pretending success |
| P0-2 | Counterexample | Baseline and proposed cases run real application code; at least one seeded interaction fails with reproducible expected/actual evidence |
| P0-3 | Agent intelligence | Runtime model proposes structured hypotheses/candidates, not just summaries; capture redacted tool/evidence trace; compare to fixed baseline |
| P0-4 | Verified alternative | At least two alternatives where feasible; candidate eligibility derived from independent tests, not LLM or fixed answer |
| P0-5 | Safe commit | exact diff approval, fresh snapshot, target allowlist, post-readback verification, approved rollback and verified restoration |
| P0-6 | Generalization | 3 scenarios with separate invariant types; one held out from prompt examples; no expected fix in agent input; publish actual results incl failures |
| P0-7 | Usability | a fresh reviewer completes propose→witness→approve→rollback without CLI; desktop and mobile layouts; keyboard accessible |
| P0-8 | Reproducibility | clean install, secret setup, seed/reset, real smoke and benchmark commands documented and executed |
| P1 | Extras | export, history, optional command palette, narrow public read-only demo only after P0 |

## Reference app scenarios (synthetic)
- Checkout: new checkout × legacy tax behavior; invariant total = subtotal + tax − discounts, using integer cents. Include unaffected users and exact boundary inputs.
- Entitlements: premium feature × legacy account mode; invariant unauthorized tier cannot gain restricted access; preserve eligible tier access. Never weaken authorization to pass tests.
- Held-out shipping/refund scenario: a separate fixture and invariant authored before evaluation, excluded from agent examples. E.g. refund cannot exceed captured total. Builder freezes fixture manifest and expected assertions before running; do not reveal candidate answer to agent. If time permits use a reviewer-authored variant.

Every case is synthetic and explicitly labeled. Actual observed counts replace planned targets. A zero-failure result only means tested checks passed. No app-wide safety promise; no general arbitrary repository scanner, automated production rollout, live traffic replay, causal experiment claims or large multi-tenant service in MVP. Track 02 does not require a Track 01 A/B test; do not bolt one on.

## Value measures
Report actual duration, model calls/tokens when provided, Flagsmith evaluations, number of identities/configurations/checks, newly failing checks, unknown cases, intended exposure and exact operation diff. Compare with a fixed manual checklist or deterministic candidate generator under the same budget; if no measured benefit, say so. Success is a convincing bounded workflow, not a guaranteed contest win.
