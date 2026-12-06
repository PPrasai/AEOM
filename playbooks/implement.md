# Playbook — Implement

**Purpose:** Realize frozen knowledge as working software that passes its frozen acceptance suite
the first time the owner sees it. Adopted by AIP-aeom-core-007; enforced by the hooks of
AIP-aeom-core-006 and the scripts named below.

**Model roles** (`governance_rules.json#model_tiering.implementation_phase.roles`): the
*implementer* may run on a cost-efficient model; the *spec-compliance reviewer*, the
*code-quality reviewer* and the *evaluator* run on the knowledge-phase model class, each in a
fresh context. Judging is where model capability buys correctness.

**Don't wait** (`GOV-dont-wait`, `harness/governance_rules.json#dont_wait`): an open owner question,
a CI run, the heavy lock or a background agent never stops the build while another task is
unblocked. Judging runs in parallel for the same reason (§2d).

## 0. Session start (every session, no exceptions)

`python aeom/scripts/build_session.py start --project <dir> --actor <who> --model <name>`

It refuses unless `readiness` is green, then starts the app (`build.json#init`), runs the smoke
check, and prints the progress log, recent commits, acceptance status and the next capability.
**A red smoke is the first task** — never build on a broken tree.

## 1. Slice 0 — walking skeleton

Before any capability: the thinnest end-to-end path through every layer the architecture names
(UI → API → storage → one real external call), deployed or run exactly as production will run.
It proves the toolchain, the init script, the e2e harness and the evaluator's access. No feature
work starts until `build_gate.py --stage full` is green on the skeleton.

## 2. One capability at a time

For the next capability in SPECIFICATION §2 order:

1. **Sprint contract.** Read `.aeom/sprints/<sprint>.md`: the acceptance item ids this sprint
   must pass, the files/modules expected to change, the tests that will be written first, and
   how each item will be verified. It was written and cold-read during planning (AIP-aeom-core-011).
   Only a project planned before that writes it here, reviewed by the evaluator. The contract may
   add *tests*; it may never change the acceptance items. A sprint that outgrows its contract is
   split, and the split is a finding.
2. **Read the stack packs.** Every `knowledge/gotchas/<pack>.md` named in `build.json#stack_packs`
   goes into the implementer's context. They are prior projects' bugs; repeating one is a
   review Issue.
3. **Implement with a fresh subagent, TDD red-first.** Brief: the sprint contract, the context
   pack (`context_pack.py build --capability <CAP>`: the acceptance items, the frozen sections that
   name their ids, the stack packs, the matching knowledge entries), this playbook. Not the whole
   artifacts. For each behaviour: write the
   failing test, run it and **see it fail for the expected reason**, write the minimal code, see
   it pass, commit. A test written after the code proves nothing about detection.
   A plan gap the implementer may decide alone, inside a frozen contract, is a **finding**:
   `findings.py add --slice … --where … --finding … --decision … --root-cause …`. Never silent.
4. **Stage-1 review — spec compliance** (fresh subagent). Stages 1 and 2 (and the ux review on a
   UI project) start together as parallel fresh contexts on the same commit, at the same time as
   the gate (step 6) and the evaluator (step 7): see §2d. Diff vs sprint contract and acceptance
   items: everything required is present; nothing extra was built (YAGNI); every external call
   goes through a runtime schema; every data view has loading/empty/error/partial states.
5. **Stage-2 review — code quality** (fresh subagent). Against the stack packs, the contracts'
   invariants and the rules in §3. Issues go back to step 3; the implementer never self-approves.
6. **Gate.** `python aeom/scripts/build_gate.py --project <dir> --stage full` must be green.
   Cheap groups run first and the run stops at the first red group; after a fix,
   `--only-failed` re-runs what was red, then one complete run confirms. A check already green on
   the same tree is reused, so the orchestrator reads the saved evidence instead of running the
   gate again after the implementer's green run. It runs while the reviewers and the evaluator
   work (§2d).
7. **Evaluate.** Hand the capability to the evaluator (`playbooks/evaluate.md`) together with the
   reviewers, not after them (§2d). It starts the app while the gate runs and records verdicts
   once the gate is green on the commit it judged. After the review fixes it re-checks only the
   items `acceptance.py recheck --since <that commit>` lists. Failed items come back with the
   evaluator's report as the next task list. Three failures of the same item ⇒ escalate
   (acceptance.py prints `ESCALATE`).
