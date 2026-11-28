# Demo & submission | Toggle Wars Track 02

Official deadline 29 Nov 20:00 IST, submit by 18:00. Rules require public GitHub, README setup & Flagsmith usage, short working demo. Confirm actual portal requirements before submitting. Four judging dimensions: Flagsmith centrality, impact, creativity, demo clarity. Track 02 rewards agent using CLI/API/MCP, saving time, human approval, clear output. No claim of winning certainty.

## 2:40 target script (adjust to actual implementation)
| Time | Narration and actual screen |
|---|---|
| 0:00–0:15 | “A flag change can introduce a bug without deploying code. We need to know who breaks before we flip it.” Show baseline vs faulty checkout on synthetic identity. |
| 0:15–0:35 | Show real Flagsmith dashboard environment/flags and FlagWitness connection, enter proposed change. No keys. |
| 0:35–1:05 | Show agent hypotheses, actual SDK evaluations and test activity; open counterexample expected vs actual and replay ID. |
| 1:05–1:30 | Compare actual candidate evidence, tested exposure, unknowns and recommended diff. Show why candidate wins, not LLM opinion. |
| 1:30–2:00 | Review target, rollback, explicit approval, actual Flagsmith change and readback/verification. |
| 2:00–2:15 | Approve rollback, show restored state. |
| 2:15–2:30 | Show real benchmark table with held-out result and limits, distinguish synthetic from production. |
| 2:30–2:40 | “FlagWitness: prove it before you flip it. Evidence for tested scenarios, not a guarantee.” |

Record light mode at 1440×900 or 1080p, zoom text legible, clear narration, no music over speech, no fake progress. Edit waiting gaps honestly (label time compression). Use actual screen capture; do not generate false dashboards. Have a local sanitized recorded run as fallback if network fails, clearly labeled recorded. Don't expose tokens, browser profile or personal email. Video target is recommendation, not rule-mandated duration.

## Submission copy (draft; verify before publication)
FlagWitness is an AI-assisted change reviewer for Flagsmith. It evaluates proposed flag configurations against synthetic test identities, reproduces application invariant failures and compares alternative configurations using executable evidence. A human approves a specific verified change to a disposable demo environment; the system checks the result and supports explicit rollback. It is designed for pre-release review, not a production safety guarantee.

## Checklist
- [ ] Public GitHub with original code, clean commit history, chosen license and attribution; no secrets, no large raw logs.
- [ ] README real install, seed, run, test commands verified on clean checkout; env variables, Flagsmith usage, architecture, model disclosure, limitations.
- [ ] Working demo/video link access tested in private browser; screenshots real, evidence trace reproducible.
- [ ] Actual test results and benchmark, including misses/unknowns and synthetic labeling.
- [ ] Track 02 only; clearly demonstrate sponsor API/CLI/SDK; human approval visible.
- [ ] Review official rules and submission form; do not assume live hosted app mandatory (not in listed rules). If hosted, read-only evidence only.
- [ ] Submit and verify receipt before internal cutoff; save confirmation privately.
