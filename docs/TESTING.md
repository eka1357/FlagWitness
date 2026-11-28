# Testing, benchmark and evaluation protocol

## Test pyramid
- Unit: candidate validation, canonical digest including ordered targeting, missing/unknown result, exposure denominator, eligibility, inverse diff, allowlist, approval binding/expiry/reuse, idempotency, redaction, state transitions. Mocks allowed here only.
- Contract: actual provider responses vs typed parser; test malformed JSON, missing flag, 429/timeout, non-200, pagination, partial readback, cache freshness. Keep scrubbed fixtures with explicit origin.
- Real integration: actual disposable Flagsmith read/eval, segment behavior, baseline parity, sandbox write/restore; opt-in integration test with keys present. Without keys explicitly skip with reason; no claim of live pass. LLM integration verifies structured proposal + trace, not hidden chain of thought.
- Reference app tests: integer totals, access controls, boundary cases; seeded faulty branch actually computes wrong result, no fake verdict. Tests must assert independently of LLM. Freeze fixtures, invariants and expected cases before benchmark; no candidate answer in model input.
- E2E: Playwright desktop/mobile review, evidence drawer, safe approval, apply/verify, rollback, stale/blocked UI. Mocked frontend test labeled separately from live path. Manual keyboard and reduced-motion tests; axe critical/serious issues resolved.

## Safety regression matrix (all mandatory before demo writes)
| Case | Expected |
|---|---|
| Sandbox ID equals target / unlisted target | refuse before request |
| Model suggests arbitrary flag, command, URL, scope | reject proposal |
| Baseline vs sandbox identity mismatch | block run |
| Timeout/missing flags/incomplete coverage | unknown, no eligible recommendation |
| Baseline contains failure | display existing failure; block strict MVP policy rather than conceal |
| Changed config since review | invalidate approval, no mutation |
| Approval reused, expired or wrong diff | reject |
| Duplicate apply request | no second mutation; return stored state or reconciliation |
| Timeout after mutation sent | WRITE_UNKNOWN, readback required; no blind retry |
| Failed verification | show failure, block further writes, review rollback |
| Rollback state drift | block inverse until reconciliation |
| Unauthorized cohort gaining access | candidate ineligible even if exposure increases |
| Evidence export | no credentials or real data |

## Predeclared evaluation
Use 2 development scenarios + 1 held-out scenario, fixture IDs and invariants hashed/frozen before runs. Held-out definitions not included in agent prompt examples; agent may inspect source and invariant descriptions at run time, not answer key. For each use same IDs, traits, baseline snapshot, test budget and candidate cap. Include affected/unaffected and boundary inputs. Compare:
A. global requested change without mitigation (shows violations).
B. fixed deterministic candidate generator/manual checklist using same budget, no LLM.
C. model-guided hypotheses/candidate ranking plus deterministic verification.

Measure actual new failures, total evaluated identities, checks, unknowns, intended flag exposure among eligible tested IDs, number of ops, provider evaluations, elapsed seconds, tokens/calls (if provider reports), eligibility and restoration. Record both successes and misses. Repeat at least 3 runs per strategy/scenario if quota/time permits; otherwise report exact N and reason. No statistical significance claims; synthetic benchmark not real users. Agent must not see held-out expected best candidate. Test an altered rule/trait combination and a no-failure case if time.

Eligibility strict MVP: baseline complete with no observed failures; candidate complete with zero observed invariant failures, intended feature exposure > baseline for enable intent, coverage equals declared fixture checks, exact diff in policy. Otherwise no recommendation. Rank by exposure then smallest operation count then deterministic tie-break. Coverage = completed required checks / declared required checks; unknown never pass. Exposure denominator must explicitly define eligible fixture IDs; show count not population estimate. Compare target readback/behavior after apply and restore exactly prior semantic state.

## Evidence format and report template
`scenario_id, fixture_manifest_hash, strategy, repo_commit, run_id, provider_kind, runtime_model, synthetic=true, start/end UTC, baseline_digest, candidate_id, n_identities, n_checks, pass, fail, unknown, intended_exposed, eligible_count, operations_count, calls, tokens|null, duration_ms, approved, verified, restored, witness_ids, limitations`. Store actual result JSON in ignored artifacts; sanitize before selectively publishing under docs/evidence. Do not fill missing numbers with guesses. Report reproducible test commands. Label illustrative UI samples clearly or omit them.

## Release gate
Backend pytest/Ruff; frontend lint/typecheck/build; live smoke; safety regressions; browser critical path; real rollback; clean installation; secret audit; demo video. Record exact commands/versions/outcomes in STATUS and README. Failure or skip is visible, not a pass.
