---
artifact_id: AIP-aeom-core-003
artifact_type: aeom_improvement_proposal
project: aeom-core
version: 0.1.0
state: draft
risk_tier: high
depends_on: []
supersedes: null
owners: ["Parikshit"]
open_questions_remaining: 1
---

# AEOM Improvement Proposal — Autonomous Planning Mode

> **STATUS: DRAFT — NOT APPLIED.** High-tier AIP; freeze authority is the named
> human owner plus an architecture reviewer. This proposal is the governance
> basis the `aeom-knowledge-phase` skill checks for. Until it is adopted into
> `governance_rules.json`, that skill must stop at the first high-tier freeze
> rather than advance it.

## 1. Problem

The `aeom-knowledge-phase` skill is meant to run the entire knowledge phase
without a human pause at each gate, present one plan, and stop. But
`governance_rules.json` reserves every high-tier freeze (Product Overview,
Feasibility Matrix, Architecture, Contracts) for `named_human_owner_plus_architecture_reviewer`
and states that *no reasoning engine may approve a high-tier change* [E1:
governance_rules.json]. Under the unmodified rules a fully-autonomous knowledge
phase is illegal, and the skill would have to either stop at the first freeze or
fake an approval. Faking is unacceptable.

## 2. Decision (owner)

Move the human checkpoint **from each freeze to the plan→implementation
boundary**. The knowledge phase runs autonomously; the human's real review
happens once, on the presented plan; implementation remains explicitly
user-initiated. This trades per-artifact human oversight for a single,
whole-plan review — an owner's call about where oversight is most valuable, not a
removal of oversight.

## 3. Proposed change to governance_rules.json

Add an explicit, opt-in mode rather than weakening the default:

- New block `autonomous_planning`: `{ "enabled": true, "scope":
  ["product_overview","feasibility_matrix","architecture_spec","contract"],
  "human_gate": "implementation_initiation" }`.
- Extend `state_transition_authority.approved_to_frozen.high` with a
  `planning_mode` alternative: `["planning_mode_actor_on_owner_standing_authorization"]`,
  valid **only** when `autonomous_planning.enabled` and the artifact type is in
  `scope`.
- Unchanged and explicitly preserved: implementation stays user-initiated
  (`workflow_routing.json#phases.implementation`); deterministic gates still run
  and still outrank reasoning; evidence rules hold (`[A]`-only still cannot
  freeze — Spike instead); Discovery logging is untouched; the plan is presented
  for human review before any build.

## 4. Why this is not a blank check

The freezes still require every deterministic guard to pass and every claim to
carry evidence; only the *human signature* on knowledge-phase freezes is
deferred to the plan review. Implementation — the highest-blast-radius action —
keeps its full human gate. If the owner wants tighter control, they set
`autonomous_planning.enabled` to `false` and the skill reverts to pausing at each
freeze.

## 5. Open question

1. **Reviewer coverage:** with per-gate human review deferred, should the
   autonomous specialized reviews on high-tier artifacts be double-run on a
   second model family (per `review_calibration`) to bound correlated blind
   spots? Recommended yes for the first two projects. Owner's call. Blocking? No.

## 6. Path to acceptance

`review` (architecture + quality) → owner + architecture-reviewer signoff →
`frozen` → apply the §3 edits to `governance_rules.json`. Only then may
`aeom-knowledge-phase` advance high-tier freezes.
