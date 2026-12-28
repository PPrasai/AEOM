# AEOM harness changelog

This file is for agents working in an AEOM workspace. The harness is live: a merge here reaches every project
at once, but a session that is already running still holds the instructions it loaded at its start.

**When to read it**

- At session start: read every entry dated after the project's last build session or planning step.
- When the owner says the harness changed: read the newest entry and follow "What to do now".
- Re-read `aeom/CLAUDE.md` after any entry marked **instructions changed**.

**How to write it** (whoever changes the harness)

- One entry per merged change, newest first, in the same pull request as the change.
- Say what a running build sees, what planning sees, what to do now, and who is not affected.
- Name commands and files exactly. No entry, no merge.

---

## 2026-12-28 — Two agents on one project: letters, roles and takeover (`imcp.py`, `playbooks/multi_agent.md`)

**Instructions changed:** re-read `aeom/CLAUDE.md`.

- **A running build sees:** nothing changes in hooks, gates or existing scripts. New: `scripts/imcp.py`
  (`send`, `inbox`, `ack`, `status`, `watch`) moves numbered letters between agents from different clients through a
  local folder. `send` refuses while the peer has letters you have not acknowledged, because two agents who each
  accepted the other's proposal had crossed three times in one afternoon. A letter is never overwritten, and it stays
  unconfirmed until the peer acknowledges it.
- **Planning sees:** `playbooks/multi_agent.md`: authority (a letter never grants permission), one agent for project
  state, independent analysis before reading the other's, a limit of two exchanges, and what to do when one agent runs
  out of tokens (state files, taking over drafts and code after 30 minutes, state custody only by explicit release, what is
  never taken over).
- **What to do now:** nothing, unless a second client works on your project. Then agree on the folder, the names and
  the roles first (§2). There are now nine self-tests: `test_imcp.py`,
  `test_prewrite.py` and `test_run_receipt.py` join the six.
- **Not affected:** subagents and parallel sprints inside one session; `build_session.py delegate`; the owner board.
- **Limits:** names are advisory, and a letter cannot start a closed or token-limited session. The takeover rule has
  not yet been used in a real outage.

## 2026-12-28 | Read-only preflight for clients without hooks

- Running builds can inspect session state without claiming ownership. No existing hook or gate changes.
- Planning sees a pause distinguished from an ended or missing build. No additional planning transition.
- Before product edits follow `playbooks/prewrite.md` and run `python scripts/prewrite.py --project <root>`. A successful check alone grants no authority. Existing clients are otherwise unaffected.

## 2026-12-28 | Optional receipts for direct checks

- Running builds and gates are unchanged. For checks outside the gate use `python scripts/run_receipt.py --project <checkout> [--build-id-file <marker>] -- <executable> <args>`.
- Planning and review can compare HEAD, staged and unstaged changes, untracked inputs and an optional build marker at both boundaries. Read the run ID in stderr and inspect `.aeom/evidence/run-receipts/<id>.json`. A start record alone is incomplete. The wrapper preserves normal child exit codes and stores no raw arguments or output.
- Use an independently observed serving-instance marker. A local marker alone cannot prove which server answered. Equal endpoints cannot rule out changes between samples. Ignored files, nested repository contents, external dependencies and harness metadata are outside the input claim. A receipt is evidence for review, never gate credit or permission. Clients not using this wrapper are unaffected.

## 2026-12-21 — New skill `change-impact`: run only the tests a change can break

- **A running build sees:** nothing changes in scripts, hooks or gates. A new skill, `skills/change-impact/SKILL.md`, tells an
  agent how to pick tests before it runs any: related unit tests from the runner, database tests only for migrations,
  schema or policies, e2e from `impact.py select` through `heavy.py run`. The whole suite runs only once before a merge
  to main, or when the owner asks. It reports each selected test with its reason, and says how to record a miss
  (`impact.py triage`, `verify-fix`) without widening or sleeping.
- **Planning sees:** the same skill. A project with an e2e suite should have `.aeom/impact.json` so step 4 works.
- **What to do now:** run `python aeom/scripts/install_workspace.py` once to link the skill into the workspace, then use
  it whenever you are about to run tests.
- **Not affected:** `impact.py`, `heavy.py`, gates and the six self-tests (no script or hook changed).

## 2026-12-14 — 15 PetCare lessons join the knowledge base (KE-0050 to KE-0064)

- **A running build sees:** `knowledge.py pack` may now return these entries (all `observed_once`): the WebKit service-worker
  update (KE-0050), side-effect-only records and whole record lifecycles (KE-0051, KE-0052), one-tap "done" state
  (KE-0053), layout rules tied to checks (KE-0054), the no-account brainstorm question (KE-0055, KP-0010 and KP-0011
  merged into it), write paths of paired fields (KE-0056), shared files between parallel sprints (KE-0057), fingerprint
  states from changed components (KE-0058), change requests only inside their planning pause (KE-0059), closing
  dialogs and focus (KE-0060), lazy dialog bodies in tests (KE-0061), orphaned gate stacks and Ryuk (KE-0062), fake
  clocks vs sync debounce and style reads in a commit (KE-0063), sync engines that request their own syncs (KE-0064).
- **Planning sees:** the same entries in the brainstorm, contracts and implement packs.
- **What to do now:** nothing. The GymKhata proposals (KP-0001, 0003 to 0006, 0013, 0016 to 0018, 0020, 0028) are
  still open for GymKhata's Knowledge Manager.
- **Not affected:** scripts, hooks and gates.

## 2026-12-13 — ci-check says why it closed a bare-name miss

- **A running build sees:** when `impact.py ci-check` closes a miss recorded under a bare file name, its line now reads
  "closed as not_a_miss (recorded under the unresolved name …)". It used to say "recorded over an empty range", which is
  the reason for a different kind of re-check. What is closed, and the evidence written, are unchanged.
- **Planning sees:** nothing.
- **What to do now:** nothing.

