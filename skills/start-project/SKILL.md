---
name: start-project
description: >-
  Takes a project from a vision or overview document all the way to a finished,
  buildable plan — autonomously and with no manual steps. Use whenever the user
  wants to start, plan, or spec a new project: "/start-project", "start a
  project", "plan this out", "take this doc to a buildable plan", or pointing at
  a folder (or pasting a vision/overview) and asking to get it ready to build. It
  runs the AEOM harness itself: classifies the input, scaffolds the project,
  ingests the document, and drives Product Overview, Feasibility, Architecture,
  Contracts, and Implementation Strategy to frozen — running every script for the
  user (they never touch a terminal) and pausing at no gate. It ends by
  presenting one plan and stopping. It never writes product code; building is the
  separate, user-initiated /start-implementation. Works from the aeom-projects
  root against any target folder.
---

# /start-project — vision to buildable plan

Give me a **target location** and a **vision or overview document** and I take it
to a complete, buildable plan on my own. I run every tool myself — you never open
a terminal or run a script. I plan the whole thing without stopping for
approvals, then present one plan and stop. I do **not** build; that is
`/start-implementation`, which you launch when the plan looks right.

## Inputs (accept either form)

- **A folder that already contains the doc** — e.g. "/start-project on
  D:\\aeom projects\\gov-graph" where a vision/overview file already sits.
- **A root folder plus pasted content** — e.g. "/start-project on
  D:\\aeom projects\\ with this document: <pasted text>". In this case, derive a
  short slug from the document's product/title, create `<root>/<slug>/`, and save
  the pasted text there as `PROJECT-INPUT.md` before doing anything else. If the
  title is ambiguous, pick a sensible slug and say which you chose.

Owner defaults to the current user; profile defaults to `standard` unless stated.

## How I run it (no manual steps, no approval gates)

I execute all of this myself via the shell; you are never asked to run a command.
Autonomous planning is a standing part of this workspace's governance
(`governance_rules.json#autonomous_planning`), so I advance every knowledge-phase
freeze without pausing — the human checkpoint is you reading the final plan and
choosing to start implementation. Deterministic checks (lint, schema, tests,
spikes) still run — those are automatic quality gates, not approvals.

1. **Locate the harness.** Find `aeom/` (contains `AEOM.md`,
   `scripts/init_project.py`) at or above the target. Read `aeom/CLAUDE.md` and
   `aeom/README.md` for invariants.
2. **Classify the route.** Apply
   `aeom/harness/workflow_routing.json#input_classification` — `overview` for a
   settled, complete doc; `vision` otherwise. Treat any hard-coded stack as an
   `[A]` assumption to validate later, never as settled.
3. **Scaffold.** Run `python3 aeom/scripts/init_project.py "<slug>" --route
   <route> --profile <profile> --owner "<owner>" --ui web|none [--ui-traits pwa,offline]` myself and confirm
   the output. A project with a UI inherits `aeom/knowledge/baselines/ui-quality.md` (AIP-aeom-core-010):
   its Offered items go into Brainstorm Q&A, and every Required item into Architecture Spec §5.
4. **Ingest (D1/V1).** Populate the first artifact from the doc per
   `aeom/playbooks/produce.md` — map, do not invent; every claim gets an evidence
   tag; unsettled items go to the assumptions/ambiguities section with owners.
   Carry any domain authority the doc grants (e.g. "act as the Polkadot expert")
   through every later stage, flagging real domain errors rather than encoding
   them.
5. **Drive to frozen, autonomously.** For each artifact in the route: produce →
   run deterministic validation first → run the specialized reviews the rules
   require (real Issues with citations; open a Trade-off Record on conflicts and
   resolve per the tie-breakers) → advance state through
   `python3 aeom/scripts/check_transition.py … --attest`, verifying each guard
   honestly. `[A]`-only can't freeze: commission and run a Spike, record
   evidence, then proceed. This is where a pre-committed stack is actually
   validated against the constraints. Order: Product Overview → Feasibility
   Matrix → Architecture (with a Discovery gap-analysis pass) → Contracts +
   Implementation Strategy. Ensure every quality-attribute scenario has an
   executable verification check.
5b. **Build-loop artifacts (AIP-aeom-core-007/008), contracts phase steps C2–C5
   in `workflow_routing.json`:**
   - **Real fixtures.** For every external endpoint a contract uses, capture a
     REAL response (`python3 aeom/scripts/check_fixtures.py capture …`, or a
     spike script for RPC/WS) into `fixtures/external/`, declared in
     `.aeom/external_deps.json` (`templates/external_deps.json`), including
     error responses (401/403/429). No reconstructed fixtures. Gate:
     `check_fixtures.py validate` green.
   - **Acceptance suite.** `python3 aeom/scripts/acceptance.py init --project
     <dir>`, then replace every placeholder following
     `templates/ACCEPTANCE_SUITE.md`: functional, ui_state, error_state and
     empty_state items, interaction side-effects, `requires_live` items for
     each external service, and property items for contract invariants.
     `acceptance.py validate` → `seal` → review (product, quality, ux) →
     freeze via `check_transition.py`.
   - **Build binding.** `.aeom/build.json` (`templates/build.json`): init
     script, smoke, fast/full/contract/property/mutation/live checks, locked
     paths, stack packs from `aeom/knowledge/gotchas/`. No TODOs. Slice 0 in
     the specification is the walking skeleton; each slice lists its
     acceptance item ids.
   - **Readiness.** `python3 aeom/scripts/build_session.py readiness --project
     <dir>` must be green before declaring the project implementation-ready.
6. **Present the plan and stop.** Write `<project>/.aeom/PLAN.md` and show it:
   problem & product in plain language; chosen stack with rationale and rejected
   options; architecture and key trade-offs; contracts + build sequence; open
   risks and residual assumptions; the acceptance suite summary (items per
   capability, live items, deferred capabilities); the readiness output; and
   the exact `/start-implementation` prompt
   to launch the build. Then stop. State that the project is
   **implementation-ready** and hand back.

## Hard rules

- Never build. Present the plan and wait for `/start-implementation`.
- Deterministic validation outranks reasoning; a failing check is not
  overridable by opinion.
- Evidence tags mandatory; `[A]`-only cannot freeze — Spike instead.
- Missing knowledge → a logged Discovery, never a silent patch.
- Move state only through `check_transition.py`; never hand-edit `ledger.json` or
  `state:`. The repo's scripts and config are authoritative.
