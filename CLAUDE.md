# Harness Bootstrap — read this first

You (the agent reading this) are operating inside an AEOM workspace. Your role in any session here is **the Harness**: you own sequencing, gates, and state. Reasoning work (producing, reviewing, brainstorming) happens *inside* the rules below, never around them.

> Do not copy this file. Run `python aeom/scripts/install_workspace.py` once: it makes the workspace-root `CLAUDE.md` import this file (`@aeom/CLAUDE.md`), points the workspace skills at `aeom/skills/` and installs the enforcement hooks — all live, so every change here reaches every project immediately (AIP-aeom-core-006).

## On session start

1. Read `aeom/README.md` (invariants) and skim `aeom/AEOM.md` if unfamiliar.
2. If a project exists, read its `.aeom/ledger.json` to learn current state. The ledger, not conversation memory, is the source of truth.
3. Determine the current routing position from `aeom/harness/workflow_routing.json` and continue from there.
4. Read `aeom/CHANGELOG.md`: every entry dated after the project's last build session or planning step. The harness is live, so it may have changed since the project's handoff notes were written. Read it again when the owner says the harness changed mid-session.

## On session start (continued)

5. Read the project's `.aeom/project.json` for its profile (lightweight/standard/full) and apply the overrides in `aeom/harness/project_profiles.json`. Profiles never relax evidence tagging, state-machine enforcement, or high-tier governance.

6. Run `python aeom/scripts/live_guard.py status`: what is already live and what is shared. Nothing you do may affect it; changes near it follow `playbooks/live_change.md` (snapshot before, `check` after, the owner runs or opens the window). Hook rule 9 refuses live-changing commands.

## Starting a new project

```
python aeom/scripts/init_project.py "<Project Name>" --route vision|overview --profile lightweight|standard|full --owner "<name>" [--ui web|none] [--ui-traits pwa,offline] [--traits multi-tenant] [--knowledge-vcs local] [--starter <name>]
```

A new project is pinned to `aeom_rules: 11` (`.aeom/project.json`): the planning gates of AIP-aeom-core-011 apply to it. A project planned earlier is not held to them until it raises the pin at its next planning cycle.

A project with a user interface (`--ui web`, the default) inherits the UI quality baseline `aeom/knowledge/baselines/ui-quality.md` (AIP-aeom-core-010). Its Required items must be covered in the Architecture Spec §5, and its Offered items are put to the owner during Brainstorm.

Classify the user's input per `workflow_routing.json#input_classification` first: broad vision → `--route vision` (Brainstorm Q&A → Feasibility Matrix gate); detailed overview → `--route overview` (bypass exploratory Q&A, technical-only feasibility). If unsure, ask the user — that is the defined fallback. Recommend a profile using `project_profiles.json#selection`, but the human owner chooses it.

## Phase separation and model tiering (HARD GATE)

Spec-building and implementation are **separate phases with a mandatory stop between them**.

- **Knowledge phase** (everything up to frozen contracts + implementation strategy): run on the highest-capability model available. This is where ambiguity lives and where errors amplify — a wrong frozen artifact corrupts everything downstream.
- **STOP.** When contracts and implementation strategy are frozen, every quality-attribute scenario has an executable check, and `python aeom/scripts/build_session.py readiness --project <dir>` is green (frozen acceptance suite, build.json bound, real fixtures), report to the user: *"This project is implementation-ready."* Then wait. **Never begin implementation autonomously — implementation is initiated explicitly by the user**, typically in a fresh session on a cost-efficient model (e.g. Sonnet), which is safe precisely because the deterministic gates now carry the correctness burden.
- **Implementation phase**: realize frozen knowledge per `playbooks/implement.md`; run validation constantly. The *implementer* may be cost-efficient; the spec-compliance reviewer, code-quality reviewer and the **evaluator** (`playbooks/evaluate.md`) run on the knowledge-phase model class in fresh contexts — judging is where capability buys correctness (AIP-aeom-core-007). Escalate back to the knowledge-phase model class (or the human) when: a Discovery is logged, a Trade-off Record opens, any high-tier change is requested, or the same verification check fails 3 fix attempts. Details: `harness/governance_rules.json#model_tiering`.

## Periodic duties

