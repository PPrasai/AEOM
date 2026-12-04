---
artifact_id: AIP-aeom-core-007
artifact_type: aeom_improvement_proposal
project: aeom-core
version: 0.1.0
state: frozen
risk_tier: high
depends_on: ["AIP-aeom-core-006"]
supersedes: null
owners: ["Parikshit"]
open_questions_remaining: 0
---

# AEOM Improvement Proposal — The Build Loop: Acceptance Suite, Independent Evaluator, Gates

> Applied on the owner's explicit session instruction (2026-11-23): *"Please add these
> improvements to the aeom. Ongoing projects should be able to use these improvements as soon
> as they are changed."* [E2]. Goal stated by the owner: functional, bug-free apps in the first
> shot. Registered under the AIP-002 path.

## 1. Findings

1. **Build-time defects come from places document review cannot reach.** gov-graph's 15 frozen
   discoveries: 8 external-API reality (DIS-003/004/005/007/010/012/013/014), 2 silent failures
   (006, 013), 3 UI interaction/state bugs (009, 015, 016), 1 under-delivery vs vision (011),
   2 environment (001, 002) [E1: knowledge/INDEX.md]. petcare adds a plan that never scheduled
   screens (DIS-004), a budget consumed by early slices (006) and a layout the owner rejected (007).
2. **The implementation phase had almost no machinery.** `start-implementation` was 78 lines
   against ~1,700 lines of planning machinery; "done" was not defined anywhere machine-readable;
   no one but the builder judged the build [E1: line counts, 2026-11-23].
3. **The model-tiering premise was untested.** "Cost-efficient models are safe because
   deterministic gates carry correctness" holds only if gates test the right things; the defects
   above passed every gate that existed [E1: findings 1–2].
4. **Metrics measured only the knowledge phase.** All six metrics in `metrics.json` read ledgers
   and evidence tags; none measured whether software worked [E1: metrics.json v1.0.0].
5. **External practice** [E2]: a separate evaluator driving the running app (Playwright) caught
   bugs a self-evaluating generator approved, and agreed "sprint contracts" defined done before
   coding (Anthropic, *Harness design for long-running application development*, 2026); a JSON
   feature list the coding agent may only flip `passes` on, an init script and an end-to-end
   smoke at every session start (Anthropic, *Effective harnesses for long-running agents*, 2025);
   fresh subagent per task with spec-compliance then code-quality review, TDD red-first (obra/
   superpowers); requirements turned into property-based tests (Kiro).

## 2. Changes (exact)

| # | File | Change |
|---|---|---|
| 1 | New artifact type `acceptance_suite` (ACC): `schemas/artifact_frontmatter.schema.json`, `schemas/state_ledger.schema.json`, `scripts/aeom_lib.py`, `templates/ACCEPTANCE_SUITE.md`, `templates/acceptance.json`, `schemas/acceptance_suite.schema.json` | Governed prose + sibling `acceptance.json` (items: capability, category incl. `error_state`/`empty_state`, EARS when/then, steps, verify_by, priority, requires_live, property). Spec part hashed into `suite_hash`. |
| 2 | `scripts/acceptance.py` (new) | `init` from PO §4 CAP ids; `validate` (schema, every CAP covered by a must item or deferred with reason, no invented CAPs, no TODO, error/empty items + a live item when external services exist, hash discipline); `seal` (draft/revise only); `mark` (frozen suite only, evidence file required, append-only log, ESCALATE on 3rd failure); `status`. |
| 3 | `scripts/build_gate.py`, `schemas/build_config.schema.json`, `templates/build.json` (new) | `.aeom/build.json` binds init, smoke, fast/full/contract/property/mutation/live checks, locked paths, budgets, stack packs. Cumulative stages fast → full → capability → done; evidence `gate-*.json`. |
| 4 | `scripts/build_session.py` (new) | `readiness` (frozen PO/AS/SPEC/CON, frozen valid ACC, build.json without TODO, real fixtures, no open blocking discoveries); `start` (activates hook locks, init, smoke, orientation, next capability); `end` (runs the gate; refuses red without `--red-ack`). |
| 5 | `scripts/check_transition.py`, `schemas/artifact_state_machine.json` | Auto guards: ACC enters review/freeze only if it validates and its seal matches; `implementation_complete` / `verification_passed` on a specification need GREEN gate evidence of stage full+/done. |
| 6 | `playbooks/implement.md`, `playbooks/evaluate.md` (new); `validate.md`, `discover.md`, `produce.md` | Session ritual, walking skeleton, per-capability sprint contract → fresh implementer (TDD red-first) → spec-compliance review → code-quality review → gate → independent evaluator; code rules derived from past discoveries; evaluator independence, procedure, calibration toward FAIL. |
| 7 | `knowledge/gotchas/*.md` (new) + `governance_rules.json#gotcha_governance` | Six stack packs seeded from gov-graph/petcare discoveries, each line citing its DIS id; appending is low-tier, rewording is an AIP. |
| 8 | `templates/DISCOVERY_LOG.md`, front-matter schema | `root_cause`, `found_by`, §6 "Lesson for the Harness". |
| 9 | `governance_rules.json#model_tiering` | Roles: implementer cost-efficient; spec reviewer, quality reviewer, **evaluator** at knowledge-phase class in fresh contexts; new preconditions and escalation triggers. ACC in reviewer matrix (product, quality, ux) and in autonomous-planning scope. |
| 10 | `workflow_routing.json` | Contracts phase steps C1–C5 (fixtures, ACC, build binding, readiness gate); implementation steps I0–I5. |
| 11 | `metrics.json`, `report_metrics.py` | Build metrics: `evaluator_first_pass_rate`, `acceptance_must_passing_share`, `escaped_defects` (the first-shot metric), `stop_gate_escalations`, `discovery_root_causes`; `harness_ablation` rule (remove one component per model generation, measure). |
| 12 | `scripts/retrofit_project.py` (new); skills `start-implementation` (rewritten), `start-project` (C2–C5), `evaluate` (new) | Ongoing projects: retrofit adds build.json (commands detected), external_deps.json, a draft ACC seeded from the PO and progress.md without touching existing artifacts; `/start-implementation` runs it automatically and routes the remaining work to the knowledge phase. |
| 13 | `tests/test_build_loop.py` (new) | Permanent harness self-test. |
| 14 | `AEOM.md` → v1.2 | Principles (Enforced Not Requested, Independent Judgement, Reality Before Shape, Harness Components Are Hypotheses), Evaluate capability, Build Loop section. **Not applied:** `AEOM.md` is read-only on the owner's machine (Windows denied the write); the full v1.2 text is at `.aeom/proposals/AEOM-v1.2-pending.md.txt` for the owner to apply. Operational rules do not depend on it. |