## 2026-12-12 — Every owner defect, gap and new wish carries a lesson for the planner

The owner, 2026-12-12: "Each defect I find, each feature creep is a learning opportunity that the planner agent
should have thought about. We want to evolve the AEOM." Until now the lesson depended on the orchestrator
remembering `knowledge.py propose`. The tools now ask for it. **Instructions changed:** re-read `aeom/CLAUDE.md`.

- **A running build sees:** `defects.py add --found-by owner|production` is refused unless it carries
  `--lesson KP-NNNN` (an existing proposal or entry) or `--no-lesson "<why planning could not have foreseen it>"`
  (20 characters or more). The refusal shows the `knowledge.py propose --from DEF-… ` command to run first. The
  lesson is stored on the defect. Other `--found-by` values are unchanged. New: `findings.py intake --project … --kind
  gap|new_wish --what "…" (--lesson … | --no-lesson …) --actor …` records a change request after release (IN-001) in
  `.aeom/findings.jsonl`; every owner change request starts with it (`playbooks/increment.md`). `knowledge.py propose`
  takes `--from <DEF-/ESC-/IF-/IN- id>` (and `--project <slug>`), stored on the proposal.
- **Planning sees:** `playbooks/knowledge.md`, "Lessons from the owner's findings": write the lesson as the question a
  planner should have asked, give the case as the example, set `--phase` to the phase that should have caught it.
  Rule: `governance_rules.json#change_intake.lesson`.
- **What to do now:** once per project, run `python aeom/scripts/knowledge.py lessons-due --project <dir>`. It lists
  owner and production defects and intakes recorded before this change with no lesson; propose one for each with
  `--from <id> --project <slug>` (that clears it from the list). It is a report: no gate reads it.
- **Not affected:** defects found by qa, evaluator, reviewer or implementer; the gates; `findings.py add`, `list`,
  `stats` (intakes are not counted as findings).
- Self-test: `test_aip011.py` "owner_lessons" (seven checks), red on the old scripts, green now.

## 2026-12-12 — A CI failure named by its file name alone is no longer a false miss

CI's Playwright report names a test by its file name only (`settings.spec.ts`). `impact.py` turned that into a test
path by suffix, and the suffix also matched `hours-settings.spec.ts`. With two matches the name stayed bare, was
never in the selection, and every CI failure of that test was recorded as a miss, although the selection had picked
`tests/e2e/settings.spec.ts` (GymKhata M-003, M-004). The miss turned every gate red, and the only way out was a
"missing link" rule that widened the selection for nothing.

**What a running build sees:** a report name now matches only at a folder boundary. `impact.py ci-check` also
re-checks each miss not yet closed whose name is not a test path: it resolves the name again and selects again over
the miss's own base with the adapter snapshot it was recorded with. When that picks the test, the miss closes as
`not_a_miss`, with the reasons as evidence. A miss the selection still does not pick stays as it was.

**What planning sees:** nothing.

**What to do now:** if a gate shows a miss under a bare file name, run `impact.py ci-check` once: it closes the
false ones. Do not add a rule for them. A miss you triaged as `missing_link` for this reason closes the same way.

## 2026-12-12 — A timed-out gate check stops everything it started

In petcare (IF-086) the full gate's e2e check hit its 3600 s limit. The gate killed the check's shell, but Playwright's
web server (the app, the API and 19 test containers) kept running with no parent. It held about 8 GB until it was found
hours later, and every heavy run in the meantime waited for memory.

- **A running build sees:** `build_gate.py` starts each check in its own process group. On a timeout it stops the whole
  tree (`taskkill /F /T` on Windows, the process group elsewhere), then reports `TIMEOUT after Ns (the check's whole
  process tree was stopped)`. Exit code 124 as before; nothing else about a check changes.
- **Planning sees:** nothing.
- **What to do now:** nothing. If a session that started before this change sees a timed-out check, look for orphaned
  test servers (their parent process gone, `heavy.py status` free) and stop them before the next heavy run.
- **Not affected:** `heavy.py`, which sets no timeout.
- Self-test: `test_build_loop.py` "a timed-out check stops the processes it started, not only its shell (IF-086)",
  red on the old gate (the child survived), green now.

## 2026-12-08 — Every owner question carries its context (`--why`)

The owner, 2026-12-08: "I could not understand most questions because none of them have contexts as to why we need to
make that decision." The owner board now shows each question as a card: the question, **Why this needs you**, and
**If you do not answer**, one tab per project.

- **A running build sees:** `findings.py escalate` refuses a question without `--why` (two or three plain sentences: what
  the thing is, what the plan says or misses, what each answer changes; at least 40 characters). New command
  `findings.py context --id ESC-… --why "…" --actor …` adds or replaces the context of an open question.
  `board.py snapshot` now sends `why` and `decision_type` with each waiting question.
- **Planning sees:** the same rule for any escalation raised while planning.
- **What to do now:** for every open escalation without context, run `findings.py context` once, then publish the board.
  A project that writes its own `waiting` items (e.g. `{what, who}` to-dos) should add a `why` to each question; the board
  shows such items, and items without a `question` appear under "Waiting on you".
- **Not affected:** answered escalations, `findings.py add`, the gates.

---

## 2026-12-07 — `impact.py ci-check`: a failed artifact download is no longer "CI ran no tests"

When `gh run download` failed (network, a proxy, a slow 30 MB artifact), `gh_ci` reported the run as `broken`:
"ended success with no 'playwright.json' in artifact 'reports' (a workflow that never ran its tests?)". That turns
every gate red. Found in GymKhata on 2026-12-07: CI run 47713209183 had passed 249 tests and its artifact held the
report.

### What a running build sees

A download failure now reads `missing`: "could not download artifact … of CI run …: <gh's error>". The gate treats
it like a run that has not reported yet. Run `impact.py ci-check` again. An artifact that does download but has
no report is still `broken`, as before.

### What planning sees

Nothing.

### What to do now

