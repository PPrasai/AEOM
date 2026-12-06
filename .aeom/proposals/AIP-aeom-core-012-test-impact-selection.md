---
artifact_id: AIP-aeom-core-012
artifact_type: aeom_improvement_proposal
project: aeom-core
version: 0.1.0
state: review
risk_tier: medium
depends_on: ["AIP-aeom-core-007", "AIP-aeom-core-011"]
supersedes: null
owners: ["Parikshit"]
open_questions_remaining: 2
---

# AEOM Improvement Proposal: Test Selection by Blast Radius, and Learning from CI Misses

> Raised 2026-12-06 during the GymKhata Phase 1 build. The owner asked that the whole e2e suite never runs
> locally for each change, that a tool pick the tests a change can break, that CI run everything once, and
> that the agent watch CI and fix the adapter when it misses a test, "a correct improvement, not just
> widening the radius" [E2: owner, session 2026-12-06]. The owner also asked for it in the harness, for every
> current and future project, not in one project [E2: same session].

## 1. Findings

1. **Local whole-suite runs eat the build.** On GymKhata a whole e2e run takes about 25 to 40 minutes on the
   owner's machine. Sprints re-ran it to prove one change, and runs under load timed out unrelated specs
   [E1: `.aeom/evidence/check_timings.jsonl`, GymKhata gate logs 2026-12-05].
2. **Narrowed runs leave stale reports.** After a narrowed run, `coverage-map` read a Playwright report that
   listed every test skipped and failed AC-095 and AC-110 [E1: GymKhata gate 2026-12-05].
3. **CI was red on every push for a day and nobody looked.** 27 runs failed in 0 s because the workflow was
   invalid (`runner.temp` in a job-level `env`). No test ran in CI at all [E1: GitHub Actions, GymKhata
   `build/phase1`, fixed in 41bc7cc].
4. **The harness has no notion of "which tests can this change break".** `capability_cmd` narrows by tag,
   which an implementer chooses, so it misses whatever the implementer did not think of [E1: `build_gate.py`].

## 2. Change

1. **`scripts/impact.py`**, a deterministic engine, the same for every project.
   - `select`: changed files since the branch's upstream (plus the working tree). A test is picked by the
     import graph (it imports a changed file, directly or not), by the project's rules, or by `widen`
     entries. A changed file that nothing accounts for picks every test. Every pick carries its reason.
   - `ci-check`: reads the CI result of a commit (GitHub through `gh`, or any CI through a status command).
     A failed test that selection did not pick, for the commits since the last green run, is a **miss**. A
     CI run with no test report is **ci_broken**.
   - `triage`: every miss gets one cause with evidence: `missing_link`, `flaky`, `spec_interference` or
     `environment`. Only `missing_link` changes the adapter; the others need their own fix commit or defect.
   - `verify-fix`: accepts an adapter change for a `missing_link` miss only if it is a correct improvement:
     it does not touch `specs`, `widen`, `ignore`, `fallback` or `guards`; no new or changed rule names the
     missed test; re-selecting the miss commit picks the test **for a reason the change added**; replaying
     recent commits, each new rule picks at most `max_rule_spec_share` of the tests and fires on at most
     `max_rule_commit_share` of the other commits; every earlier miss (a permanent replay case) is still
     picked. Then the miss closes and becomes a replay case.
2. **`<project>/.aeom/impact.json`**, the project's adapter (`schemas/impact_config.schema.json`): its test
   globs, a graph command (dependency-cruiser JSON or plain edges), rules of four kinds (`path_token`: a route
   file is a URL a test opens; `diff_tokens`: a changed text a test asserts; `name_match`; `content_ref`),
   `widen`, `ignore`, `fallback`, `ci` and `guards`.
3. **`build_gate.py`**
   - A check with `"select": "impact"` runs only the picked tests below `--stage done`, marked narrowed.
   - A check with `"ci": true` takes CI's result for a clean, pushed HEAD at `--stage full`, `capability`
     and `done` (complete evidence). Stage `done` requires it.
   - An open miss or `ci_broken` is a problem at every stage, the way an open blocker defect is.
4. **Playbook and bootstrap**: `playbooks/implement.md` §2b, `CLAUDE.md` build-loop rules.

## 3. Why the guards define "correct"

A rule that picks everything never misses, and it is useless. The guards reject exactly the cheap fixes the
owner ruled out: a wider net (`widen`, `fallback`, `ignore` frozen), a fix for one test (no rule may name
it), a rule that does not discriminate (spec share, commit share), and a fix that breaks an earlier one
(replay cases). What remains is a rule that models a real path from a kind of file to a kind of test.

## 4. What it does not do

- The graph is read from the current tree when replaying old commits, an approximation stated in every
  verify-fix report.
- Selection is advisory for transitions: narrowed results are never evidence, and `done` needs CI.
- It does not write rules. The agent writes them; the engine only judges them.

## 5. Open questions for the owner

1. Default guard values (25 % of the tests, 50 % of the commits, 30 commits replayed, at least 5). They
   are first guesses and should be tuned after the first real misses [A].
2. Adoption for GymKhata: add `.aeom/impact.json` and the `select`/`ci` fields to its `build.json`. That is
   a `build.json` change, so it waits for the owner after this merges.

## 6. Verification

`tests/test_aip012.py`, 26 checks in throwaway git projects with a fake CI: selection by graph and route
rule, `ignore`, fallback to all, gate narrowing, CI stand-in, miss recording without duplicates, the gate
turning red, triage rules, rejection of a widening fix, a naming fix, a broad rule, a rule that fires on
every commit, and a fix that loses an earlier case, acceptance of the correct link, flaky closing, and
`ci_broken` turning the gate red and clearing. `test_build_loop.py` 88/88 and `test_aip011.py` 48/48 still
pass.
