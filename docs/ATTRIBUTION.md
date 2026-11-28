# Attribution register

All application source code, synthetic reference fixtures, SVG brand mark, and UI components in FlagWitness are original implementations authored for Toggle Wars Track 02 (WeMakeDevs × Flagsmith). No third-party application source code or template UI code was copied.

## Open-source libraries and SDKs

| Item | Source URL | License | Usage in FlagWitness |
|---|---|---|---|
| Flagsmith Python SDK (`flagsmith==5.5.0`) | https://github.com/Flagsmith/flagsmith-python-client | BSD-3-Clause | Remote transient SDK evaluation (`get_identity_flags(..., transient=True)`) |
| Google GenAI Python SDK (`google-genai==1.75.0`) | https://github.com/googleapis/python-genai | Apache-2.0 | Structured Pydantic runtime calls to `gemini-3.8-flash` |
| FastAPI (`0.165.0`) & Pydantic (`2.14.4`) | https://github.com/fastapi/fastapi | MIT | Loopback backend REST API and strict domain validation |
| HTTPX (`0.29.0`) | https://github.com/encode/httpx | BSD-3-Clause | Flagsmith Management API v1 / v2 `__future__` client |
| Next.js (`15.5.29`) & React (`19.0.0`) | https://github.com/vercel/next.js | MIT | App Router UI and same-origin server API proxy |
| Tailwind CSS (`4.x`) | https://github.com/tailwindlabs/tailwindcss | MIT | Design-system styling tokens and responsive utilities |
| Lucide React (`0.475.0`) | https://github.com/lucide-icons/lucide | ISC | Accessible UI icons paired with text labels |
| Motion (`12.x`) | https://github.com/motiondivision/motion | MIT | Purposeful reduced-motion-safe witness drawer & timeline transitions |
| Playwright & `@axe-core/playwright` | https://github.com/microsoft/playwright | Apache-2.0 / MPL-2.0 | Automated live E2E, responsive, and WCAG AA accessibility verification |

## Design & architectural inspiration (no code copied)
- **21st.dev command palette patterns** — keyboard-driven `⌘K`/`Ctrl+K` quick navigation implemented from scratch.
- **React Bits animated list concept** — subtle sequential reveal on live activity timeline implemented with Motion (`useReducedMotion`).
- **Manus task lifecycle documentation** — stage-based live event timeline and risk-gated approval checkpoint pattern.

## AI model disclosure
- **Coding assistant**: Google Antigravity (Gemini 4 Neon) used during architecture review, implementation, and testing.
- **Runtime application LLM**: Google Gemini Developer API (`gemini-3.8-flash` via `google-genai`), restricted strictly to typed JSON schema proposals (zero shell, network, or Flagsmith write access). All eligibility, verification, and ranking decisions are computed deterministically by the backend and restricted fixture runner.
- **License**: Builder to confirm repository license (e.g., MIT) prior to public release.