8. **Capability done** when `build_gate.py --stage capability --capability <CAP>` is green
   (no open major defect on it). Commit, append a progress note, move to the next capability.

**Background lanes (off by default).** With `build.json#lanes.enabled`, `lane.py run` verifies the
capability's commit in its own worktree while the implementer starts the next capability. A red
lane goes to the top of the implementer's queue. A capability that depends on a red one waits.
The capability closes with `build_gate.py --stage capability --lane-evidence <file>`.

**Two implementers (off by default; a trial since 2026-12-06).** With `build.json#parallel_sprints`,
two sprints whose contracts list no file in common may run at once, each in its own git worktree.
The orchestrator (knowledge-phase model) does the following; the implementers only write code.

1. **Split by file.** Give each file exactly one owner. A file both sprints need (a shared type, a
   message catalogue, a migration index) goes to one sprint, or to a short sprint before both.
2. **Open a worktree per sprint:** `worktree.py open --project <dir> --sprint <id> --owns "<globs>"`.
   It refuses globs another open sprint owns and more sprints than `build.json#worktrees.max`. It
   prints the slot's environment (`build.json#worktrees.env`, `{slot}` = 1, 2, …): separate ports
   and test databases. Every command in the worktree runs with it (`worktree.py env`).
3. **Brief each implementer** with the worktree path, its environment, its owned globs and its
   context pack. In the worktree the hooks apply the project's rules: locked paths stay locked, a
   file another sprint owns is denied, and the post-edit fast checks run in that worktree.
4. **Heavy runs take turns.** e2e, docker builds and full gates run one at a time on the machine,
   across projects: `heavy.py run --label <what> -- <command>` waits its turn. `build_gate.py`
   takes the same lock for the groups in `build.json#heavy.groups`; during a build the hook denies a
   command matching `build.json#heavy.patterns` that does not go through `heavy.py run`.
5. **Findings and defects** keep their ids under a lock (`findings.py`, `defects.py`): two agents
   may log at once. A markdown log the implementers share (such as a findings table) is written by
   the orchestrator alone, from the implementers' reports.
6. **Merge, then close.** The orchestrator merges each finished `sprint/<id>` branch into the
   build branch, runs the sprint's checks on the merged tree, and then `worktree.py close`. It
   refuses uncommitted work or an unmerged branch unless `--discard`.
7. **Measure.** Record the wall-clock time of the parallel sprints against comparable single
   sprints, and the time lost to merges, waits for the heavy lock (`heavy_wait_s` in gate
   reports) and rework. Turn the switch off if it does not pay.

## 2a. Slice close (AIP-aeom-core-011)

1. Run the whole e2e suite once, across every width and locale, then the slower checks. No whole
   e2e run inside a sprint: sprints run the specs they add or change. With `.aeom/impact.json`
   (§2b) the whole run is CI's: push the committed tree and let the `ci` check take CI's result.
2. One combined review and one evaluator pass for the slice, on a committed tree, started
   together and judged as in §2d: the evaluator re-checks only what the review fixes reach.
3. **Apply findings forward.** `findings.py forward --slice <n>` lists the slice's findings by
   class. On the knowledge-phase model, search the slices not built yet for the same classes and
   fix them in one batched change request per artifact. The next slice should not find them again.
4. Propose the lessons to the Knowledge Manager (`knowledge.py propose`); fix every flaky check.

## 2b. Test selection and watching CI (AIP-aeom-core-012, projects with `.aeom/impact.json`)

1. **Locally, run what the change can break.** `impact.py select --project <dir>` lists the tests
   the change reaches, each with its reason (import graph, a rule, a shared path). A check with
   `"select": "impact"` runs only those; its result is narrowed, never transition evidence. A
   changed file nothing accounts for selects every test: selection never guesses smaller. A file
   counts as accounted for only when a test imports it or a rule or shared path picks a test
   through it.
   The range starts at the newest commit CI has reported on (the last green run, else the last
   finished one), so it holds everything CI has not judged yet, pushed or not. The tests CI failed
   at that commit are picked too.
