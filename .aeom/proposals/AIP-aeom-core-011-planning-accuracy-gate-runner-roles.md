---
artifact_id: AIP-aeom-core-011
artifact_type: aeom_improvement_proposal
project: aeom-core
version: 0.1.0
state: frozen
risk_tier: high
depends_on: ["AIP-aeom-core-006", "AIP-aeom-core-007", "AIP-aeom-core-010"]
supersedes: null
owners: ["Parikshit"]
open_questions_remaining: 0
---

# AEOM Improvement Proposal — Planning Accuracy, a Faster Gate Runner, QA and the Knowledge Manager

> Raised 2026-12-05 from a review of the harness against the GymKhata build and every project's discoveries.
> The owner approved the change list and asked for it in one release, not phased, with the Staff Engineer role
> deferred until its data is solid [E2: owner, session 2026-12-05]. Registered under the AIP-002 path.

## 1. Findings

All figures were read from the harness and the project folders on 2026-12-05 [E1] unless tagged otherwise.

1. **Plans freeze fast and do not hold.** GymKhata's median time from creating an artifact to freezing it is
   0.022 days (about 32 minutes), with 1.375 change requests per frozen artifact and 4.25 revision requests per
   first review [E1: `report_metrics.py`, GymKhata report 2026-12-05].
2. **Scope gaps found by the owner are the largest classified discovery group:** 8 of the 25 discoveries that
   carry a root cause (GymKhata 003–006 and 008, PetCare 015–017). 28 of 53 discoveries carry none [E1:
   discovery front-matter across projects].
3. **Gap analysis cannot find them.** `playbooks/discover.md` traces the Product Overview into the architecture,
   so it cannot find what the overview lacks. Autonomous planning froze the overview without the owner
   [E1: `governance_rules.json#autonomous_planning`, read 2026-12-05].
4. **Most plan corrections were uncounted.** GymKhata's implementer logged 170 findings by 18:00 on
   2026-12-05, with the build 42% done at 14:25; no metric read that log [E1: `IMPLEMENTATION_FINDINGS.md`,
   `report_metrics.py`].
5. **Readiness did not run the plan.** It checked that `build.json` held no "TODO" text and never ran a
   command. Slice 0 took 6.7 hours, with a full gate red on a package-manager flag and a missing generator
   [E1: `build_session.py`, GymKhata ETA log].
6. **Acceptance coverage was one must item per capability** [E1: `acceptance.py validate`].
7. **Frozen artifacts were too large to brief from:** one contract 653 KB, the architecture spec 203 KB
   [E1: file sizes].
8. **The gate runner wasted time.** 114 fast and 9 full runs took 4.4 hours. Six of the 9 full runs were red,
   at 21 minutes each on average. Contract and property checks (about a minute together) ran after about 15
   minutes of e2e. The `capability` stage re-ran every check of `full`. The template's Stop stage was `full`
   with a 1,700-second limit, and a full gate took 1,946 seconds [E1: saved gate evidence, `build_gate.py`,
   `aeom_hook.py`].
9. **Late evaluation cost a rework sprint:** 19 of 41 items failed the first slice-1 evaluation, most from an
   e2e helper that signed in through a shortcut real users never take [E1: ETA log; E3: Evolution Plan].
10. **Post-release change counts mixed wishes with misses.** PetCare's feature requests were logged as scope
    gaps found by the owner, so `escaped_defects` counted them [E1: DIS-petcare-015 to 017].
11. **No role owned QA or the knowledge base as a function,** and the harness had no backend baseline beside
    the UI one [E1: `governance_rules.json`, `knowledge/baselines/`].

## 2. Change