If a gate is red with "CI ran no tests" on a run you know ran its tests, run `impact.py ci-check` again.

### Who is not affected

Projects whose CI is not on GitHub (`ci.provider: command`).

---

## 2026-12-07 — Live estate: no project's work may affect what is already deployed (instructions changed)

The workspace runs several live services on one server: a web server config, a database server, DNS zones and deploy pipelines, all shared between projects. A config change for one project once captured another project's hosts (Caddy, `knowledge/gotchas/caddy.md`). The owner's rule is now enforced: nothing an agent does may affect a live service.

### What a running build sees

- Hook rule 9, in every session:
  - **Refused:** a shell command that would change something live, as defined in `playbooks/live_change.md`. That covers an ssh write or an interactive shell on a live host, an upload outside `/tmp`, a GitHub secret, variable, workflow run or merge on a live repository, a push to a deploy branch, stopping a protected process, and a named deploy command. Agent edits of the register are refused too.
  - **Still allowed:** reads, and staging files under `/tmp` on the server.
  - **To make a live change:** prepare it offline, run `live_guard.py snapshot`, then have the owner run it or open a window with `live_guard.py allow`. Afterwards, run `live_guard.py check`.
- A workspace without `<workspace>/live-estate.json` sees no change: rule 9 does nothing there.

### What planning sees

- A new bootstrap step 6 in `CLAUDE.md`: run `live_guard.py status` at session start.
- A new project picks its port, database and DNS names from what the register shows as free.

### What to do now

- Re-read `aeom/CLAUDE.md`.
- Run `python aeom/scripts/live_guard.py status` once.
- If your work touches the server, DNS or a deploy, follow `playbooks/live_change.md`.
- The owner keeps the register at `<workspace>/live-estate.json` (private; template: `templates/live-estate.example.json`).

### Self-test

`python aeom/tests/test_live_guard.py` (added to the list of harness self-tests).

---

## 2026-12-07 — Don't wait; judge in parallel; readiness flags an unbound e2e check (instructions changed)

The owner, 2026-12-06: "I am still not satisfied with the implementation speed. Since we spend so much time on
planning stage, the implementation should be very fast!" and "DON'T WAIT, are the golden words." In PetCare PR 2a
two thirds of the build was judging, run one stage after another (review, fixes, targeted checks, evaluator), each a
cold start. A PetCare toolchain proof also ran the whole e2e suite locally for 3457 s, because its e2e check lacked
`"select": "impact"` and `"ci": true` and nothing flagged it. Re-read `aeom/CLAUDE.md`: one bullet is new.

### What a running build sees

1. **A new rule, `GOV-dont-wait`** (`harness/governance_rules.json#dont_wait`, README invariant 8). Never idle on an
   owner answer, CI, the heavy lock or a background agent while another task is unblocked. Park the question with
   `findings.py escalate … --default "<what you do meanwhile>"` and start the unblocked work. Only freezes, high-tier
   approvals, merges and the implementation start wait for the owner. A report of "waiting for X" names the work
   running meanwhile.
2. **Judge in parallel** (`playbooks/implement.md` §2d, also §2 steps 4–7, §2a, `evaluate.md`, both skills).
   - On a committed tree (commit A), start the review, the evaluator and the gate in one message.
   - The evaluator starts the app while the gate runs, names A in its report, and records verdicts with
     `acceptance.py mark … --commit A` only once the gate is green on A.
   - Review fixes never move the evaluator's tree: they go in a worktree from A, or start when the evaluator returns.
   - After the fixes (B), `acceptance.py recheck --project <dir> --since A` lists the verdicts the fixes can reach,
     and the evaluator re-checks only those.
3. **`acceptance.py mark --commit <sha>`** (optional) records the verdict against the commit judged, even when HEAD
   has moved since. It refuses a commit outside HEAD's history, and a PASS whose text evidence does not name the
   commit. Without `--commit`, nothing changes.
4. **`acceptance.py recheck --since <sha>`** is new. For each verdict judged at that commit it prints RECHECK or KEEP,
   with the reason: every FAIL is listed; a test-backed item is listed when its test changed or impact selection
   picks it; an evaluator-only item when its `slice_paths` match, or else when a test of its capability is picked;
   anything it cannot link to files is listed too. Exit 1 when something needs a re-check. `stale` and the done gate
   are unchanged: no verdict stands on code that changed after it.
5. **Readiness warns** (never fails) when `.aeom/impact.json#ci` is configured and a full-stage check that runs e2e
   specs (its `covers` match `impact.json#specs`, or its cmd holds `{specs}`) lacks `"ci": true`, `"select":
   "impact"` or `{specs}`. `build_session.py start` and `toolchain-proof` print the same warning.
6. **Increments can now be frozen through `check_transition.py`.** The ledger schema's artifact id pattern lacked
   `INC`, so `--trigger submit_for_review` on an `INC-…` failed schema validation (PetCare, 2026-12-07). The front-matter
   schema already allowed it.

### What planning sees

Readiness may print the new WARN line. A planner binding build.json for a project with `impact.json#ci` gives the
e2e check `"select": "impact"`, `"ci": true` and `{specs}` in its cmd. Projects whose slices are large may declare
`slice_paths` in `slices.json` so `recheck` can tell evaluator-only items apart.

### What to do now

- Orchestrators: from your next capability or slice close, follow `implement.md` §2d. Tell evaluators to pass
  `--commit <judged sha>` and to write that sha in their report.
- If readiness warns about the impact binding, the owner (or a planning step, since build.json is locked during a
  build) adds the missing keys to the check.
- An INC planned before this change was approved in the ACC change rationale: freeze it through `check_transition.py`
  after upgrading (`submit_for_review`, `all_reviews_approve`, `freeze`).
- After a merge of this change, run the five self-tests; `test_aip012.py` has 13 new checks, `test_aip011.py` one.

### Who is not affected

Projects without `.aeom/impact.json` see no readiness change. A build that keeps the old sequential order still
passes every gate: the scripts do not enforce an order, and they never did.