2. **CI runs everything, once per push.** After every push, `impact.py ci-check --project <dir>`.
   A check with `"ci": true` takes CI's result for a clean, pushed HEAD at `--stage full` and
   later. `--stage done` requires it.
3. **A test CI failed that selection did not pick is a miss.** It turns every gate red. Triage it
   with one cause and its evidence (`impact.py triage`):
   - `missing_link`: the change reached the test along a path the adapter does not model. Find
     that path and describe it as a rule (or fix the graph command), then `impact.py verify-fix`.
     The fix must be **the link**, not a wider net. verify-fix rejects:
     - a change to `specs`, `support`, `widen`, `ignore`, `fallback`, `guards` or `graph.exclude`;
     - a rule that names the missed test, also through a regex such as `sett.ngs`;
     - a `name_match` rule whose `spec_regex` uses no capture placeholder;
     - a rule or a graph change that picks too many tests or fires on most commits;
     - any change that loses an earlier case.
   - `flaky` (fails without the change too), `spec_interference` (another test left state), or
     `environment` (a CI-only difference): fix that, not the adapter.
   - `env_timing`: the test measured before the app settled, and CI's slower machine exposed it.
     Fix the wait (recipe `ui-checks-playwright.md#settled`) and give `--fix-commit <sha>`. The
     triage refuses a commit that adds a sleep, `waitForTimeout`, `retries`, `test.slow()` or a
     longer timeout.
4. **A CI run with no test report** (a workflow that never started) turns every gate red too.
   Fix CI first: a red CI on every push is not a test result.

## 2c. Stable specs, planning steps and background implementers (2026-12-06)

1. **Before a PR, prove the specs are stable.** `stability.py --project <dir> -- <e2e command
   prefix>` repeats each spec the branch can break 5 times, with the CPU slowed 4x: the specs it changes
   and every spec that reaches a changed file, such as a shared helper (above 15, name them with
   `--specs` or pass `--all`). Fix any
   failure with a real wait (recipe `#settled`), never a sleep or a retry. A timing failure found
   later is a `defects.py add --kind test_race`, resolved only with `--fix-commit`.
2. **A planning step inside a build** (the owner decides a contract change mid-slice):
   `build_session.py pause --for <ESC/DIS/artifact id>`, do the change through
   `check_transition.py`, then `build_session.py resume`. Resume refuses while the artifact is
   still mid-change. Never end the session for it: the session count and the hours stay true.
3. **A background implementer in the same tree:** `build_session.py delegate --sprint <id>` before
   it starts, `collect --sprint <id>` when it returns. Between them the Stop gate does not block
   the orchestrator. The delegation expires after `--hours` (default 6).
4. **Evidence a spec or report names must exist.** `acceptance.py evidence-check --file <doc>`
   lists the files nobody captured; `acceptance.py mark --pass` refuses such a report.

## 2d. Judge in parallel (2026-12-07)

Why: [E2: owner 2026-12-06] "I am still not satisfied with the implementation speed. Since we spend
so much time on planning stage, the implementation should be very fast!" [E1: PetCare PR 2a,
2026-12-06, UTC]: code 12:50→13:33 with two implementers, then one stage after another: review
→13:47, fixes →13:55, targeted e2e, bundle and stability →14:20, evaluator →14:50. Two thirds of
the build was judging, each judge a cold start, and the evaluator also started its app cold.

On a committed tree, commit A (`git rev-parse HEAD`):

1. **Start the judges together.** In one message: the combined review (or the stage 1 and 2
   reviewers, and ux), the evaluator, and the gate with the targeted checks. Every judge is a
   fresh context on the knowledge-phase model. The evaluator starts the app (`build.json#init`)
   while the gate runs (warm start). If the gate's e2e starts a server on the same port, start the
   app as soon as the e2e group is done.
2. **No verdict before the gate is green on A.** The evaluator may drive the app and write
   evidence meanwhile. Its report names A, and it records each verdict with `acceptance.py mark
   … --commit A`. If the gate is red, it records nothing and returns: the red check is the next task.
3. **Review fixes never move the evaluator's tree.** With `build.json#parallel_sprints`, the fixer
   works in a worktree from A (`worktree.py open --sprint <cap>-fix --base A`), and the
   orchestrator merges it when the evaluator returns. Without it, the fixer starts when the
   evaluator returns and fixes the review and the evaluator findings as one list. The review time
   is hidden either way.
