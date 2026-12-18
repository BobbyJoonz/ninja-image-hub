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


## Round 2 — fixes after the user's close-up screenshot

The user circled the heading period in a zoomed screenshot: a tall beige bar with a tiny
orange square sat over the word "OVERVIEW". Root cause: the page heading markup reused
`<span class="dot">.</span>` while the shared `.dot` utility from `features.css` draws a
7px grey status bullet (`background: var(--muted)` / 163,150,132), so `h1 .dot { color:
var(--accent) }` only coloured the text while the background circle stretched to the
58px heading line-box. The same bug affected all eight page titles.

**Fixed:**
- Headings now use `<span class="title-dot">.</span>`; `darkroom.css` styles
  `body h1 .title-dot` as an ordinary inline period in safelight with `background:
  transparent`, explicit `width/height: auto`, `border-radius: 0`. Verified in a live
  Chrome crop: the period is a crisp vermilion square (as Big Shoulders draws it), 14px
  wide, no beige shape. Regression tests: `tests/frontend.test.mjs` asserts no
  `class="dot"` inside any `<h1>`, presence of `title-dot`, and the CSS reset.
- Same pass, from reading the 32 recaptured screenshots with vision:
  - Studio's `#latestPreview` kept `.preview-empty` centring/min-height after a result
    arrived, leaving a tall empty box and a 360px-tall portrait crop. `latest_view.js`
    toggles `.has-result`; CSS turns it into a normal block and the proof image is a
    4:3 frame that shows the whole image.
  - Drawer previews now show whole 4:3 frames instead of 150px avatar-style 1:1 crops.
  - Mobile Jobs cards were still navy (`#0b1829` from a `max-width:520px` rule with
    `!important`); now panel warm with a hairline border. All eight bottom-nav items fit
    at 390px (labels 11px, no hidden Settings/Gallery).
  - Gallery wall labels no longer shout in condensed uppercase: they use Public Sans
    13px/600, 3-line clamp; kicker is sentence case.
  - Help dialog: shortcut keys sit above their descriptions; long doc paths wrap as
    stacked code labels instead of breaking mid-word.
  - Leftover old-palette surfaces removed from notice info borders, `#latestPreview`,
    toggle rows, file drop, period switch, outcome dots, legend, chart foot, state chips,
    dispatch bar, rounded icons, table cell borders, drawer images and settings rows.
    A DOM audit for the old blue/lime RGB values across all 8 views now only finds
    intentional new-token values; an explicit blue-background scan is clean except the
    accent/hip hues.
  - Title dot fix verified by pixel crop; screenshots recaptured; opaque labels and
    overlay colours re-measured (aa/overlap/axe all re-run).
  - The favicon was still the pre-Darkroom navy tile with a lime mask
    (`#0b1523`/`#b9f85c`); `scripts/build_icons.py` and `frontend/icons/favicon.svg`
    now use the warm tile `#0d0c0b` with the safelight stroke `#ff5d3d` (rx 6), matching
    the app. `build_icons.py --check` stays green.
  - README refreshed for this state: Screens now shows the 32-shot Night Darkroom
    gallery instead of the old navy screenshots; architecture/scripts/docs tables add
    plan policy, selftest, audit_integrity, seed_demo, UX_DIRECTION; verification lists
    the 26 node tests, interface QA (shoot/matrix/browser smoke) and the v0.19–0.20
    plan-policy tests; the plan limitation reflects the 24 h TTL and Settings-confirmed
    Free rule.

**Method note:** round 2 was the first pass where screenshots were opened and read
directly (vision-capable review of the recaptured PNGs), so the "no human/vision critic"
limitation from round 1 is now partly lifted for this round; scores in the table above
are not rewritten, the fixes are recorded here.


## Round 3 — dialogs, login/live pages and repo screenshot cleanup

Screenshots were opened and read again (vision review) after the README refresh:

