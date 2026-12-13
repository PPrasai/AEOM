# Playbook — QA

**Purpose:** check that the product does what the spec says, independently of the agent that built it. QA cannot
judge whether the spec itself was right; that evidence comes from real users. Adopted by AIP-aeom-core-011
(`governance_rules.json#roles.qa`).

**QA is a function, not a persona.** It is defined by its triggers, inputs and outputs. Its independence comes
from structure: a fresh context, no access to the implementer's reasoning or working notes, a different model
where the budget allows, and executable checks.

## Triggers and outputs

| Trigger | QA does | Output |
|---|---|---|
| The Product Overview and contracts are frozen | Writes the acceptance suite and its locked specs | `acceptance.json`, spec files under a locked path |
| An implementer marks a capability complete | Runs the three layers below | Verdicts (`acceptance.py mark`), defects (`defects.py add`) |
| Before a deploy | Runs `build_gate.py --stage done` and one evaluator pass on the release commit | Gate evidence, verdicts |
| A defect escaped to the owner or production | Proposes the lesson and the missing item class | `knowledge.py propose --from DEF-…`, then `defects.py add --lesson KP-…` (required); a change request on the suite |

## Three layers of checks

1. **Executable gates (pass or fail).** Acceptance specs, contract validation, type checks, accessibility checks,
   and browser runs at phone and large-screen widths. Anything that can be a pass/fail check becomes one.
   - During planning, every item that a script can check is written as an `e2e_test` item with its spec file,
     under `build.json#locked_paths`. Readiness refuses a project whose specs are missing or unlocked.
   - A spec drives the product the way a user does. **No test-only entry point for the flow under test**: a
     helper that signs in through a shortcut real users never take hid 19 failures until slice end
     (GymKhata slice 1).
   - Each item names what it proves: `scope_cells`, `invariants`, `qa`. Coverage is computed
     (`acceptance.py validate`): every in-scope cell, contract invariant and quality scenario needs one.
2. **Permanent invariant tests.** Properties that must never break, written once and kept in every full run:
   `build.json#checks.invariant`. They are never narrowed to a capability. For a multi-tenant product the first
   is that one tenant can never see another tenant's data; `build_gate.py` refuses a multi-tenant project with
   no invariant check.
3. **Exploratory pass.** A fresh-context evaluator uses the running app as a real user would and tries to break
   it: unusual inputs, interrupted flows, renewals, permissions (`playbooks/evaluate.md`). It judges only what
   cannot be scripted: an `evaluator_browser` item must say why (`judgement`).

## Defects

Every failure QA finds is a defect with a severity, reproduction steps and the spec clause it violates:

`python aeom/scripts/defects.py add --project <dir> --severity blocker|major|minor --title … --clause … --repro … --evidence <file> --actor qa`

| Severity | Meaning | What the gate does |
|---|---|---|
| Blocker | Data leak, security hole, payment error, data loss | Every stage is red. The build stops and the owner is told. Resolving it needs the owner's acknowledgement |
| Major | A spec requirement fails | The capability's gate and the done gate are red until it is fixed |
| Minor | Cosmetic or edge case within spec | Logged; fixed when convenient |

QA triages non-blocking defects itself. A blocker is the owner's (`governance_rules.json#decision_rights`).

## Guardrails

- Implementers cannot edit, skip or weaken QA's tests: the hooks deny edits to locked paths during a build.
- A disputed test escalates to the owner (`findings.py escalate --decision-type user_facing_scope`); the
  implementer never settles it alone.
- QA never fixes product code. It reports; the implementer fixes.
- A flaky check (green only on a re-run) is a QA finding: fix it before the slice closes. The done stage
  allows no retry.
