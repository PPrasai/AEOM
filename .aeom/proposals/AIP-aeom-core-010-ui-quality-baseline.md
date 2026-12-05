---
artifact_id: AIP-aeom-core-010
artifact_type: aeom_improvement_proposal
project: aeom-core
version: 0.1.0
state: frozen
risk_tier: high
depends_on: ["AIP-aeom-core-007"]
supersedes: null
owners: ["Parikshit"]
open_questions_remaining: 0
---

# AEOM Improvement Proposal: A UI Quality Baseline Every UI Project Inherits

> **Status: applied 2026-12-05,** on the owner's explicit instruction: *"I approve the aeom changes, lets not go
> through a full proposal. smaller set for lightweight projets is fine. Yes, themes are required for every UI
> project unless explicitly told its not."* [E2]. Raised the same day, after PetCare PR #53, when the owner asked
> that the lessons on layout, usability, UX and transitions carry over to every project. Registered under the
> AIP-002 path, like AIP-005 to AIP-009.

## 1. Findings

1. **Knowledge only reaches a project after something has gone wrong.** The gotcha packs hold one line per build
   defect, so they cover only what has already gone wrong somewhere [E1: `knowledge/gotchas/README.md`].
   - Only the implementer and the code-quality reviewer read them, and only for the packs a project names in
     `build.json#stack_packs` [E1: `governance_rules.json` `code_quality_reviewer`].
   - Planning (Product Overview, Architecture, Specification) never reads them.
2. **Most of PetCare's late findings were general UI standards, not product defects.** Owner testing on a phone
   and the independent evaluator found them after the specs were frozen and the code was written. The same
   standards would apply to any UI project. [E1: DIS-petcare-018 items 5, 9–11, 15, 16, 21, 23, 25, 31;
   `REVIEW_F1/F3/G2/G3_FINDINGS.md`; `EVALUATION_DIS015_016.md` D-1 to D-4; owner phone review, 2026-12-05.]
   - Typed text is lost when the layout crosses a breakpoint.
   - Focus drops to `body` after a dialog or after the button that was clicked disappears.
   - A failed write shows nothing.
   - Old errors stay on screen after the state changes.
   - "1 symptoms".
   - A visible label is missing from the accessible name.
   - Tap targets are 18–36 px.
   - A decorative overhang is clipped.
   - New data shows only after a refresh.
   - Native dropdowns can't add a missing option.
   - There are no transitions.
   - The light theme is too bright.