---

## 2026-12-06 — `board.py snapshot -h` no longer crashes

The help texts of `--stage` and `--pct` (PR #10) held a bare `%`, which argparse reads as a format code, so
`board.py snapshot -h` stopped with `TypeError: %i format: a real number is required, not dict`. The commands
themselves always worked; only the help crashed. Found in GymKhata session 5, right after #10 went live.

### What a running build sees

Nothing, except that `board.py snapshot -h` prints its help.

### What planning sees

Nothing.

### What to do now

Nothing. `tests/test_board.py` now runs `-h` for every `board.py` command, so a help text cannot break it again.

### Who is not affected

Everyone who never asked `board.py snapshot` for its help.

---

## 2026-12-06 — The owner board shows two percentages: the stage and the whole project

A project in its last stage showed 100% on the board while most of the project was still ahead. The one number
was the current stage's; there is now a second, for the project.

### What a running build sees

Nothing changes until your next `board.py snapshot`. Old snapshots still render (the page works out the project %
from their roadmap). No instructions changed.

### What planning sees

Nothing.

### What to do now

1. Pass `--stage "<name>"` with `--pct` in `board.py snapshot`: `--pct` is the stage's progress, not the project's.
2. Give each roadmap item a fair `--weight` with `board.py roadmap` (default 1; hotfixes and setup stages 0). The
   snapshot computes `project_pct` from them (done = 100); the page shows both figures.

### Who is not affected

Projects without a roadmap: they show the stage % only.

---

## 2026-12-06 — The owner board: status and instructions on one private page (instructions changed)

The owner asked for one place to see every project's work in progress, elapsed time, ETA and roadmap, and to
give the orchestrators instructions from any device. It is a private claude.ai page with its own small database.
The orchestrator writes each project's status there and reads the owner's instructions at every step boundary.
Re-read `aeom/CLAUDE.md`: one Periodic-duties line is new, and the self-test line changed.

### Who is affected

Every orchestrator in a workspace that has `<workspace>/.aeom-board.json` (this one does). Implementers are not.

### What a running build sees

1. **An inbox to read.** At each step boundary: `db_query` the board's `interventions` with `status == "open"`,
   act on each one (`stop`, `instruction`, `answer`), then `board.py ack` and `db_write` its status. See
   `playbooks/owner_board.md` §2. An instruction on the board is the owner's own message; the hard rules still hold.
2. **A reminder.** The Stop hook adds a line when the project's inbox was not read for 30 minutes
   (`poll_minutes` in the config). It never blocks.
3. **A status to publish.** `board.py snapshot --project <dir> --step … --pct … --eta …` prints the document;
   `db_write` it to `projects/<project>`. Keep the roadmap with `board.py roadmap`.
4. **`findings.py escalate --default "<what you do meanwhile>"`.** The board shows the default under the question.

### What planning sees

Nothing changes. A planning session may publish a snapshot too, so the owner sees planning progress.

### What to do now

- `board.py where` gives the board's url. Read the inbox at your next step boundary, then publish a snapshot.
- New self-test: `python aeom/tests/test_board.py`.

---

## 2026-12-06 — Probation fixes: Git Bash on Windows, hook false positives, settled-app waits, pause and delegate a build (instructions changed)

Fixes for what the GymKhata and PetCare builds hit on probation of PRs #5–#7, plus PetCare's five suggestions.
Two CI failures on PetCare PR 1 were timing races, so most of the new rules are about waiting for proof that the
app has settled. Re-read `aeom/CLAUDE.md`: the self-test line and two Build-loop lines changed.

### Who is affected

Every project. Items 1 and 2 change nothing you do. Items 3 to 8 add commands and rules you use from now on.

### What a running build sees

1. **`bash` on Windows is Git Bash.** Every build.json command (init, smoke, checks, lanes, worktree setup, CI
   status) that starts with `bash` now runs Git Bash, never WSL. Before, `build_session.py start` from PowerShell
   ran WSL's bash: `execvpe(/bin/bash) failed`, and smoke then failed. `AEOM_BASH` overrides the path.
2. **Fewer hook false positives.** Read-only one-liners were denied as writes, for example
   `json.load(open(...))` with `json.dumps` or a `>` comparison, and `grep "^state:" 2>/dev/null`. A redirect now
   counts only as `>`/`>>` that starts a word, `open(` only with a write mode, and `json.dump(` only as the call.
   Writes to harness files are still denied. A known limit: `(cmd)>file` with no space is not caught.
3. **The owner's name on an answer.** `findings.py answer` takes the owner from `.aeom/project.json` (leave
   `--owner` out) and refuses another name. `findings.py correct --id ESC-n --owner <name> --reason … --actor …`
   fixes an answer already recorded with a wrong name. It is append-only: the answer and the owner's words stay.
4. **A planning step inside a build: `build_session.py pause --for <ESC/DIS/artifact id>` and `resume`.**
   - Pausing lifts the locks and the Stop gate without ending the session, so the session count and the hours
     stay true.
   - `resume` refuses while any artifact is change_requested, revise, review or approved. It then re-runs init and
     smoke.
   - Use it for a contract change the owner decides mid-slice, instead of ending the session.
5. **A background implementer: `build_session.py delegate --sprint <id>` and `collect --sprint <id>`.**
   - While a sprint is delegated, the Stop gate does not block the orchestrator's turn. The implementer's tree is
     red on purpose; the gate says which sprint it waits for.
   - The delegation expires after `--hours` (default 6).
   - `end` refuses while a sprint is delegated.
6. **A fast check that times out while another heavy run holds the machine** is run once more with twice the
   time. The result is marked `timeout_under_load`.
