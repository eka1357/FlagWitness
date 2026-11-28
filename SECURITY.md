# Security and reliability policy

Scope: local single-user demo with two disposable environments, synthetic fixture identities and explicitly approved mutations. Not production-ready. Fail closed.

| Threat | Required control |
|---|---|
| Secret exposure | .env ignored; server-side only; redact provider headers/tokens, prompt input, trace and screenshots; no env values in error output; git secret scan before push |
| Wrong environment | exact project/environment ID allowlists, sandbox != demo target, deny unknown IDs, no real production; verify identity before each write |
| Prompt injection | treat repository content and logs as untrusted; schema-only proposal; never pass secrets or authorize model commands |
| Arbitrary execution | reviewed fixture runner only; no untrusted repo, no generated scripts; restricted process/container, timeout, no network, minimal env |
| Stale approval | one-use approval bound to run, target, evidence digest, exact diff, expected state and expiry (default 5 min); re-read target before applying |
| Concurrent edits | local per-target mutex, dedicated exclusive environment, compare state/readback; external race remains if API lacks atomic preconditions |
| Partial/ambiguous write | persist before/after; no blind retry; inspect current state, mark WRITE_UNKNOWN; require fresh reconciliation and human approval |
| Rollback overwrites newer work | compare exact expected post-apply digest; inverse operations only; human approval; verify restored state and fixture outcomes |
| SDK failure/cache | missing flag/timeout/rate limit → UNKNOWN, never use default false as verified result; bounded polling/readback; no approval on incomplete evidence |
| Public exposure | loopback bind, same-origin checks, no wildcard CORS; no public writable service; public demo only sanitized read-only static evidence |
| Cost/DoS | cap cases/candidates, calls, output, duration; limited retries safe reads; explicit user consent for paid services |

Use a private local config and least privilege available. Separate credentials where feasible; if provider only grants broad permissions, record risk and use dedicated throwaway project. No project-wide rule editing in candidate loop. Do not include actual user traits. No real payments or external customer actions; fixture app pure calculations. CLI invocation must be structured argument list, never shell interpolation. Block arbitrary URL input; fixed trusted provider endpoints. Do not persist raw full prompts if sensitive. Avoid log injection; escape all text in UI. For npm components, inspect source, license and transitive deps. No dynamic download during execution.

Before submission: search tracked files and git history for keys; rotate any exposed credential immediately (deleting file isn't enough); inspect browser devtools/network and exported report; confirm no secret in video. If a security incident occurs, stop writes, revoke credentials, record only scrubbed facts, reconcile demo env manually. No automatic production-like rollback.