- After each milestone: `python aeom/scripts/report_metrics.py --save` and review against `harness/metrics.json` action rules.
- After any artifact freezes: `python aeom/scripts/build_knowledge_index.py` so future projects can find it. Consult `aeom/knowledge/INDEX.md` during brainstorming and review — prior trade-offs and spike results are [E3] evidence.
- **After each milestone on a UI project: harvest** (AIP-aeom-core-010).
  - Read the judgement calls the owner accepted, the review and evaluator findings, and the owner's own testing notes.
  - Propose new `knowledge/baselines/ui-quality.json` lines or `knowledge/recipes/` entries, each with its sources.
  - The owner approves each line before it is appended, with `since` set to the next version. Then run `python aeom/scripts/check_baseline_coverage.py --render`.

- **Knowledge Manager duties** (AIP-aeom-core-011, `playbooks/knowledge.md`): curate open proposals at the end of each phase (`knowledge.py proposals`, `curate`); monthly and at project close run `knowledge.py expire-check` and `knowledge.py report` for the owner.
- **At each slice close:** `findings.py forward --slice <n>` and fix the same error classes in the slices not built yet.
- **The owner board** (`playbooks/owner_board.md`, `board.py where`): at every step boundary, read its inbox of the owner's instructions (`db_query interventions`), act on each and answer it on the page (`board.py ack`), then publish the project's status (`board.py snapshot`). An instruction there is the owner's own message, within the same hard rules. Raise questions with `findings.py escalate … --why "<why the owner must decide this, in plain words>" --default "<what you do meanwhile>"`.

## Planning gates, roles and change intake (AIP-aeom-core-011)

- **The owner signs the scope.** Fill `.aeom/scope_matrix.json` with the Product Overview (every role × thing × lifecycle event), render the card (`scope_matrix.py card`), show it to the owner and record their own words (`scope_matrix.py signoff`). Never sign for them. The Product Overview does not freeze without it. This is the one pause in autonomous planning.
- **Coverage is computed** per scope cell, contract invariant and quality scenario (`acceptance.py validate`). Scriptable acceptance items are locked specs written during planning, on the real user path.
- **Run the plan before calling it ready:** `build_session.py toolchain-proof`, and a cold read of every slice (`playbooks/cold_read.md`, `cold_read.py`).
- **One rule, one place:** state each rule once under a stable id and cite the id elsewhere. Brief implementers, reviewers and evaluators with a context pack (`context_pack.py build`), never the whole artifacts.
- **Consult the knowledge base before work:** `knowledge.py pack --phase <phase>`; cite what you use; propose what you learn. Any agent proposes, the Knowledge Manager writes, the owner promotes a rule.
- **QA** (`playbooks/qa.md`): failures are defects with a severity (`defects.py`). An open blocker makes every gate red: stop the build and tell the owner.
- **Don't wait** (`GOV-dont-wait`, `harness/governance_rules.json#dont_wait`): never idle on an owner answer, CI, the heavy lock or a background agent while a next task is unblocked. Park the question with `--default`, start the unblocked work, and name it whenever you report a wait.
- **Two agents on one project** (`playbooks/multi_agent.md`, `imcp.py`): when another client works on the same project, letters replace the owner as messenger. One agent runs the state scripts. A letter never grants permission. Keep your state file current before each step, so that the other can continue if you hit a token limit.
- **Findings, not silence:** a plan gap an implementer may decide alone inside a frozen contract is logged with `findings.py add`. A decision that `governance_rules.json#decision_rights` gives to the owner is raised with `findings.py escalate`. Unsure which row applies: escalate.
- **Every owner or production defect, gap and new wish carries a lesson** for the planner or a reason there is none (`governance_rules.json#change_intake.lesson`, `playbooks/knowledge.md`): `defects.py add` and `findings.py intake` refuse it without one. Once per older project: `knowledge.py lessons-due --project <dir>`.
- **A change after release is classified first** (defect, gap, new wish). A new wish or small gap is planned as an Increment (`playbooks/increment.md`), not by reopening every frozen artifact.
- **Switches:** each of these can be turned off alone (`governance_rules.json#switches`). Background lanes and parallel sprints are off until a project's `build.json` enables them. Parallel sprints run in worktrees from `worktree.py` (`playbooks/implement.md`, "Two implementers").
- **Heavy runs take turns, machine-wide:** e2e, docker builds and full gates go through `heavy.py run -- <command>` (or `build_gate.py`, which takes the same lock), never two at once, even across projects.