4. **Then re-check only what the fixes reach.** Commit the fixes (B), then run `acceptance.py
   recheck --project <dir> --since A`. It lists these verdicts judged at A:
   - every FAIL;
   - a test-backed item whose test changed, or that impact selection picks for A→B (`acceptance.json`
     `check` + `.aeom/impact.json`);
   - an evaluator-only item whose slice's `slice_paths` match a changed file, or else whose
     capability has a test that is picked;
   - every item it cannot link to files: no impact.json, a test outside `impact.json#specs`, a
     capability with no scripted item, or a selection that falls back to every test.

   The gate re-runs the picked tests (`"select": "impact"`). A fresh evaluator re-checks only the
   listed `evaluator_browser` items on B. Every other item keeps its verdict at A.
5. **The guarantee does not change.** Every verdict names the commit it judged. `mark --commit`
   refuses a PASS whose evidence report does not name that commit, and a commit outside HEAD's
   history. A PASS whose files changed after its commit is stale (`acceptance.py stale`), and
   `build_gate.py --stage done` stays red until the item is re-run, or its named test runs green in
   that same gate run. `recheck` narrows the re-check in the middle of a build; it never clears a stale verdict.

## 3. Rules the code must follow (each one is a past project's bug)

- **Parse, never cast, at every boundary.** External responses go through the runtime schema
  named in `external_deps.json`; unknown enum values degrade visibly (shown as-is + logged),
  never throw-and-skip (DIS-gov-graph-006).
- **No silent emptiness.** Every query result distinguishes loading / empty / error / partial.
  A list that drops items must count and surface the drops. An empty result from a source that
  should have data is an error state until proven otherwise (DIS-gov-graph-013).
- **Typed clients from contracts.** Calls to the product's own API use a client generated from
  (or type-checked against) the frozen contract — a route or field mismatch must be a compile
  error, not a runtime 404 (route-ordering class of bug).
- **Partial failure is partial.** Independent fetches use `allSettled`-style handling; one failing
  call never blanks the whole view (DIS-gov-graph-010). Bursty calls to rate-limited services are
  throttled and backed off.
- **Never invent endpoints or fields.** If the frozen contract or captured fixture does not show
  it, it does not exist: log a Discovery (DIS-gov-graph-009).
- **Interaction side-effects are behaviour.** When a click changes selection, check what happens
  to every other element on the view; write the test for it (DIS-gov-graph-015/016).
- **Property tests for invariants.** Contract invariants that hold for all inputs (sums,
  ordering, idempotency, round-trips) get a property-based test (fast-check / Hypothesis), not
  three examples.
- **Budgets are tests.** Bundle/precache/latency budgets run in `checks.full`, so a slice cannot
  silently consume the whole budget (DIS-petcare-006).

## 4. What the implementer may never do

- Edit acceptance items, locked tests, captured fixtures, `build.json`, `external_deps.json`,
  `impact.json`, the CI loop's state under `.aeom/impact/`, gate evidence, frozen artifacts or
  `aeom/`.
  - The hooks deny it from the edit tools and, by best-effort matching, from Bash and PowerShell
    commands.
  - The scripts re-check it: a transition takes a gate report only from `.aeom/evidence/`, and
    only when the report ran on the code the tree holds now.
- Mark acceptance items (only the evaluator records verdicts).
- Make a test pass by weakening it, skipping it, or mocking the thing under test.
- End a turn on a red gate (the Stop hook blocks; three blocks ⇒ escalation).
- Patch around missing knowledge. Missing or wrong knowledge ⇒ `templates/DISCOVERY_LOG.md`
  with `root_cause` and `found_by`, pause the capability.
- Commit with `--no-verify` (the hooks deny it), or decide alone what
  `governance_rules.json#decision_rights` gives to the owner (`findings.py escalate`).

## 5. Finish

After the last capability: `build_gate.py --stage done` (mutation, live checks, every must item
including live verification, real fixtures with runtime schemas present). Then
`check_transition.py … --trigger implementation_complete` / `verification_passed` with the gate
evidence, `report_metrics.py --save`, and `build_session.py end --note "…"`.
