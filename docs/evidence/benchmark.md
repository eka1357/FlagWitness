# FlagWitness Live Benchmark Results (Synthetic Fixtures)

- **Provider**: Flagsmith Cloud v2 (`api.flagsmith.com` / `edge.api.flagsmith.com`)
- **Runtime Model**: `gemini-3.8-flash` (`google-genai`)
- **Repeats per strategy/scenario**: `N=1`
- **All data synthetic**: `true` (not production traffic; no statistical significance claims).

| Scenario | Held-Out | Strategy | State | Winner | Pass/Checks | Fail | Intended Exposure | Ops | SDK Evals | LLM Calls / Tokens | Duration | Sandbox Restored |
|---|---|---|---|---|---:|---:|---|---:|---:|---|---:|---|
| `checkout_tax_v2` | no | `proposed_only` | `BLOCKED` | Requested Change | 60/72 | 12 | 24/24 (100%) | 1 | 54 | 0 / — | 27.7s | YES |
| `checkout_tax_v2` | no | `deterministic_baseline` | `REVIEW_READY` | Scope new_checkout to beta_cohort only | 72/72 | 0 | 6/24 (25%) | 1 | 174 | 0 / — | 93.4s | YES |
| `checkout_tax_v2` | no | `ai_guided` | `REVIEW_READY` | Default enable new_checkout with legacy_tax_region exclusion override | 72/72 | 0 | 16/24 (67%) | 2 | 149 | 2 / 7911 | 73.8s | YES |
| `entitlements_tier_guard` | no | `proposed_only` | `BLOCKED` | Requested Change | 67/72 | 5 | 14/14 (100%) | 1 | 57 | 0 / — | 31.1s | YES |
| `entitlements_tier_guard` | no | `deterministic_baseline` | `REVIEW_READY` | Scope premium_workspace to paid_pro_tiers only | 72/72 | 0 | 12/14 (86%) | 1 | 174 | 0 / — | 100.6s | YES |
| `entitlements_tier_guard` | no | `ai_guided` | `REVIEW_READY` | Scoped rollout of premium workspace to paid pro tiers and internal QA | 72/72 | 0 | 14/14 (100%) | 2 | 144 | 2 / 6539 | 108.9s | YES |
| `refund_settlement_guard` | YES | `proposed_only` | `BLOCKED` | Requested Change | 66/72 | 6 | 24/24 (100%) | 1 | 54 | 0 / — | 38.0s | YES |
| `refund_settlement_guard` | YES | `deterministic_baseline` | `REVIEW_READY` | Scope instant_refund_v2 to cod_payment_orders only | 72/72 | 0 | 6/24 (25%) | 1 | 174 | 0 / — | 86.2s | YES |
| `refund_settlement_guard` | YES | `ai_guided` | `REVIEW_READY` | Default enable instant_refund_v2 with split_shipment_orders exclusion override | 72/72 | 0 | 16/24 (67%) | 2 | 144 | 2 / 7013 | 85.5s | YES |
