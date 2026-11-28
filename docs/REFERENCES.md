# Research references | checked 26 Nov 2026

Official event sources (primary):
- [Overview](https://www.wemakedevs.org/hackathons/flagsmith) — Track 02 requirements, single track focus.
- [Rules](https://www.wemakedevs.org/hackathons/flagsmith/rules) — deadline 20:00 IST Nov 29, public repo/README/demo, AI assistants allowed, no plagiarism.
- [Schedule](https://www.wemakedevs.org/hackathons/flagsmith/schedule) — submission timing.
- [Organizer judging guide](https://www.wemakedevs.org/blogs/how-to-win-toggle-wars) — meaningful sponsor use, working small demo, secret hygiene and video quality.

Integration sources:
- [CLI reference](https://flagsmith.github.io/flagsmith-cli/) and [repo](https://github.com/Flagsmith/flagsmith-cli) — management commands, evaluation, JSON output; verify version/help before writing adapter.
- [Evaluate](https://flagsmith.github.io/flagsmith-cli/evaluate/) — identity/trait evaluation, supports checking actual resolutions.
- [Clone](https://flagsmith.github.io/flagsmith-cli/environment/clone/) — documented clone; parity check still needed; plan availability not verified.
- [API overview](https://docs.flagsmith.com/integrating-with-flagsmith/flagsmith-api-overview) — SDK and management API separation.
- [Segments](https://docs.flagsmith.com/flagsmith-concepts/segments) — trait targeting and environment overrides; no project-wide mutations during runs.
- [Quick start](https://docs.flagsmith.com/getting-started/quick-start) — real flag SDK wiring.
- [Antigravity rules](https://antigravity.google/docs/rules/) and [prompting](https://antigravity.google/docs/learn/prompting) — root AGENTS.md supported, use one authoritative instruction file.
- [Gemini API docs](https://ai.google.dev/gemini-api/docs/get-started) — independent runtime setup; verify model and quota.

UI research and applied decisions:
- [21st command palette](https://21st.dev/%40sarmaasis/components/command-palette) — grouped keyboard-driven navigation, optional P1; no source copied.
- [React Bits free component catalog](https://reactbits.dev/get-started/index) — animated list concept applied to evidence feed; implement minimal own transition.
- [Motion accessibility](https://motion.dev/docs/react-accessibility), [useReducedMotion](https://motion.dev/docs/react-use-reduced-motion) — respect OS preferences and use short purposeful transitions.
- [shadcn sidebar](https://ui.shadcn.com/docs/components/radix/sidebar), [sheet](https://ui.shadcn.com/docs/components/radix/sheet) — responsive workspace nav and inspector.
- [Manus task lifecycle](https://open.manus.im/docs/v2/task-lifecycle) — event timeline and user-input checkpoint pattern; inspiration from lifecycle docs, not visual inspection of product.

User-supplied additional references, not individually audited: skiper-ui.com, ui.watermelon.sh, unsection.com, gsap.com, lenis.dev, barba.js.org, jitter.video, bklit.com, toolfolio.com, screensdesign.com, realtimecolors.com. No dependency or copied assets from these. Revisit only when specific UX problem warrants it.

Prior winning-project inspiration: evidence-driven verification and release guardrails (Stale, Earned Autonomy, Gatekeeper discussed in project selection). No source copied. Verify and attribute original links before claiming specific comparisons in public submission. Current research verified documentation, not a running environment, plan entitlement, package compatibility or trademark availability. M0 validates actual integration.
