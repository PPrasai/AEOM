---
artifact_id: AIP-aeom-core-005
artifact_type: aeom_improvement_proposal
project: aeom-core
version: 0.1.0
state: frozen
risk_tier: high
depends_on: []
supersedes: null
owners: ["Parikshit"]
open_questions_remaining: 0
---

# AEOM Improvement Proposal — Five Defects Observed During the `finance` Planning Run

> Applies the findings collected in `AEOM-IMPROVEMENT-SUGGESTIONS.md` (workspace root,
> 2026-07-19), on the owner's explicit session instruction: *"apply the aeom improvement
> suggestions"* [E2 — owner message, 2026-07-19]. Registered under the AIP-002 path.

## 1. Findings being applied (evidence in AEOM-IMPROVEMENT-SUGGESTIONS.md)

1. **`depends_on` state invariant declared but never enforced** — state machine invariant 4 exists; no tool checks it. Field proof: gov-graph's frozen PO depends on a draft VIS and nothing objected.
2. **Vision artifacts have no autonomous-planning path** — `autonomous_planning.scope` omits `vision`, and the reviewer matrix assigns visions only to the product reviewer while high-tier freeze demands an architecture co-sign that governance never staffs.
3. **SPIKE_REPORT "Spike code deleted on (date)" is unfillable** — deletion happens after freeze; frozen artifacts are immutable; both finance spikes have the cell permanently blank.
4. **No master mold for `contract`/`specification`** — the contracts phase's structure is transmitted by prior-project precedent, not templates; a fresh workspace would have nothing to imitate.
5. **`check_transition.py` asks attestation for a depends_on check it could compute** — same root cause as (1); fix is one query in an existing code path.

## 2. Changes (exact)

| # | File | Change |
|---|---|---|
| 1+5 | `scripts/check_transition.py` | New deterministic **dependency-state gate**, run after ledger load: on `freeze`, every `depends_on` target must be `frozen`/`implemented`/`verified` in the project ledger (hard refuse otherwise, including unregistered IDs); on `submit_for_review`/`resubmit`, refuse if any target is in `change_requested` (state-machine invariant 3) and WARN if a target is not yet frozen+. **Exemption:** `discovery` artifacts — their `depends_on` names the artifact they *observe*, which is legitimately often pre-freeze (e.g. DIS-finance-001 → draft AS); the invariant targets knowledge consumption, not commentary. The corresponding guard moves from attestation to AUTO_GUARDS. |
| 2 | `harness/governance_rules.json` | `autonomous_planning.scope` gains `vision` **with a stated condition** (`scope_conditions.vision`): autonomous freeze of a vision is valid only when the ingested source document carries an explicit owner approval stamp, cited as [E2] in the freeze entry (option (a) of the finding). Reviewer matrix: `architecture.reviews_artifact_types` gains `vision`, so the freeze authority no longer names a reviewer governance never assigns. |
| 3 | `schemas/artifact_state_machine.json` + `templates/SPIKE_REPORT.md` | New **bookkeeping self-loop** `frozen → frozen` on trigger `spike_code_deleted`, guards `[artifact_is_spike_report, spike_code_location_verified_deleted]`, authority `harness_auto_on_guards_green`. It records an event, not a state change — the frozen report is never edited. Template §5 row "Spike code deleted on (date)" becomes a pointer to the ledger event. Retroactive events logged for SPK-finance-001/002 (deleted this session, previously recorded nowhere machine-readable). |
| 4 | `templates/CONTRACT.md`, `templates/SPECIFICATION.md`, `scripts/aeom_lib.py` | Master molds codifying what finance and opengov-atlas converged on independently: mandatory **[E1] validation-results section** whose script reads the *published* artifact text (no spec/checked-content drift); every invariant names its deterministic check; the specification's slice table maps every PO capability with a deterministic slice DoD. `TEMPLATE_FOR_TYPE` gains both entries. |

## 3. Why this is safe

- Every change either **adds a refusal** (dependency gate), **adds a record** (spike event, templates), or **narrows an existing authority with a condition** (vision scope requires a stamp). No gate is weakened, no authority broadened without evidence.
- The `frozen → frozen` self-loop cannot move state; ledger atomicity and monotonic seq hold unchanged.
- The dependency gate is enforced go-forward only; the historical gov-graph violation stays visible as evidence rather than being rewritten.

## 4. Validation (results — [E1], this machine, 2026-07-19; recorded before freeze)

| Run | What | Result |
|---|---|---|
| 1 | Dependency gate — synthetic fixture (scratchpad test double, 5 cases): freeze w/ draft dep; freeze w/ frozen dep; submit w/ change_requested dep; discovery freeze w/ draft dep (exemption); freeze w/ unregistered dep | **refuse / allow / refuse / allow / refuse — 5/5 as specified** |
| 2 | Dependency gate — regression: dry-run `raise_change_request` on real SPEC-finance-001 (all deps frozen) exercises the changed code path without refusal | pass |
| 3 | `spike_code_deleted` self-loop executed for real: SPK-finance-001/002 (finance ledger seq 42/43) | events appended; frontmatter state unchanged (`frozen`); lint green |
| 4 | Consumers after JSON edits: lint_frontmatter, check_transition, report_metrics, build_knowledge_index | all run clean |
| 5 | New templates lint clean once id/project/owners placeholders are filled (as init tooling does) | pass (2/2) |

Validation script: scratchpad `aip005-validate/validate_gate.py` (disposable).

## 5. Review Log

| Date | Reviewer domain | Verdict | Issues raised (IDs) |
|---|---|---|---|
| 2026-07-19 | architecture | approve | none — every change adds a refusal, a record, or a stamp-conditioned narrowing; the dependency gate implements invariants the state machine already declared; the frozen→frozen event preserves report immutability; the templates codify structure two projects converged on independently rather than inventing new form. |
| 2026-07-19 | quality | approve | none — §4 runs are real executions, including a 5-case fixture covering both refusal and exemption branches and a live use of the new event trigger recorded in the finance ledger; templates verified through the same lint path init tooling uses. |