- **Dialog fixes found from the screenshots:** the Add-account dialog still had a navy
  `#0a1728` "Existing accounts" block and truncated account names (`.existing-name`
  ellipsis); the Account-details dialog was 486px wide and wrapped e-mails mid-word; the
  Resolve dialog still used navy radio rows and uppercase labels; the Logs dialog rendered
  an empty blue input-like bar. All four are now warm hairline surfaces with readable
  rows: Add-account dialog is 680px with wrapping names and chips; Account-details is 860px
  with a right-aligned wrapping column; Resolve choices are panel rows with a vermilion
  selected state and sentence-case labels; Logs is a mono logbook `pre` (demo fixture
  lines were written to the stopped Campaign account's `worker.log` only for the shot).
- **Standalone pages:** `/accounts/<id>/login` and `/accounts/<id>/live` had their own
  inline CSS in the legacy navy/lime palette with `system-ui`. Both were migrated to the
  Night Darkroom tokens and self-hosted fonts (Big Shoulders headings, Public Sans body,
  IBM Plex Mono badges/state, warm panel, vermilion primary, 3–5px radii). Covered by
  `tests/test_ux_backend.py::test_login_and_live_pages_use_night_darkroom_palette`.
- **New gallery set:** 7 dialog/login screenshots added (`dialogs-add-account`,
  `dialogs-account-details`, `dialogs-login`, `dialogs-login-auto`, `dialogs-resolve`,
  `dialogs-logs`, `dialogs-preset`), linked from UX_GALLERY and a new README row. The old
  navy root screenshots that no longer had references were deleted; the stream-dependent
  shots (`login-interaction`, `login-remote`, `live-view`, `live-typing`) were removed
  from LOGIN_FA (the pages themselves are restyled and the guide stays textual for those
  steps) because they cannot be captured against the fake gateway without faking a
  ChatGPT session. `account-details`, `accounts-add`, `overview`, `overview-mobile`,
  `accounts`, `studio`, `gallery`, `operations` were removed as unreferenced.
- **Still not captured:** real CDP live-view frames and remote-login interaction rings;
  these need a signed-in worker and stay documented as a limitation.


## Round 4 — Persian RTL layout and the phone More sheet / CTA

**Implemented and reviewed from screenshots (vision pass):**

- Persian locale is now a real RTL layout, not just Persian digits (`locale.js` →
  `dir="rtl"`, `preferences.js` applies it, `darkroom.css` mirrors). Screenshots opened:
  the RTL Overview and Jobs look like a mirrored product, not a flipped English page.
  Fixes found while reading the RTL screenshots:
  - Mixed English sentences reordered leading/trailing digits and periods
    ("account blocked ... 1", ".The bench ..."). Added `unicode-bidi: plaintext` for prose
    and tables, `<bdi>` isolation for contact-sheet/activity metadata, and explicit block
    bidi for `.alert-text` children (flex items do not inherit plaintext).
  - Persian digits in bench counters/time columns were invisible in the mono fetch: the
    mono stack had no Vazirmatn fallback. `--font-mono` now falls back to Vazirmatn.
  - The Jobs prompt was clipped from the wrong side; plaintext + right alignment fixed it,
    and queue-reason periods are correct.
  - Frame corners (number/mark), alert borders, sidebar edge/nav marker, table alignment,
    drawer edge, toast and CTA are mirrored. Charts keep LTR time direction.
- **Mobile:** the bottom bar is 6 items (Overview, Accounts, Studio, Jobs, Gallery, More);
  More opens a native `<dialog>` bottom sheet with Analytics, Operations, Settings and
  bench tools. A floating "Open Studio" CTA appears on every mobile view except Studio.
  The sheet closes in the capture phase before navigation, so View Transitions never run
  with the sheet in the top layer (an uncaught "Transition was aborted" appeared when the
  sheet was closed after `switchView`).
- **Standalone Login/Live pages** restyled earlier are verified in a live capture; the
  stream-dependent screenshots remain intentionally absent.
- **Tests:** node 27 (includes `layoutDir` + static contract), static UI test for RTL/mobile
  markup/CSS, and browser smoke checks for `dir=rtl` + mirrored borders/table, 6-item nav,
  More sheet navigation/aria-current, and CTA show/hide. shoot scan 0 FAIL; matrix 0 FAIL
  after letting activity metadata wrap at 320/l10n (it was the only clipped text).
  Full pytest/pytest-count evidence is recorded in the release commit; remaining limits:
  UI labels stay English, no manual screen-reader pass, Firefox/WebKit engines absent.


Final evidence for this round: `python -m pytest -q --cov=hub --cov-fail-under=83` → **497
passed, 2 skipped**, coverage **87.03%**; `node --test tests/frontend.test.mjs` → **27
passed**; targeted static UI/parity/page-palette contracts → **16 passed**; `shoot.mjs
--app` → **0 FAIL** at 390/1440; `matrix.mjs` → **0 FAIL** in every installed pass
(windows-125/150, windows-hc, linux, mac, android, reflow-320, motion, l10n, l10n-phone;
Firefox/Safari skipped — engines not installed); `browser_smoke.mjs` → **OK** (8 views,
RTL, More sheet + CTA, contact sheet + signature, axe 0, overlap audit 0, zero exceptions).