## 3. Why this is safe

- Every change adds a refusal, a record, or a role; none relaxes an existing gate. Verification
  gets *stricter* (gate evidence required), never looser.
- Existing frozen artifacts are untouched; retrofit only adds draft artifacts and config files,
  and the new readiness gate applies going forward.
- The acceptance suite is knowledge-phase work, governed like any artifact (review, seal, freeze,
  change request), so the build cannot redefine "done".
- Cost: the evaluator and reviewers run on the strong model. Anthropic's measurement — solo run
  $9 whose core feature did not work vs. harness $200 that produced a working game [E2] — is the
  trade being bought; `harness_ablation` keeps it honest.

## 4. Validation (results — [E1], device VM, 2026-11-23; recorded before submit)

Validation script: `tests/test_build_loop.py`.

| Run | What | Result |
|---|---|---|
| 1 | Acceptance suite: init seeds only PO §4 CAPs; validate refuses TODO, uncovered CAP, invented CAP, missing error/empty item, missing live item; passes a complete suite | 7/7 |
| 2 | Governance: unsealed ACC refused at submit; seal; draft→review→approved; freeze refused after items changed post-seal; freeze accepted when restored; mark refused before freeze and without evidence; ESCALATE on 3rd failure | 8/8 |
| 3 | Readiness green for a fully bound project; session start names next capability; end refuses red gate without `--red-ack`; end on green appends progress | 4/4 |
| 4 | Gates → transitions: implementation_complete refused without gate evidence, accepted with green full gate; done gate red while items fail, green when all must items pass incl. live; verification_passed refuses full-stage evidence, accepts done-stage evidence | 6/6 |
| 5 | Metrics: first-pass rate 0.667 from the acceptance log (2 of 3 items passed first time), must-passing share 1.0, 1 stop-gate escalation | pass |
| 6 | Retrofit: synthetic legacy project (commands detected from package.json, ACC created, PO untouched); dry run across all 6 workspace projects; real run on scratch copies of gov-graph (6 CAPs) and petcare (15 CAPs, from PO-petcare-002) — each lists exactly the knowledge work left | pass |
| 6b | `build_gate --stage fast` on the real gov-graph codebase with its retrofitted build.json (lint bound from package.json, run in place, read-only) | GREEN, 79 s |
| 7 | Regression: 92 existing artifacts lint PASS; report_metrics runs on all projects; check_transition dry-run unchanged | pass |
| 8 | Portability: jsonschema 3.2 on the device lacked `Draft202012Validator` and tried to fetch relative `$id` refs — fixed in `aeom_lib.validate_against` (validator_for + local refs) and re-run green | fixed |

## 5. Review Log

| Date | Reviewer domain | Verdict | Issues raised (IDs) |
|---|---|---|---|
| 2026-11-23 | architecture | approve | none — the loop adds one artifact type and four scripts that reuse the existing state machine, ledger and evidence model; roles extend model_tiering rather than fork it; retrofit is additive. |
| 2026-11-23 | quality | approve | none — each rule in §2 has a failing and a passing case in §4 executed through the real scripts; the two portability defects found during validation were fixed and re-run. Residual risk recorded: evaluator quality depends on its prompt — `playbooks/evaluate.md` §Tuning and `escaped_defects` are the feedback path. |
