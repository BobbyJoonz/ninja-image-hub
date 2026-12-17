# DIRECTION — Ninja Image Hub: Night Darkroom / Contact Sheet

Self-authored brief (the user said "use superpowers / make everything much more
attractive"; no paid image generation credits were used).

## Brief

- **What:** a private, self-hosted image-production bench: isolated browser
  sessions, a queue that explains itself, Quality Loop review, and originals on
  disk. It is a tool used for hours, not a marketing site.
- **Who / daily job:** one operator running a small fleet of accounts. Open it
  to see what is developing, what is blocked, and what just came off the line;
  then expose the next frame or reconcile an unknown outcome.
- **Feeling:** a photographer's darkroom at night — safelight, contact sheet,
  grease-pencil marks, warm ink instead of cool dashboard navy. Three references
  from outside the web: a contact sheet on a light box; a film rebate's edge
  printing; a darkroom safelight.
- **Exists:** Ninja Image Hub v0.18.2 (FastAPI + native ES modules, 8 views,
  command palette, job drawer, Quality Loop, tour, preferences, axe-tested).
- **Imagery:** the product's own outputs are the only imagery; no stock, no
  placeholder art, no generated illustration in the UI. Screenshots use a
  fake-gateway demo with synthetic fixtures.

## Current (before)

- Cool navy ground with lime signal accent, DM Sans / Space Grotesk (both on
  the "default reach" list), numbered mono eyebrows on every view, a
  marketing-style hero ("Production desk. Every job accounted for.") with a
  radial glow + dot-grid, a four-card KPI row, rounded-gradient panels, and
  no image presence on the first screen. It read as a well-made generic dev
  dashboard, and the overview's most important thing — the frames — was absent.

## Three concepts (rendered on the real first screen)

| # | Concept | Ground / source | Type | Accent | Richness | Shell | Scan result |
|---|---|---|---|---|---|---|---|
| A | **Night darkroom / contact sheet** | warm ink `#0d0c0b`, darkroom objects | Big Shoulders Display + Public Sans + IBM Plex Mono | safelight vermilion `#ff5d3d` | real outputs as contact-sheet frames + film-strip queue | sidebar bench | 0 FAIL (after fixes) |
| B | Lightbox / archival print | cool light `#eceeef`, light table | Georgia serif display + Public Sans | cobalt `#2446c8` | large proof prints | topbar | 0 FAIL, 1 warn (feature cards) |
| C | Colour field / studio wall | saturated ultramarine `#152a8f` | Big Shoulders + Plex Mono | acid yellow `#f2e55c` | poster wall | top pills | 0 FAIL |

Explorations live in [explore/](explore/) (`a.html`, `b.html`, `c.html`); each
was rendered at 390 and 1440 with the web-designer `shoot.mjs --app` scan.

**Why A won:** the daily job is reviewing images and queue state, so the
product's outputs should be the loudest thing on the first screen; a dark warm
ground is right for judging image colour all day and matches the darkroom
metaphor; the safelight accent gives one unambiguous "needs you / act now" job;
the film-strip queue and stamped proof marks are born from the concept, not
decoration. **B lost** because a bright serif proof wall reads as an editorial
site and drifts toward the Paper Edition slop face, and a light ground glares
next to photos judged for colour. **C lost** because ultramarine poster blocks
are memorable in a screenshot but tiring for an operator and give the queue and
table less room.

## Look row / history

`app | object | dark | condensed | red | photo | sidebar` — `history.mjs check`
reports: "Clear: differs from every earlier look on at least 4 columns".

## Refused defaults (deliberate; do not ask for them back)

- Cool navy + lime "crypto/dev" palette and 2023 launch-page tells: radial
  glows, blurred orbs, dot-grid backdrops, gradient text, glass blur.
- The shadcn dashboard: KPI card row, mono eyebrows on every section, numbered
  section labels, default reach fonts (DM Sans, Space Grotesk), pill-everything.
- Paper Edition: warm paper, serif headline with one italic word in green,
  bento grid of rounded cards.
- No stock/placeholder imagery; the product's frames are the art direction.
- No generated illustrations, no emoji icons; icons stay in the bundled Lucide
  sprite.

## Tokens

| Token | Value | Source |
|---|---|---|
| `--ground` | `#0d0c0b` | warm near-black of an unlit darkroom |
| `--panel` / `--panel2` | `#151311` / `#1c1815` | raised darkroom surfaces (lighter = higher) |
| `--nav` | `#0b0a09` | deeper bench edge |
| `--line` / `--line-strong` | `#2c2620` / `#4a3f35` | film rebate hairlines |
| `--txt` / `--sub` / `--muted` | `#f4eee4` / `#cbbdab` / `#a39684` | paper-white ink, warm secondary, warm muted (all ≥ 4.5:1 on panel/ground) |
| `--accent` / `--accent-ink` | `#ff5d3d` / `#1b0905` | the one safelight: primary action, active nav edge, "needs you", quality mark, proof stamp |
| `--good` | `#a9d8ad` | positive state (completed, verified, connected) |
| `--warning` | `#f0b45e` | attention state (queued, cooldown, partial) |
| `--coral` | `#ff7e63` | critical/blocked state (failed, unknown, identity blocked) |
| high contrast | ground `#050403`, line `#5a4c3f`, ink `#fff` | manual or `prefers-contrast: more` |

Hue families in use: vermilion (accent + critical), amber (attention), sage
(positive) — three, plus warm neutrals. Info uses ink/neutral, never a fourth
hue. Status is always a word + a mark, never hue alone. Every pair was measured
in `tests/frontend.test.mjs` (WCAG AA, primary text ≥ 7:1).

## Type

- **Big Shoulders Display** for headings, brand, queue count, big numbers —
  condensed film-canister/signage voice; fits "edge printing" on a contact
  sheet and gives the app a recognisable silhouette.
- **Public Sans** for UI and body — a precise neo-grotesque with open numerals
  for dense operator tables; 13–14px body, 12px metadata floor.
- **IBM Plex Mono** for IDs, timestamps, queue codes, frame numbers, status
  tags and count badges — the darkroom logbook / edge print.
- **Vazirmatn** remains the Persian/Arabic script fallback in every stack; prompts
  and names keep `dir="auto"`.
- Scale: 58 / 42 / 26 / 19 / 15 / 13.5 / 12.5 / 12 / 11.5 (display steps fluid,
  text fixed). Replaces the previous 15-size sprawl as far as the packed UI allows.

## Layout / grammar

Sidebar bench (kept from the working app, restyled) → top context bar → full
width 1480px bench. Overview is not a hero + KPI row anymore: title, one quiet
bench line (`3 accounts · 3 completed · 1 active · 7 jobs · 3 waiting · 1 need
you`), ops strip, alerts, **Recent frames contact sheet**, **queue film strip**,
then onboarding / waiting-and-why / bench log, account health, notices. No
boxes-in-boxes: sections are separated by hairlines and space; photos sit in
square-cornered frames (2–3px), controls in 4–5px, dialogs in 8–10px.

The phone is a designed triage companion: bottom navigation, single-column
contact sheet, job cards instead of a table, full-width drawer; contact sheet
frames remain large and tappable.

## Richness

The only pictures are the operator's own frames. The contact sheet is the first
screen's evidence: newest five completed jobs as image frames (first one larger),
frame numbers, a pass/quality mark, prompt, account, relative time. Large
originals stay in Gallery, the job drawer and Studio's proof panel. Queue jobs
are frames on a film strip with their dispatcher reason.

## Signature — "developing onto the contact sheet"

Trigger: a job completes and the next refresh/SSE revision renders the sheet.
Frames: (1) the new frame slides up 12px and scales from 0.985 while fading in
(500ms, `cubic-bezier(.2,.8,.2,1)`); (2) its proof mark (vermilion `Q 8.3` or
sage `OK`) stamps in with a 1.35→1 scale and -2° rotation (380ms, 160ms delay).
Nothing else moves on an unchanged page. Reduced motion (OS or in-app): both
animations are off and the frame appears complete. The first render is static
so reloads, screenshots and crawlers never see a hidden frame. Verified in
`tests/browser_smoke.mjs` (injects a completed job, checks `.frame.is-new` and
the computed `frame-develop` / `mark-stamp` animations); the `frame.is-new`
class is driven by a pure diff of observed frame IDs.

## Voice

Plain operator language, no marketing verbs. "The bench: what is developing,
what is blocked, and what just came off the line." "Nothing waiting. New jobs
line up here with the dispatcher's reason." "No frames yet." "Setup complete.
The bench is ready." "Open the darkroom." Em dashes reduced in visible chrome;
sentence case for labels where uppercase was decorative; uppercase kept for
display headings, nav and status tags (the film rebate voice).

## Content / keep inventory

Kept (contract for the redesign): all 8 views; sidebar nav + counts, live badge,
palette trigger, Help, Add account; overview alerts, ops strip, queue rail and
explainer, activity/bench log, onboarding checklist, account health, notices;
Studio generator from A→Z (account picker + hint, presets, prompt coach, aspect
ratio, N, preference, Quality Loop, guaranteed text, independent turn,
references with optimize toggle, generate bar, result grid, quality card,
before/after compare, actions); Jobs toolbar/filters/search/table/status
reasons/resolve/cancel/delete/details; Accounts cards/actions/menus/details/
login; Gallery grid/lightbox/ZIP/reference; Analytics window/metrics/chart/
outcomes/tables/incidents; Operations dispatch/control/capacity/audit; Settings
runtime/gateway/agent/preferences; command palette, Help, tour, onboarding,
job drawer, login/add/edit/details/resolve/logs dialogs; skip link, favicon,
toasts, skeletons, empty states, axe/overlap/layout guarantees.

Refused: removing any operational fact or action; hiding content behind
entrance animations; replacing real frames with illustrations.

## Verification

- `shoot.mjs --app --full` on the built preview: **0 FAIL** at 390 and 1440
  (warns: 11px metadata count, 10 em dashes in demo copy, nested boxes x6,
  14 text sizes — answered in CRITIQUE.md).
- `matrix.mjs`: windows-125, windows-150, windows-hc, linux, mac, android,
  reflow-320, motion and both l10n passes: **0 FAIL** (Firefox/Safari not
  installed on this machine; see CRITIQUE.md).
- `node --test`: 25 passed (tokens/contrast, tour targets, onboarding, palette,
  locale, renderLatest, …).
- Browser smoke (real Chrome, seeded fake gateway): 8 views, SSE, palette,
  use-as-reference, presets, drawer, compare, lightbox, onboarding, tour,
  preferences, **contact sheet**, **develop signature**, **axe 0**, **overlap
  audit 0**, 1440/390 layout, zero exceptions.
- `pytest -q`: full suite on the clean tree (see commit evidence).

## Limitations

- No human/critic with vision was available in this session; captions/scores in
  CRITIQUE.md are an honest self-review backed by scans, matrix, axe and DOM
  geometry, not by opening the PNGs. Glyph rasterisation on real Windows
  ClearType, real devices and screen readers remain unverified.
- Firefox and WebKit engines are not installed, so those matrix passes were skipped.
- The Persian UI remains English labels with Persian numbers/dates; Vazirmatn is
  a fallback, not a full RTL layout.