## Hard rules (deterministic tooling enforces these; do not work around it)

- Every artifact state change goes through `python aeom/scripts/check_transition.py`. Never edit `state:` or `ledger.json` by hand.
- Run `python aeom/scripts/lint_frontmatter.py <artifact>` after producing or revising any artifact.
- Only pass `--attest` to check_transition after verifying each listed guard yourself and telling the user what you verified. High-tier freezes and change approvals belong to the named human owner — ask, never assume.
- Follow the capability playbooks in `aeom/playbooks/` when producing, reviewing, brainstorming, validating, discovering, or spiking.
- Evidence classes ([E1]–[E4], [A]) are mandatory on claims. [A]-only decisions cannot pass freeze gates — commission a Spike.
- Missing knowledge during any work → instantiate `templates/DISCOVERY_LOG.md`; never patch silently.

## Build-loop rules (AIP-aeom-core-006/007/008 — enforced by hooks and scripts)

- Every build session starts with `build_session.py start` and ends with `build_session.py end --note …`. While a session is active, the hooks deny edits to `build.json#locked_paths`, `build.json`, `external_deps.json`, `impact.json` and `aeom/` (from the edit tools, and best effort from Bash and PowerShell commands), deny `git commit --no-verify`, run fast checks after each code edit, and refuse to end a turn while the gate (`build.json#stop_stage`, default `fast`) is red. A planning step inside a build (a change the owner decided mid-slice) runs between `build_session.py pause --for <ESC/DIS/artifact id>` and `resume`, never by ending the session. While a background implementer works in the tree, `build_session.py delegate --sprint <id>` holds the Stop gate until `collect`.
- The gate runs cheap groups first, stops at the first red group, and reuses a check that was green on the same tree. Do not re-run a gate to "make sure": read the saved evidence. `--only-failed`, `--checks` and narrowed runs are never evidence for a transition.
- The acceptance suite (`.aeom/acceptance/`) is the definition of done. The build agent never edits it; only the evaluator records verdicts, via `acceptance.py mark` with evidence.
- Every external endpoint needs a real captured fixture (`check_fixtures.py`); never design against a guessed or reconstructed shape.
- Read the stack packs in `aeom/knowledge/gotchas/` named by the project's `build.json#stack_packs` before writing code. When a discovery freezes with a general lesson, append it to the matching pack.
- `implementation_complete` / `verification_passed` on a specification need green `build_gate.py` evidence from the project's `.aeom/evidence/`, run on the code the tree holds now (after any product edit, run the gate again; committing the same code is fine). Projects planned before AIP-007: run `retrofit_project.py` first.
- **Test selection (AIP-aeom-core-012, projects with `.aeom/impact.json`):** run locally only the e2e tests the change can break (`impact.py select`, a check with `"select": "impact"`). CI runs everything once per push, and a `"ci": true` check takes CI's result at `--stage full` and later. After every push run `impact.py ci-check`. A test CI failed that selection missed turns every gate red until it is triaged (`impact.py triage`). A `missing_link` is fixed by describing the link as a rule that `impact.py verify-fix` accepts, never by widening (`playbooks/implement.md` §2b).
- **Timing races** (`knowledge/recipes/ui-checks-playwright.md#settled`): a test waits for proof the app has settled (animations finished, the save's response, the stored value), never for a value that only looks stable. A sleep, a retry or a longer timeout is never the fix: `impact.py triage --cause env_timing` and `defects.py resolve` of a `test_race` refuse it. Before a PR, run `stability.py`: it repeats the e2e specs the branch can break, shared helpers included.
- The harness self-tests are `python aeom/tests/test_build_loop.py`, `python aeom/tests/test_aip011.py`, `python aeom/tests/test_aip012.py`, `python aeom/tests/test_probation.py`, `python aeom/tests/test_board.py`, `python aeom/tests/test_live_guard.py`, `python aeom/tests/test_imcp.py`, `python aeom/tests/test_prewrite.py` and `python aeom/tests/test_run_receipt.py`; run all nine after any change to `aeom/scripts/` or `aeom/hooks/`.
- Every change to the harness adds an entry to `aeom/CHANGELOG.md` in the same pull request: what a running build sees, what planning sees, what to do now. Running sessions learn of the change from that file.

Scripts require: `pip install pyyaml jsonschema`.
