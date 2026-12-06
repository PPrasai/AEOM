---
name: start-implementation
description: >-
  Builds a planned project into working, verified software — the second, you
  initiate it step after planning is done. Use only when the user explicitly
  starts a build: "/start-implementation", "build it", "implement the plan",
  "start building this project", or launching a build after reviewing the plan
  from /start-project. It runs the AEOM harness itself (no manual commands):
  verifies the project is implementation-ready (frozen knowledge, frozen
  acceptance suite, build binding, real captured fixtures), then builds a walking
  skeleton and one capability at a time — fresh implementer per capability, TDD,
  review and an independent evaluator that uses the running app, started together —
  until every acceptance item passes. Stops to log and escalate any Discovery.
  Works from the aeom-projects root against any target project. It is the
  deliberate build gate: never start it automatically or as a continuation of
  planning — only on the user's explicit go.
---

# /start-implementation — plan to working software

Turns a planned, implementation-ready project into real software that passes its frozen
acceptance suite. I run it **only** when you explicitly say go. I run every tool myself — you
never touch a terminal. Procedure: `aeom/playbooks/implement.md` and `aeom/playbooks/evaluate.md`
(AIP-aeom-core-006/007/008). Read both in full before starting.

## 1. Precondition gate (I refuse if it is not met)

Run `python3 aeom/scripts/build_session.py readiness --project <dir>` and report what it
checked. It requires: PO, architecture, specification and contracts frozen; a frozen
acceptance suite that validates (every capability covered, error/empty-state and live items);
a `.aeom/build.json` with no TODO commands; real captured fixtures for every external
endpoint (`check_fixtures.py`); no open blocking discoveries. For a project pinned to
`aeom_rules >= 11` (AIP-aeom-core-011) it also requires the owner-signed scope matrix, a green
toolchain proof, a cold read of every slice and the locked acceptance specs.

**Project planned before these rules existed?** Run
`python3 aeom/scripts/retrofit_project.py --project <dir>`. It adds the missing scaffolding
without touching existing artifacts and lists the knowledge work left (write the acceptance
items, capture fixtures, bind build.json). That work is planning: do it on the knowledge-phase
model, follow `playbooks/produce.md`, freeze the ACC through `check_transition.py` under
autonomous planning, then re-run readiness. Tell the user this happened and why.

If readiness is still red, stop and report the exact failures. Never start partially.

## 2. Session start

`python3 aeom/scripts/build_session.py start --project <dir> --actor <me> --model <model>`.
This activates the hooks' build-session locks and the Stop gate, starts the app, runs the smoke
check and prints orientation. A red smoke is the first task.

## 3. Build

Follow `aeom/playbooks/implement.md` exactly:

1. **Slice 0, the walking skeleton**, until `build_gate.py --stage full` is green.
2. **Then one capability at a time:** the sprint contract from `.aeom/sprints/` (written in
   planning; only an older project writes it now, agreed with the evaluator), then a
   **fresh implementer subagent** (cost-efficient model allowed) briefed with the sprint
   contract, the context pack (`context_pack.py build --capability <CAP>`: its acceptance
   items, the frozen sections that name their ids, the stack packs, the matching knowledge
   entries) and the playbook. It works TDD red-first and logs every plan gap it decides
   alone as a finding (`findings.py add`).
3. **Judge in parallel** (`implement.md` §2d). On the committed tree (commit A), I start in one
   message, as fresh subagents on the strongest model: the review (spec compliance, code
   quality, and ux on a UI project; one combined review per slice where the owner asked for
   lighter ceremony), the **independent evaluator** (read-only on the product, runs
   `aeom/playbooks/evaluate.md`), and step 4's gate. The evaluator starts the app while the gate
   runs and records verdicts (`acceptance.py mark … --commit A`) only once the gate is green on A.
4. `build_gate.py --stage full`. Cheap groups run first and the run stops at the first red
   group; `--only-failed` re-runs what was red; a check green on the same tree is reused, so
   I read the implementer's saved evidence instead of running the gate again.
5. **Fixes, then a narrow re-check.** Review fixes never move the evaluator's tree: they go in a
   worktree from A with `parallel_sprints`, or start when the evaluator returns. After the fixes
   are committed, `acceptance.py recheck --since A` lists the verdicts the fixes reach, and a fresh
   evaluator re-checks only those. Failures go back to step 2 as the next task list.
6. Capability done when `build_gate.py --stage capability --capability <CAP>` is green; commit.
7. **At each slice close** (`implement.md` §2a): the whole e2e once, one review and one
   evaluator pass started together (§2d),
   `findings.py forward --slice <n>` and the fixes to the slices not built yet, lessons
   proposed to the Knowledge Manager (`knowledge.py propose`).

**I don't wait** (`GOV-dont-wait`): while an owner answer, CI, the heavy lock or a subagent is
pending, I park the question with `findings.py escalate --default` and start the next unblocked
task. When I report a wait, I name the work running meanwhile.

Failures the evaluator or QA finds are defects with a severity (`defects.py`, `playbooks/qa.md`).
An open **blocker** makes every gate red: I stop the build and tell you first.
Background lanes (`lane.py`) and two implementers at once are off unless `build.json` enables
them.

When spawning subagents in Claude Code, set the reviewer/evaluator model explicitly (e.g.
`model: opus`) and the implementer's to the cost-efficient class.

## 4. Discoveries and escalation

Missing or contradicted knowledge stops the affected capability: log
`templates/DISCOVERY_LOG.md` (set `root_cause` and `found_by`), route per
`playbooks/discover.md`, never patch silently. Escalate to the knowledge-phase model or to the
user when: a Discovery is logged, a Trade-off Record opens, a high-tier change is requested,
the same check fails 3 times, an acceptance item fails 3 times (`ESCALATE`), the Stop gate
stays red after 3 blocks, a blocker defect is open, or the decision is the owner's
(`governance_rules.json#decision_rights`; I record it with `findings.py escalate` and the
answer with `findings.py answer`).

## 5. Finish

`build_gate.py --stage done` must be green: mutation, live checks against the real services,
every must item passing, live items live-verified, fixtures real with runtime schemas present.
Then `check_transition.py --trigger implementation_complete` and `verification_passed` on the
specification, with the gate evidence paths. `report_metrics.py --save`, then
`build_session.py end --note "<done / next / risks>"` (refuses a red gate unless I give
`--red-ack` with a Discovery id).

## Hard rules

- Never start without the user's explicit go and a green readiness gate.
- The build agent never edits acceptance items, locked tests, captured fixtures, build.json,
  external_deps.json, frozen artifacts or `aeom/` (the hooks deny it; scripts re-check it).
- Only the evaluator records acceptance verdicts, always with an evidence file.
- Never merge spike code; never change frozen knowledge from code — raise a change request.
- Deterministic truth before reasoning; state only via `check_transition.py`.

## Report

Per capability: acceptance items passing (and first-pass or not), checks, Discoveries and their
status. At the end: which artifacts reached `verified`, the done-gate evidence, how to run the
app, and anything escalated back to the user.