3. **A frozen spec can contradict a general standard, and nothing at planning time catches it.** SPEC-petcare-003
   froze accessible names that fail WCAG 2.5.3. The build had to break the spec to meet AS-002 §6 (DIS-018 #31).
4. **The same lessons repeat across projects.** GymKhata needed the "every role, every device; render at 390 and
   1280 and look" rule [E2: owner memory 2026-12]. PetCare needed it again (DIS-petcare-004, -007, -014).
5. **Some standards are blind spots in common tools.** axe's `label-content-name-mismatch` rule is experimental,
   and it stayed silent on every PetCare page even when enabled [E1: D-1 fix report, 2026-12-05]. A baseline needs
   its own check recipes, not only a scanner.

## 2. Change

| # | Where | Change |
|---|---|---|
| 1 | `knowledge/baselines/ui-quality.md` (new) | The baseline (§3). Each item has an id (`UQ-nn`), a class (**Required** or **Offered**), a one-line rule, how it is checked, and its source. |
| 2 | `knowledge/baselines/README.md` (new) | What a baseline is, how it differs from a gotcha pack, who reads it and how it grows (rows 10–11). |
| 3 | `knowledge/recipes/` (new) | Short, stack-tagged check recipes that projects copy: label-in-name, hit-target size, no horizontal overflow and no clipping, focus return, a layout fingerprint with "replaced entries must be listed", reduced motion, state kept across a breakpoint, and a stale message after a state change. PetCare's `e2e/support/matrix.ts`, `pebble-layout`, `desktop-fit`, `phone-unchanged` and `labelInName` are the first sources. |
| 4 | `.aeom/project.json` and `scripts/init_project.py` | A new field `"ui": true \| false`, asked at init. Existing projects default to `true` if they have a web client. The baseline applies only when `ui` is true. |
| 5 | `templates/PRODUCT_OVERVIEW.md` and `playbooks/brainstorm.md` | Each **Offered** item (themes, picker with "+ Add new", motion, live refresh) is put to the owner as a question during Brainstorm Q&A. The answer is recorded as a PO constraint, either in or out with a reason. |
| 6 | `templates/ARCHITECTURE_SPEC.md` §5 and §6 | §5 must have a QA scenario for each **Required** item, or mark it `N/A: <reason>`. §6 gains "UI quality baseline: version applied; items opted out (reason each)". |
| 7 | `templates/SPECIFICATION.md` §1 and §2 | §1 carries the applicable UQ ids as ground rules. Each slice in §2 lists its screens and states, at the baseline widths and themes. Copy, meaning labels and messages, is checked against UQ-09 and UQ-18 before freeze. |
| 8 | `templates/ACCEPTANCE_SUITE.md` §2 and `playbooks/evaluate.md` step 3 | A fixed **baseline sweep** per capability: phone, tablet and desktop widths; every theme; rotate or resize mid-form; keyboard only; reduced motion; offline then sync; a forced write failure; look for stale messages; count focus losses. Each finding cites its UQ id. |
| 9 | `playbooks/review.md` and `governance_rules.json` `review_roles.ux` | When `ui` is true, the ux reviewer is **required** on `specification`, `acceptance_suite` and `implementation`. Today it is conditional in lightweight. It checks the artifact against the baseline, and a violated Required item is an Issue: "violates UQ-nn". The lightweight profile may run it in one pass with the quality reviewer. |
| 10 | `governance_rules.json` `baseline_governance` (new) | **Adding** a baseline line is medium tier: the harness proposes it with its sources and the owner approves it. **Rewording or removing** a line, or moving it between Required and Offered, is an AIP. |
| 11 | `CLAUDE.md` Periodic duties and `playbooks/discover.md` | **A harvest step after each milestone.** The harness reads the judgement calls the owner accepted, the review and evaluator findings, and the owner's own testing notes. It proposes new baseline lines or recipes, as a list for the owner to approve. Owner feedback counts as [E2] evidence. |
| 12 | `scripts/check_baseline_coverage.py` (new) | **A deterministic guard.** For a project with `ui: true`, every Required UQ id in the baseline version the project applies must appear in the Architecture Spec §5 table, as a scenario or as `N/A: <reason>`. It runs as a precursor of the Architecture Spec `all_reviews_approve` guard and in `build_session.py readiness`. |
| 13 | `harness/project_profiles.json` | **lightweight:** Required items are limited to layout, themes, accessibility and feedback (UQ-01 to UQ-06, UQ-08 to UQ-12, UQ-19 to UQ-21); everything else is Offered. **standard and full:** the whole baseline. |
| 14 | `tests/test_build_loop.py` | Checks: the coverage guard fails on a missing UQ id and passes on `N/A: <reason>`; a project with `ui: false` is skipped; an applied baseline version is pinned, so a later baseline change doesn't turn a frozen project red. |

## 3. The baseline (first version, `ui-quality` v1)

**Required** items become QA scenarios with a check. **Offered** items are product choices the owner makes at
planning.

### Layout
- **UQ-01 (Required).** Every screen and state is rendered and looked at, at 390 and 1280 px, plus a tablet
  width. Check: a screenshot set per slice, and a recorded look by the harness. Source: GymKhata any-device;
  DIS-petcare-004, -007.
- **UQ-02 (Required).** Nothing scrolls sideways and nothing is clipped, including decorative overhangs such as
  rings and badges. Check: an overflow and clip script at each width. Source: G3-03; DIS-018 #5.
- **UQ-03 (Required).** Desktop screens fit the locked sizes without wasted space. Check: a desktop-fit test.
  Source: DIS-petcare-007, -014.
- **UQ-04 (Required).** Rotating, resizing or crossing a breakpoint never closes a dialog or loses typed text.
  Check: an e2e test that resizes in the middle of a form. Source: evaluator D-3; owner, 2026-12-05.
- **UQ-05 (Required).** Existing screens are protected by a layout fingerprint. A change may only replace or add
  the entries it names. Check: fingerprint compare, plus a diff script. Source: DIS-018 #26–30.

### Themes
- **UQ-06 (Required).** Light and dark themes from the first slice, built from tokens, plus a "follow the device"
  mode. Text meets AA contrast in every theme. Check: axe contrast in each theme. Source: PetCare and GymKhata.
- **UQ-07 (Offered).** Tinted in-between themes, such as dawn (warm) and dusk (cool), and a time-of-day mode.
  Source: owner, 2026-12-05.

### Accessibility
- **UQ-08 (Required).** Hit targets are at least 44 px for touch and 32 px under a fine pointer. Check: a
  hit-target script. Source: F1-01, F3-03, G3-07.
- **UQ-09 (Required).** Each control's accessible name starts with its visible label. Check: the label-in-name
  recipe, since axe alone is not enough. Source: DIS-018 #31.
- **UQ-10 (Required).** When a dialog closes, focus returns to the control that opened it. When that control is
  gone, focus moves to a named nearby element, never `body`. Check: e2e and unit focus assertions. Source: G3-01,
  G3-09, F3-09, D-2.
- **UQ-11 (Required).** Status changes are announced through a polite live region that is always rendered. A
  user's own action is not announced back to them. Check: unit tests on the region. Source: F3-02, F3-05.
- **UQ-12 (Required).** axe finds no serious or critical violations at any width or in any theme. Check: an
  a11y matrix. Source: AS-petcare-002 §6.
- **UQ-13 (Required).** Reduced motion is honoured: things fade instead of sliding. Check: an e2e test with
  `prefers-reduced-motion`.

### Forms and pickers
- **UQ-14 (Offered).** **One shared, searchable picker:**
  - its options fit the context;
  - "+ Add new" opens the matching form on top of the current one, and nesting can go to any depth;
  - saving returns to the form below and fills in the new item;
  - Cancel creates nothing.

  Source: owner, 2026-12-05.
- **UQ-15 (Required).** A fixed list of four or fewer options uses segmented buttons, not a dropdown.
- **UQ-16 (Required).** **The client tolerates incomplete data:**
  - forms send only the fields they own;
  - unknown enum values render as "Other";
  - a missing text key never crashes the page.

  Check: unit tests. Source: DIS-018 #16, #21; CON-petcare-003 §4.
- **UQ-17 (Required).** Validation runs in the submit handler. The error sits beside the field, and focus moves
  to the first invalid field.
- **UQ-18 (Required).** Every counted text has a singular and a plural form. Check: an i18n check. Source:
  DIS-018 #15.

### Feedback
- **UQ-19 (Required).** Every failed write shows a message; nothing fails silently. Check: unit tests that force
  the failure. Source: G2-07, G3-09.
- **UQ-20 (Required).** Errors, notices and toasts clear when the state they describe changes. No stale toast
  covers new content. Check: e2e. Source: D-4.
- **UQ-21 (Required).** Loading, empty, error and offline states are visibly distinct. This is already in
  `evaluate.md`; the baseline only cross-references it.

### Motion
- **UQ-22 (Offered).** **Motion design:**
  - transitions between pages and tabs;
  - exit animations for removed elements;
  - swipe gestures that follow the finger and can be reversed mid-swipe;
  - no heavy animation library, within the bundle budget.

  Source: owner, 2026-12-05.

### Live data and the installed app
- **UQ-23 (Required).** **Fresh data without a refresh:**
  - a push that arrives while the app is open updates the visible data right away;
  - polling runs only while the page is visible;
  - a long client cache never hides fresh data when a screen is opened again.

  Source: owner, 2026-12-05; DIS-018 #6.
- **UQ-24 (Required when the app installs as a PWA).** **The installed app behaves like an app:**
  - an update prompt instead of a silent switch;
  - no long-press browser menu on buttons, rows and pictures, but kept in text fields and on values people copy;
  - the update path can be tested.

  Source: DIS-015 F1; DIS-018 #2; owner, 2026-12-05.
- **UQ-25 (Required when offline-first).** Offline edits sync with no false conflicts. A reference never reaches
  the server before the record it names. Source: DIS-018 #12, #18, #19; `offline-sync` pack.

## 4. Rollout

1. The owner approves this AIP, and the harness applies rows 1–14 in one change. The harness self-test must stay
   green.
2. Baseline v1 applies to every **new** planning cycle.
3. **Existing projects adopt it at their next planning cycle.** The harness lists the Required items the
   project's frozen architecture doesn't cover yet. The owner then picks, per item, either "adopt" (a change
   request) or "N/A: reason".
4. **PetCare's next plan is the first user.** That is PR 1 of the 2026-12-05 follow-up plan. Its bugs map
   directly to UQ-04, UQ-18 and UQ-23–24; the picker is UQ-14, the themes UQ-07 and motion UQ-22.

## 5. Risks and costs

- **Planning gets longer and the test matrix grows for UI projects.** Each theme and width multiplies the
  screenshot and axe runs. Mitigations: profiles trim the Required list, and checks run on changed states first,
  with the full matrix before a PR [A: not yet measured].
- **The baseline can turn into a wish list.** That is why Offered items are owner choices, and only Required
  items with a named check become gates.
- **Stack-specific recipes may age.** The recipes are tagged by stack, and the harvest step (row 11) updates
  them.

## 6. Owner decisions (2026-12-05) [E2]

1. **Adding a baseline line needs only the owner's approval, not an AIP** (row 10 as proposed).
2. **The lightweight Required subset in row 13 is accepted,** with UQ-06 added (decision 3).
3. **UQ-06 (themes) is Required for every UI project,** unless the owner explicitly decides otherwise.
   `check_baseline_coverage.py` accepts `UQ-06 N/A` only with a reason that names the owner, and UQ-06 is in the
   lightweight subset.

## 7. Validation

- **Self-test:** `python aeom/tests/test_build_loop.py` passes **88/88** [E1, 2026-12-05]. That is the 76 prior
  checks unchanged, plus 12 new ones covering:
  - the readable baseline matches the JSON;
  - SKIP for a project that predates the baseline, and for `ui: false`;
  - an empty §5 fails;
  - traits gate UQ-24 and UQ-25;
  - UQ-06 N/A needs the owner;
  - full coverage passes;
  - the lightweight subset;
  - version pinning;
  - `check_transition` refuses an uncovered Architecture Spec and accepts a covered one;
  - `init_project` records `ui`.
- **Existing projects are unaffected.** `check_baseline_coverage.py --project petcare` reports SKIP (not adopted
  yet) [E1].

**Files changed:**

| Kind | Files |
|---|---|
| New | `knowledge/baselines/{README.md, ui-quality.json, ui-quality.md}`, `knowledge/recipes/{README.md, ui-checks-playwright.md}`, `scripts/check_baseline_coverage.py` |
| Edited | `scripts/{check_transition.py, build_session.py, init_project.py}`, `templates/{ARCHITECTURE_SPEC.md, PRODUCT_OVERVIEW.md, SPECIFICATION.md, ACCEPTANCE_SUITE.md}`, `playbooks/{brainstorm.md, review.md, evaluate.md, discover.md}`, `harness/{governance_rules.json, project_profiles.json}`, `CLAUDE.md`, `skills/start-project/SKILL.md`, `knowledge/gotchas/README.md`, `tests/test_build_loop.py` |

## 8. Review Log

| Date | Reviewer | Verdict | Notes |
|---|---|---|---|
| 2026-12-05 | Harness | drafted | From PetCare PR #53, DIS-petcare-018 and the owner's phone review |
| 2026-12-05 | Parikshit (owner) | approve | Approved and applied without a separate full proposal round; decisions in §6 |
