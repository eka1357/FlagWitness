# Design system | Evidence, not decoration

Direction: premium light-mode release review tool. Calm white/paper canvas, dark ink, restrained cobalt, meaningful status color, editorial hierarchy, precise data typography. No gradients, floating glass blobs, giant hero, gratuitous dashboard cards or animated backgrounds. Brand mark concept: two flag strokes forming a check/witness; use simple original SVG later, no asset supplied yet. Name not trademark-cleared.

## Tokens (CSS variables)
| Token | Hex | Usage |
|---|---|---|
| canvas | #F6F7FA | app background |
| surface | #FFFFFF | panels |
| ink | #142033 | primary |
| muted | #526176 | secondary |
| border | #D9E0E9 | separators; interactive boundaries use stronger border |
| control-border | #8795A8 | inputs |
| primary | #2454C5 | primary button, links |
| primary-hover | #1B419B | hover |
| focus | #2454C5 | 2px outline + 2px gap |
| success | #17653D | pass text |
| success-bg | #EAF7EF | pass tint |
| danger | #A12632 | fail text |
| danger-bg | #FDEEF0 | fail tint |
| warning | #805100 | unknown/warning text |
| warning-bg | #FFF3D8 | warning tint |

Text: Geist or system sans, mono Geist Mono or system mono; no third-party remote font requirement. 12 metadata, 14 controls/body dense, 16 regular, 20 section, 28 page headline; 1.45 line-height, tabular nums for counts. 4px base grid; 4/8/12/16/24/32/48 spacing. Radius 6 input, 10 panel, 12 dialogs. One subtle shadow for overlay only. 44px mobile touch targets; never rely on color alone. Verify WCAG AA contrast with actual rendered combinations (4.5:1 normal text, 3:1 large text and essential UI boundaries); table lines decorative only.

## Primary screen: Review workspace
Desktop ≥1280: 224px rail (project, new review, history, settings), flexible main panel, 340px evidence inspector only when open; at 768–1279 use collapsed nav and inspector sheet; under 768 one column and sheet navigation. Use max content widths ~1440, page margins 24 desktop/16 mobile. No body horizontal scroll at 360px; evidence table scrolls within region with caption and alternate stacked cards. Main path remains accessible without sidebar.

```
[ FlagWitness ] [ demo target / sandbox ] [ connection status ]
[ Review title + concise intent ]                [ New review ]
[ Baseline → Probe → Compare → Review → Verify ]  actual stage
[ Requested diff / scope ]
[ Result summary: tested / newly failing / unknown / intended exposure ]
[ Candidate comparison table ]     [ Witness inspector / source / replay ]
[ Activity: actual events, timestamps, expand details ]
[ Exact approved change / rollback plan ]         [ Review & approve ]
```

### Screens and components
- Start: scenario selection, synthetic badge, example intent, verified connection; show setup help when blocked. No exposed credentials or environment text entry for arbitrary writes.
- Investigation: stepper and real timeline (not fake progress bars); current activity and counts; failure witness drawer with copyable scrubbed test ID, expected/actual, flag chips and code location. Show raw source paths/short excerpts as inert text.
- Comparison: baseline/requested/candidates rows with pass/fail/unknown counts, intended exposure, changed identities, number of operations. Sort eligible first, mark evidence incomplete; no automatic winner if unsafe. One bar per cohort with labels and accessible table, denominators visible.
- Approval: explicit target, diff, evidence revision, state digest, rollback preview and coverage warning. Dialog requires confirm button specific to demo environment. No ambiguous toggle. Button unavailable with reason while stale/blocked.
- Applied: readback and validation evidence, explicit rollback review. History: recent runs, status and evidence timestamp, exports. Errors: action and request ID, never stack trace.

### Interaction rules
Focus enters dialogs, returns to trigger; Escape closes non-destructive overlays, not in-flight mutation. Visible keyboard focus, proper headings, semantic table, live region for milestones only, status icon+text, tooltips supplementary. Disabled actions show reason outside tooltip. Distinguish waiting, empty, partial, failed, offline, stale, applied, rolled-back. On reload restore run via API. Use localized dates with UTC export. Confirm destructive demo reset separately.

### Motion
CSS transition 120–180ms for hover/focus; optional Motion opacity/8px translation 180–240ms on evidence insertion and inspector transitions. Use `MotionConfig reducedMotion="user"` and `useReducedMotion` to eliminate movement when requested. No looping, parallax, animated counters, artificial delays or motion on every row. Progress must reflect backend events. Reserve animation for revealing new evidence, not for hiding latency. Use skeleton only for initial fetch; persistent progress for runs.

## References → action
- 21st.dev command-palette patterns: keyboard shortcuts, grouped actions and fuzzy search only if P0 done; use shadcn Command rather than importing a random registry component.
- React Bits animated list: inspiration for sequential evidence entries; implement tiny accessible Motion transition, no Pro dependency.
- Manus task lifecycle: event-based activity and explicit user action states; use timeline and approval checkpoint, not a copied UI.
- shadcn sidebar/sheet: responsive rail + mobile overlay and evidence inspector, consistent primitives. Motion docs: reduced motion as above. Links and access dates in `docs/REFERENCES.md`.
- Skiper, Watermelon, Unsection, Bklit, Toolfolio, Screensdesign and Realtime Colors are optional visual audit references; not individually audited here. Use only if they improve actual UI; no code copy without license review. GSAP, Lenis, Barba, Jitter not needed for product runtime; Jitter may be used for a simple video title card only if time permits. Native scrolling.

## Visual QA acceptance
Inspect at 1440×900, 1024×768, 390×844 and 360×800. All controls reachable via keyboard; no clipped dialogs or unexplained icons; axe critical/serious issues resolved on primary flow; manual contrast and reduced-motion check; real screenshot of each major state; no fake result data in working views. Loading and error screens included. Target Lighthouse accessibility ≥95 on local primary route; record actual result and limitations, not an invented score.