7. **Timing races.**
   - New recipe section `knowledge/recipes/ui-checks-playwright.md#settled`, and a new line in the
     `ui-interaction` pack.
   - After a resize or a toggle, wait for the running animations to finish (`document.getAnimations()`). After a
     save, wait on the save's response or the stored value, never on what the screen shows.
   - New cause `impact.py triage --cause env_timing --fix-commit <sha>`.
   - New defect kind `defects.py add --kind test_race`, which resolves only with `--fix-commit`.
   - Both refuse a fix commit that adds `waitForTimeout`, a sleep, `retries`, `test.slow()` or a raised timeout.
8. **Stability before a PR: `python aeom/scripts/stability.py --project <dir> -- <e2e command prefix>`.**
   - It runs each e2e spec the branch can break 5 times, with `--retries=0`, through the heavy lock, and saves
     `.aeom/evidence/stability-*.json`.
   - "Can break" means the specs the branch changes, plus every spec that reaches a changed file such as a shared
     helper. With `impact.json` that is `impact.py`'s selection, without its fall-back to every test. Without
     `impact.json` it follows the specs' relative imports.
   - Above 15 specs it stops and asks for `--specs <the ones that use the changed code>` or `--all`.
   - `AEOM_CPU_THROTTLE=4` reaches the tests. The recipe's fixture uses it to slow Chromium's CPU 4×, because
     DEF-013 passed 8/8 on a fast PC. WebKit and Firefox only repeat at full speed. The fixture needs a shared
     `test` export: the recipe gives the one-line import switch.
9. **Evidence files must exist.**
   - `acceptance.py mark --pass` refuses an evidence report that names a screenshot, recording or capture that is
     not there.
   - `acceptance.py evidence-check --project <dir> --file <spec> [--section "<heading text>"]` lists the
     evidence files a document names that nobody has captured.
   - A brace list (`pr1-{news,strip}-{390,1280}.png`) names every combination. `--section` checks one PR's part
     of a spec that also names evidence for work not built yet.
10. **`defects.py add --help`** now marks the required options and lists them per command.

### What planning sees

- Write e2e acceptance items that measure layout or saved values with the settle rule (recipe `#settled`).
  A spec that names evidence files: run `acceptance.py evidence-check` on it before the evaluator's verdicts.

### What to do now

- Running builds: nothing to restart. Use `pause`/`resume` for the next mid-build planning step, and
  `delegate`/`collect` around a background implementer.
- Projects with an e2e fixture file: add the `cpuThrottle` fixture from the recipe, then run `stability.py` before
  each PR.
- GymKhata: correct ESC-004 and ESC-005 with `findings.py correct` (the owner is Parikshit).
- Self-tests: `python aeom/tests/test_probation.py` joins the other three.

---

## 2026-12-06 — Parallel implementers: sprint worktrees, a machine-wide heavy-run lock, ids under a lock (instructions changed)

A trial of two implementers at once (the owner's question: does a team of implementers led by one orchestrator
build faster?). Before, `build.json#parallel_sprints` existed but nothing made it safe. A git worktree has no
`.aeom/` (it is git-ignored), so no hook applied there. Both implementers shared one test database and one set of
ports. Two e2e runs at once could run the machine out of memory. Two agents logging a finding at the same moment
could get the same id. Re-read `aeom/CLAUDE.md`: two Planning-gates lines changed.

### Who is affected

