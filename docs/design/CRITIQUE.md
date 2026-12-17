# CRITIQUE — Night Darkroom redesign

**Honest constraint:** this session runs a text-only model. No vision-capable
critic was available to open the PNGs, so this is a self-critique grounded in
the rendered DOM, `shoot.mjs` scan, `matrix.mjs`, axe-core, the overlap audit
and measured geometry/contrast — not in looking at the screenshots. Scores are
deliberately conservative where pixels cannot be verified.

## Round 1 (first complete darkroom pass, before fixes)

Scan on preview: 5 FAILs — 320/390 sideways scroll (topbar + two mobile navs),
10.5px onboarding buttons, clipped "Overview" crumb and long "detected:
wrong-account@example.test", "Add account" running off the phone. Matrix: 10
FAILs — activity prompts overflowing at 320/l10n, account facts overlapping at
320, localized H1 clipped in the crumb, High Contrast controls losing shape
("Reset demo", "Adjust capacity", activity rows, "Manage accounts", toast
close). Axe: 0 serious/critical after the initial round (all icons/buttons named;
contrast tokens measured AA).

**Fixed before scoring:** mobile topbar/nav layout, closed account menus no
longer leave focusable buttons, activity rows truncate, account facts collapse
to one column under 520px, localized H1 wraps, text-only buttons and toast close
got transparent borders for forced-colors, onboarding buttons 12px.

## Scores after fixes

| # | Line | Score | Evidence |
|---|---|---|---|
| 1 | Concept on the page | 4 | Warm ink ground, film-strip queue, contact sheet of real frames and stamped proof marks appear together on Overview; a screenshot without the logo still says "image darkroom bench". (Not 5: the sidebar itself is a conventional app shell.) |
| 2 | Not the category average | 4 | No navy/lime dev palette, no KPI row, no hero; images are the first-screen evidence; condensed display face and film-strip queue are specific to this product. |
| 3 | Not a slop face | 4 | Shares at most one tell per face (dark app shell); no gradients/glows/orbs/dot-grid in the darkroom layer (asserted in unit test + scan); no default-reach fonts; scan's uppercase-label and em-dash counts remain warns (see below). |
| 4 | First screen | 4 | Title, bench sentence, alerts, contact sheet with a real frame, queue strip and primary "Open Studio" fit the 1440×900 fold; phone fold shows title, bench line, alert, frame, CTA. Verified by layout metrics, not by eye. |
| 5 | Typography | 4 | Three voices with reasons (condensed display, Public Sans UI, Plex Mono data) + Vazirmatn fallback; 14-step scale is still more than the 6–9 ideal (warn). |
| 6 | Colour | 4 | Named warm darkroom palette; one safelight accent; three status hue families; all measured pairs pass AA (primary ≥7:1), high-contrast tokens measured; axe contrast 0. |
| 7 | Richness | 4 | The product's own frames are the art direction: contact sheet, film-strip queue, proof panel, gallery, drawer, before/after compare. Demo images are clearly labelled synthetic. |
| 8 | Structure and rhythm | 4 | Overview reads bench line → alerts → frames → queue → waiting/bench log → onboarding → account health; hairline sections replace nested cards; gallery/drawer/Studio use photo frames. |
| 9 | Craft | 3 | Fixed overlaps/clipping/focus in scanning + overlap audit; but glyph rendering and optical alignment on real Windows ClearType and the finer spacing rhythm are unverified by eye. |
| 10 | Responsive | 4 | 1440/390 layout checks and 320 reflow matrix clean; phone triage layout (bottom nav, single-column sheet, job cards, full-width drawer). 768 tablet is not explicitly shot. |
| 11 | Everyone's computer | 4 | Matrix windows-125/150, high contrast, linux, mac, android, reflow-320, motion, l10n clean; Firefox/Safari skipped (engines not installed). |
| 12 | Signature | 3 | "Develop onto the contact sheet": frame slides in, proof mark stamps, driven by a real diff of completed IDs; verified by injected job + computed animation. Simple compared with a portfolio-grade kinetic piece, and the animation itself was not watched frame by frame. |
| 13 | The screenshot test | 3 | Contact sheet + vermilion marks + condensed type would likely make a designer pause; cannot confirm from pixels. |

**Stop rule:** not formally met (lines 9, 12, 13 below 4 because visual
verification is missing). No further round was possible without vision review;
the remaining asks are listed below.

## Warnings from `shoot.mjs` (answered, not ignored)

- **58 elements at ~11px / 14 sizes**: dense operator metadata (frame numbers,
  logs, tags) deliberately sits at 11.5–12px; display steps are fluid. Raising
  every micro label to 12px would collapse the display/body contrast and push
  the jobs table out of the fold. Accepted as a warn; the floor is never below 11px.
- **10 em dashes in visible copy**: most come from the preview demo's sample
  strings and backend queue messages (e.g. "Account is not confirmed —"); these
  are data, not authored headings. Auth/hero marketing copy was removed.
- **Boxes nested inside boxes x6**: remaining nesting is interactive grouping
  (queued film-strip cards in the rail, steps in onboarding) on a hairline
  surface rather than decorative cards; accepted.
- **Uppercase labels (18)**: reduced to nav, status tags, table headers, form
  labels and display headings; modal tags/drawer kickers remain the film-rebate
  voice.

## Things fixed after the last scan, not rescored

- Removed a duplicated overview fragment created during the HTML rewrite
  (duplicate ids) and verified `index.html` has a single `#queueRail`,
  `#contactSheet`, `#statAccounts`, etc.
- Fixed smoke assertions that relied on `innerText` case (CSS uppercase tags) by
  comparing case-insensitively; added contact-sheet load and signature checks.
- Removed another in-progress session's unrelated notices UI from the design
  worktree; the redesign ships without it.

## Declined asks (self)

- Adding a light theme: out of scope and would double the surface audit; dark is
  a deliberate choice for judging images.
- Replacing the sidebar with a top tab bar: the bench shell survived from the
  working app (the keep contract), and a topbar would push the contact sheet
  below the fold on 1280×610 Windows laptops.
- Turning every status tag into a pill or chip: film-rebate rectangular tags are
  part of the direction; rounded pills are limited to preset chips/tabs.