| # | Where | Change |
|---|---|---|
| 1 | `scripts/scope_matrix.py`, `schemas/scope_matrix.schema.json`, `check_transition.py`, `templates/PRODUCT_OVERVIEW.md`, `playbooks/brainstorm.md` | A scope matrix answers every role × thing × lifecycle event. The owner signs the rendered scope card; a Product Overview does not freeze without a current sign-off. Autonomous planning pauses there and nowhere else. |
| 2 | `scripts/acceptance.py`, `schemas/acceptance_suite.schema.json` | Coverage per in-scope cell, contract invariant and quality scenario (`scope_cells`, `invariants`, `qa`); a browser item states why it cannot be scripted (`judgement`). |
| 3 | `scripts/build_session.py` | `toolchain-proof` runs init, smoke and the full stage on the scaffold. Readiness requires it, the signed matrix, a cold read per slice and locked e2e specs. |
| 4 | `scripts/cold_read.py`, `scripts/context_pack.py`, `playbooks/cold_read.md` | A fresh implementer-class reader lists what it would have to guess, per slice, from a pack built by script; a contradiction review per capability. |
| 5 | `scripts/findings.py`, `scripts/report_metrics.py`, `harness/metrics.json` | Findings carry a root-cause class, are counted, and are applied forward at slice close. Owner escalations are logged with their outcome. New metrics; `escaped_defects` no longer counts planning-time scope gaps or new wishes. |
| 6 | `scripts/build_gate.py`, `schemas/build_config.schema.json`, `hooks/aeom_hook.py` | Cheap groups first and stop at the first red group; reuse of a green result on an unchanged tree or unchanged declared inputs; parallel checks; flaky retries recorded; `--only-failed`; capability narrowing; an `invariant` group; timings for every run; Stop stage default `fast`; `post_edit_checks` may name a subset; `git commit --no-verify` denied during a build. |
| 7 | `scripts/defects.py`, `playbooks/qa.md` | The QA role: three layers of checks and a defect log with severity. An open blocker turns every stage red. |
| 8 | `scripts/knowledge.py`, `playbooks/knowledge.md`, `knowledge/entries.json` | The Knowledge Manager role: curated entries with status, sample size, scope and re-check date; packs; usage; expiry. The 46 gotcha lines are imported. |
| 9 | `templates/INCREMENT.md`, `playbooks/increment.md`, `schemas/artifact_frontmatter.schema.json` | Change classes (defect, gap, new wish) and the increment path; `acceptance.py add-items`. |
| 10 | `scripts/lane.py`, `scripts/knowledge_vcs.py`, `scripts/starter.py`, `knowledge/baselines/backend-quality.json`, `knowledge/standards/`, `knowledge/starters/` | Background lanes and parallel sprints (off by default); local history for `.aeom/`; stack starters; a backend baseline whose 17 lines are proposed, not enforced; a provisional pointer to GymKhata's code standard. |
| 11 | `harness/governance_rules.json`, `harness/workflow_routing.json`, `CLAUDE.md`, skills, playbooks, templates | Decision rights, roles, defect severity, change intake and switches; routing steps C4a, C4b, I3a and the change-intake phase. |
| 12 | `scripts/aeom_lib.py`, `scripts/init_project.py` | `project.json#aeom_rules`: a new project is pinned to 11. A project planned earlier is not held to the planning gates until it raises the pin. |

## 3. Validation

- `python aeom/tests/test_build_loop.py`: 88 of 88 checks, unchanged from before the change [E1, 2026-12-05].
- `python aeom/tests/test_aip011.py`: 48 of 48 checks, covering every row of §2 that has code [E1, 2026-12-05].
- A project without the pin behaves as before: the first suite builds such a project and passes whole [E1].

## 4. Rollout and residual

- **One release, cut over at a slice boundary.** The hooks refuse edits to `aeom/` during a build session, so
  the merge lands between GymKhata slices. Slices 0 and 1 are the baseline (`harness/metrics.json`).
- **Each change has a switch** (`governance_rules.json#switches`); its effect is measured by switching it off.
- **Behaviour changes for existing projects:** group order and stop-on-red, result reuse, and the Stop stage
  default (`fast` where a project's `build.json` does not set it). A project that needs the old Stop gate sets
  `"stop_stage": "full"`.
- **Not done here:** the Staff Engineer role [E2: deferred by the owner]; a root cause for the 28 older
  discoveries (the metrics read `knowledge/discovery_classification.json` when it exists; frozen artifacts are
  not edited); a snapshot of GymKhata's slice 0 as a starter and a copy of its code standard (both are one
  project's code and need the owner's word before they enter this repository); token counts per item.
- **Unproven** [A]: that result reuse is safe for checks that read state outside the tree (mark such a check
  `"cache": false`); that one lane fits on the build machine beside the implementer; that a cold read by the
  implementer's model class finds most of what the build would. Each is tested on GymKhata slice 2 or the next
  project, and each can be switched off.
- **Backend baseline lines need the owner's approval one by one** before any is enforced
  (`governance_rules.json#baseline_governance`).

## 5. Review Log

| Date | Reviewer domain | Verdict | Issues raised (IDs) |
|---|---|---|---|
| 2026-12-05 | Harness | drafted | From the harness review against the GymKhata build; both self-tests green |
| 2026-12-05 | Parikshit (owner) | approve | Merged PR #1 and said "I approve and freeze the proposal." No separate specialist review round was run; the owner was offered one and chose to freeze. Running sessions learn of the change from `CHANGELOG.md`. |