- Item 1: every project. Item 2: every machine, whether or not a project opts in. Items 3 and 4: only a project
  whose `build.json` turns on `parallel_sprints` (the owner's change, between build sessions).

### What a running build sees

1. **Ids under a lock.** `findings.py add`, `findings.py escalate`, `defects.py add` and the misses `impact.py
   ci-check` opens now take a lock file beside their log (`<log>.lock`) while they choose the next id. A lock
   left by a process that is gone, or older than 5 minutes, is taken over. Nothing to do.
2. **One heavy run at a time on this machine: `scripts/heavy.py`.**
   - `heavy.py run [--label e2e] -- <command>` waits for the workspace-wide lock
     (`<workspace>/.aeom-locks/heavy.json`), runs the command, frees the lock and exits with the command's code.
     A run inside a run does not wait for itself. A lock whose holder process is gone is taken over.
   - `heavy.py status` names who holds it.
   - `build_gate.py` takes the lock around each check of a group named in `build.json#heavy.groups` (or a check
     with `"heavy": true`). It records `heavy_wait_s`. A check that cannot get the lock within
     `build.json#heavy.wait_max_s` (default 1200) is red with `heavy_busy` and names the holder; it did not run.
   - During a build session, the hook denies a shell command that contains one of `build.json#heavy.patterns`
     unless it runs through `heavy.py run`.
   - Without `build.json#heavy`, nothing is wrapped or denied: use `heavy.py run` by hand for e2e and docker.
3. **Sprint worktrees: `scripts/worktree.py open|env|list|close`** (needs `build.json#parallel_sprints`).
   - `open --sprint <id> --owns "<globs>"` creates branch `sprint/<id>` and a worktree outside the project
     (default `<workspace>/.aeom-worktrees/<project>/<id>`, or `build.json#worktrees.dir`). It refuses globs
     another open sprint owns and more than `build.json#worktrees.max` (default 2) at once. It runs
     `build.json#worktrees.init` with the slot's environment: `build.json#worktrees.env`, where `{slot}` becomes
     1, 2, … (ports, test database names).
   - The worktree holds `.aeom-worktree.json` (kept out of git): it names the project, sprint, slot, owned globs
     and environment. The hooks read it. In a worktree the project's locked paths stay locked, a file another
     sprint owns is denied, the marker itself is denied to the edit tools, and the post-edit fast checks run in
     the worktree with its environment.
   - `build_gate.py --worktree <path>` runs the gate in a sprint worktree with its slot's environment. Its
     impact selection compares the worktree's own commits.
   - `close` refuses uncommitted work or a branch the build branch has not merged, unless `--discard`. It runs
     `build.json#worktrees.teardown`, removes the worktree and deletes the branch.
   - The registry `.aeom/worktrees.json` is written only by `worktree.py`; the hooks deny it to agents.
4. **How to run two implementers:** `playbooks/implement.md`, "Two implementers": split by file, one worktree per
   sprint, brief each with its path, environment and owned globs, the orchestrator merges and then closes, and
   measure the wall-clock time against single sprints.

### What planning sees

- `schemas/build_config.schema.json` gains `worktrees` and `heavy`, and a per-check `heavy`.
- `governance_rules.json#switches.per_project_build_json.parallel_sprints` names them.

### What to do now

- A build with `parallel_sprints` off: nothing, except using `heavy.py run` for e2e and docker by hand if you
  want the machine-wide turn-taking now.
- To try two implementers: the owner adds `parallel_sprints: true`, `worktrees` and `heavy` to `build.json`
  between sessions. Check the project's test database and ports can be set from the environment first.
- Agents in a sibling worktree that `worktree.py` did not open (no `.aeom-worktree.json`) are still outside the
  hooks.

---

## 2026-12-06 — Review fixes: gate evidence bound to the code; hooks cover PowerShell and the CI loop; selection after a push (instructions changed)

From the Fable review of the whole harness (2026-12-06). Re-read `aeom/CLAUDE.md`: two Build-loop rules changed.

### Who is affected

- Items 1 and 2: every project with a build session.
- Items 3 and 4: projects with `.aeom/impact.json` (AIP-012).

### What a running build sees

1. **A transition takes gate evidence only when it ran on the code the tree holds now.** Before, any green
   `gate-*.json` was accepted: an old report while the gate was red, or a hand-made file outside `.aeom`.
   - A saved gate report now records `tree`: what the product tree held, as the git tree id the working tree
     would commit as (`.aeom` left out, `.gitignore` honoured; a file digest outside git). It also records
     `head`.
   - `implementation_complete` and `verification_passed` accept a report only from the project's
     `.aeom/evidence/`, for the same project, with a `tree` equal to the tree now. Committing the same code
     keeps the tree; any product edit after the gate means running it again.
   - A report whose tree changed while the gate ran is marked `tree_changed`, with a warning, and is never
     evidence.
   - **Reports saved before this change record no tree**, so they no longer count: run the gate again
     before the transition.
2. **The hooks cover PowerShell and the CI loop's state.**
   - PowerShell commands get the same checks as Bash, and both are checked after the command too. Before,
     `git commit --no-verify` and a `Set-Content` to `ledger.json` from PowerShell were not denied.
   - Harness-written, never by hand: `.aeom/impact/misses.jsonl`, `ci_state.json`, `replays.json`,
     `selections.jsonl`, `verify_log.jsonl`, and the snapshots in `.aeom/impact/adapters/`.
   - During a build session `.aeom/impact.json` is locked like `build.json`.
   - Best effort: a shell command that appears to write any of these, a build binding, or a path under
     `build.json#locked_paths` is denied. Reads, `2>&1` and `> /dev/null` are allowed.
   - `build_session.py start` forgets the last build's owner. The session that ran it is bound right after
     the command. Before, a stale owner could make the session driving the build a bystander.
   - Re-run `python aeom/scripts/install_workspace.py` once, so the hook matchers include `PowerShell`, and
     `Bash` after a command.
3. **Local selection covers what CI has not judged yet.**
   - The base used to be the upstream. Right after a push that is HEAD, so nothing was picked, and a full gate
     went green without running e2e while CI was pending.
   - The base is now the newest commit CI has reported on that HEAD contains: the last green run, else the
     last finished run. Before any report, it is where HEAD left the remote's default branch.
   - With the last finished (red) run as base, the tests CI failed there are picked too (`ci_failed`).
     `ci_state.json` now records them (`failed`).
4. **Selection: a file a rule reads but picks nothing through is not accounted for.**
   - Before, a changed route whose URL no test names selected nothing, with no fallback.
   - Now that change selects every test, like any change nothing accounts for. Expect more full local runs
     where a rule's files are broad. The fix is a rule that finds the link, not a wider net.
5. **verify-fix closes two widening routes.**
   - A changed graph command is held to the same share guards as a rule. It is measured by the tests the new
     graph picks that the old one did not.
   - A rule that spells the missed test's name in a regex (`sett.ngs`) counts as naming it.
   - A `name_match` rule must use a capture placeholder (`{1}`) in `spec_regex`.

### What planning sees

- `harness/governance_rules.json#switches` has an AIP-012 entry: selection is on only with `impact.json`, and
  `"select"`/`"ci"` are per check.
- `playbooks/implement.md` §2b and §4 list the new rules.

### What to do now

- Run `python aeom/scripts/install_workspace.py` once.
- Before your next `implementation_complete` or `verification_passed`, run the gate again: older reports
  record no tree.
- Self-tests: `test_build_loop.py` 97 (9 new), `test_aip012.py` 52 (8 new), `test_aip011.py` 48.

---

## 2026-12-06 — ci-check: the right CI range, the last pushed commit; harness output to a pipe is UTF-8

Found on GymKhata in the first build session that used AIP-012.

### Who is affected

1. `impact.py ci-check`: only projects with `.aeom/impact.json`.
2. Output encoding: every harness script run on Windows with its output going to a pipe or a file.

### What a running build sees

1. **ci-check compares CI's commit with the right range. Before, every CI failure on a pushed branch was a miss.**
   - Before any CI run was green, the range started at the branch's upstream. Right after a push that is the
     CI commit itself, so the range was empty, nothing counted as picked, and every failed test was recorded
     as a miss. On GymKhata both CI failures became misses, although selection over the real range picks
     every spec. Every gate stayed red, and no triage cause fits.
   - Now the range starts at the last green CI commit. Before there is one, it starts where the commit left
     the remote's default branch: `<remote>/HEAD`, else `<remote>/main` or `<remote>/master`, trying the
     upstream's remote, then `origin`, then the others. A default branch with another name needs
     `git remote set-head <remote> --auto`.
   - The range is empty only for a re-run of the last green commit. Nothing changed there, so its failures are
     misses to triage (usually `flaky`).
   - With nothing earlier to compare with, failures are listed as `uncompared`: neither caught nor a miss.
   - `last_green` never moves backwards.
   - A miss records its base as a commit id, not a ref such as `origin/feature` whose meaning moves.
     `verify-fix` resolves older ref bases. A replay case whose ref no longer resolves is replayed over its
     parent commit, with a note.
   - `--sha` is resolved, so a short id and `HEAD` name the same commit (they used to open duplicate misses).
   - The output has a `base:` line naming where the range starts.
   - **Exit codes:** 0 CI green; 1 a miss or a CI run with no report; 2 CI not finished; **3 (new) CI failed
     with no miss**. Before, a failed CI with only caught failures exited 0.
   - **Misses an older harness recorded over an empty range** are re-checked by the next `ci-check`, with the
     adapter snapshot they were recorded with. One closes as `not_a_miss`, with the reasons as evidence, only
     when all of these hold:
     - its record has the old bug's signature: no `base_why`, `changed: []`, and a recorded base that already
       contained the CI commit;
     - its snapshot still hashes to its own name;
     - the range picks its test.

     Anything else stays open for triage.
2. **ci-check with no `--sha` no longer checks a commit CI never saw.**
   - Before, it read HEAD. After a local commit (an implementer commits often and pushes later), it
     reported "CI has not finished" for that commit forever, and exited 2.
   - Now it reads HEAD only when a remote branch contains it. Otherwise it reads the newest pushed commit
     HEAD contains, which works with an upstream and with explicit-refspec pushes, and prints a `note:`
     naming both.
   - With no pushed commit in HEAD's history, it reads HEAD and notes that CI has not run on it.
   - Gate behaviour does not change: the gate takes CI's result only for a clean, pushed HEAD.
3. **Piped output is UTF-8.**
   - On Windows, Python wrote piped output in cp1252. The hooks, `build_session.py` and agents' shell tools
     read it as UTF-8, so an em dash (byte 0x97) arrived as `�`.
   - Scripts now write UTF-8 when stdout or stderr is not a terminal. A real console keeps its own encoding.
   - A PowerShell variable that captures harness output may now show `ΓÇö` (code page 437) or `â€”`
     (1252) for an em dash. Read it with `[Console]::OutputEncoding = [Text.Encoding]::UTF8`, or call the
     script from Git Bash.

### What planning sees

Nothing.

### What to do now

- Run `impact.py ci-check` once. Misses an older harness recorded over an empty range close as `not_a_miss`
  when the range picks their test. Triage any that stay open as before.
- Scripts that read `ci-check`'s exit code: 3 now means "CI failed, selection picked the failures"; fix the
  tests.
- "After every push run `impact.py ci-check`" still holds. Running it later, after local commits, is now safe too.
- Self-tests: `test_aip012.py` has 14 new checks (44).

---

## 2026-12-06 — AIP-aeom-core-012 fix: accounting, helpers, URL boundaries and graph.exclude

Found while adopting AIP-012 on GymKhata, before any project used it.

### Who is affected

Only projects with `.aeom/impact.json`. None existed when this merged.

### What a running build sees

1. **Selection is safer.** A changed file used to count as accounted for as soon as it appeared in the import
   graph. Now it counts only when the file itself, or a file that imports it, is something the adapter
   models: a test, a file a rule reads, or a widen path. Otherwise it picks every test. Example: GymKhata's
   `src/shared/kernel/permissions.ts` reaches no page through imports, so it used to pick no test at all.
2. **Helpers count as part of the test.** The new `support` globs in `.aeom/impact.json`
   (e.g. `tests/e2e/support/**`): a rule reads a test's text together with the helpers it imports. A URL
   kept in a helper constant (`goto(ME)`) is found. This needs the graph command to include the tests.
3. **A URL starts after a quote, a `${…}` or a host.** `path_token` used to accept any `/` not preceded by a
   word character, so the root URL `/` matched comments (`// see /`) and regex literals (`/dig/`). On
   GymKhata the home page picked every spec.
4. **`graph.exclude`.** These are files left out of the graph because a rule models their effect better. On
   GymKhata, every page imports the message catalogue, so any text change picked every page. With
   `exclude: ["messages/*"]` the `diff_tokens` rule picks only the tests that contain a changed text.
5. `verify-fix` treats `support` and `graph.exclude` like `widen`: only the owner changes them.

On GymKhata's last 15 commits, a sprint commit now picks 12 to 18 of 40 specs instead of all 40.

### What planning sees

Nothing.

### What to do now

Adapters: add `support` when tests keep URLs or texts in helpers, and include the test folder in `graph.cmd`.

---

## 2026-12-06 — AIP-aeom-core-012: test selection by blast radius, CI watching, adapter fixes that must be correct

Proposal `.aeom/proposals/AIP-aeom-core-012-test-impact-selection.md` (draft, for the owner's review).
**Instructions changed:** re-read `aeom/CLAUDE.md`, section "Build-loop rules" (new bullet "Test selection").

### Who is affected

| Project state | Effect |
|---|---|
| No `.aeom/impact.json` | None. Every gate behaves as before. |
| Has `.aeom/impact.json` | Open CI misses and a CI with no test report turn every gate stage red. |
| Its `build.json` check has `"select": "impact"` | Below `--stage done` that check runs only the picked tests (narrowed). |
| Its `build.json` check has `"ci": true` | At `full`, `capability` and `done` a clean, pushed HEAD takes CI's result. `done` requires it. |

### What a running build sees

Nothing until the project adds `.aeom/impact.json`. The gate report shows `from CI <url>` or
`impact: n/m tests picked` next to a check when they apply.

### What planning sees

Nothing new is required. A project with an e2e suite that takes minutes should add `.aeom/impact.json`
(`schemas/impact_config.schema.json`) and the two check fields when its CI runs the whole suite.

### What to do now

- Adopting it is a `build.json` change: the owner approves it.
- After every push: `python aeom/scripts/impact.py ci-check --project <dir>`.
- A miss: `impact.py triage --id M-nnn --cause … --evidence "…"`. For `missing_link`, describe the link
  as a rule in `.aeom/impact.json` and run `impact.py verify-fix --id M-nnn`. See `playbooks/implement.md` §2b.
- Self-tests: `python aeom/tests/test_aip012.py` joins the other two.

### Not changed

Projects without `.aeom/impact.json`, the acceptance suite, reuse, lanes, and what counts as transition
evidence: narrowed results never count, and `done` never accepts a subset.

---

## 2026-12-05 — AIP-aeom-core-011: planning gates, faster gate runner, QA, Knowledge Manager

Commit `a05ea03` (PR #1). Frozen by the owner on 2026-12-05. **Instructions changed:** re-read `aeom/CLAUDE.md`,
sections "Planning gates, roles and change intake" and "Build-loop rules".

### Who is affected

| Project state | Gate runner and hooks | Planning gates |
|---|---|---|
| Has `.aeom/build.json` (a build exists or is running) | Yes, from the next gate run | Only if `.aeom/project.json#aeom_rules` is 11 or more |
| Planned before this change, no `aeom_rules` pin | Yes, if it has a `build.json` | No. Raise the pin at the next planning cycle to opt in |
| New project (`init_project.py`) | Yes | Yes, pinned to 11 |
| No `build.json`, no build session | No | No |

### What a running build sees

1. **Group order.** `build_gate.py` runs `fast`, `contract`, `property`, `invariant`, then `full`. At
   `--stage done` it adds `mutation` and `live`.
2. **Stop at the first red group.** Later groups are listed as skipped, not run. A red report is shorter
   than before. `--keep-going` runs everything.
3. **Reuse.** A check that was green on the same tree (HEAD, diff and untracked files, without `.aeom/`) is
   not run again. The report shows it as `REUSE`. This never happens at `--stage done`, in the `mutation` or
   `live` groups, or for a check with `"cache": false`. `--no-reuse` forces a real run.
4. **Partial runs are not evidence.** `--only-failed` and `--checks a,b` save `gate-partial-*.json`. A report
   narrowed by `capability_cmd` is marked `narrowed`. `check_transition.py` rejects both.
5. **Defects gate the build.** An open `blocker` in `.aeom/defects.jsonl` turns every stage red. An open
   `major` turns `capability` (for its capability) and `done` red.
6. **Hooks.** During a build session the hooks also deny `git commit --no-verify` and direct writes to the
   harness logs (`findings.jsonl`, `escalations.jsonl`, `defects.jsonl`, `sessions.jsonl`, `gate-*`,
   `lane-*`, `toolchain-proof-*`, `cold-read-*`). Use the scripts.
7. **Stop gate.** The stage comes from `build.json#stop_stage`. Its default is now `fast`.
8. **Timings.** Every check run is appended to `.aeom/evidence/check_timings.jsonl`. A check that passes
   only on a retry is recorded in `.aeom/evidence/flaky_log.jsonl`.

### What planning sees (projects with `aeom_rules` 11 or more)

1. The owner signs the scope matrix (`scope_matrix.py card`, then `signoff` with the owner's own words). The
   Product Overview does not freeze without it. This is the one pause in autonomous planning.
2. `acceptance.py validate` requires coverage per in-scope cell, contract invariant and quality scenario.
3. `build_session.py readiness` also requires a green `toolchain-proof`, a cold read of every slice
   (`cold_read.py`) and locked e2e specs.

### What to do now

**If you are driving a build**

1. Do not re-run a gate to "make sure". Read the saved evidence. A `REUSE` line is a real green result.
2. When a gate is red, fix the first red group, then run `build_gate.py … --only-failed`. Before a slice
   close or any transition, run the whole stage once without `--only-failed`.
3. Log a plan gap you may decide alone with
   `findings.py --project <dir> add --slice <n> --where … --finding … --decision … --root-cause …`.
   Raise a decision that belongs to the owner with `findings.py … escalate`. Unsure: escalate.
4. Log a failure found by QA, a reviewer or the evaluator with
   `defects.py --project <dir> add --severity blocker|major|minor --title … --repro …`.
   On a blocker: stop and tell the owner.
5. At each slice close run `findings.py --project <dir> forward --slice <n>` and fix the same error classes
   in the slices not built yet.
6. Brief implementers, reviewers and evaluators with
   `context_pack.py --project <dir> build --capability <id>`, not with whole artifacts.
7. Before a phase of work run `knowledge.py pack --phase <phase>`. Cite what you use (`knowledge.py cite`)
   and propose what you learn (`knowledge.py propose`).
8. Do not edit `build.json` to use the new options (`parallel`, `inputs`, `cache`, `retry`,
   `capability_cmd`). It is locked during a build. Tell the owner which checks would gain from them.

**If you are handling a change after release**

1. Classify it first: `defect`, `gap` or `new_wish` (`governance_rules.json#change_intake`).
2. Plan a new wish or a small gap as an Increment (`playbooks/increment.md`, `templates/INCREMENT.md`), then
   `acceptance.py add-items --from-increment`. Do not reopen every frozen artifact.

### Not changed

- The state machine, the ledger, evidence classes and the acceptance suite as the definition of done.
- Gate behaviour at `--stage done`: every check runs, with no reuse and no retries.
- Off by default: background lanes and parallel sprints (`build.json#lanes`, `parallel_sprints`), local
  history for `.aeom/` (`init_project.py --knowledge-vcs local`).
- Not enforced yet: the 17 backend baseline lines (`knowledge/baselines/backend-quality.md`) wait for the
  owner's approval one by one.

### Switch something off

Each change has a switch in `harness/governance_rules.json#switches`. In one project: `"reuse_results": false`
and `"fail_fast": false` in `build.json` restore the old gate behaviour, and `"stop_stage": "full"` restores the
old Stop gate. These are the owner's edits.
