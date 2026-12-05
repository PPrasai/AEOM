---
artifact_id: ""            # e.g. "DIS-<project>-014" — one record per discovery
artifact_type: discovery
project: ""
version: 0.1.0
state: draft
risk_tier: ""              # Set by triage: tier of the artifact the discovery impacts.
depends_on: []             # Artifact(s) the discovery invalidates or extends.
supersedes: null
owners: []
discovered_during: ""      # capability + task, e.g. "implement:CAP-003"
implementation_paused: false   # true ⇒ Harness has halted the affected implementation loop
root_cause: ""             # AIP-007: external_api_reality | silent_failure | ui_interaction_state | scope_gap |
                           #          environment | spec_error | performance_budget | compatibility | other
found_by: ""               # AIP-007: planning | implementer | reviewer | evaluator | owner | production
                           #          (owner/production = escaped the build loop; counted in metrics)
change_class: ""           # AIP-011: defect | gap | new_wish  (a new wish is not a miss; counted apart)
found_in: ""               # AIP-011: planning | build | release
matches_entry: ""          # AIP-011: KE-nnnn if a knowledge entry already described this (a repeat mistake)
---

# Discovery — <short title>

> **MASTER MOLD — INSTRUCTIONS TO THE REASONING ENGINE**
> A Discovery is logged the moment implementation or planning encounters knowledge that upstream artifacts lack. Rules:
> 1. **Never patch silently.** Working around a missing requirement in code without logging it is the primary failure mode AEOM exists to prevent.
> 2. If the affected upstream artifact is `frozen`+, this Discovery is the evidence attached to its `change_requested` transition.
> 3. Distinguish fact from proposal: §2 is what was *observed* (evidence-tagged), §4 is what you *suggest* — governance decides.
> 4. **(AIP-aeom-core-007)** Classify `root_cause` and `found_by`. If it was found by the owner or in production, §6 must name the acceptance item class that would have caught it, and the item must be added to the suite (via change request if the ACC is frozen).

> 5. **(AIP-aeom-core-011)** Classify `change_class` and `found_in`. A small plan gap the implementer may decide
>    alone inside a frozen contract is a finding (`findings.py add`), not a Discovery. Propose the lesson to the
>    Knowledge Manager (`knowledge.py propose`).

## 1. What Was Being Attempted

## 2. What Was Discovered (observed facts only, evidence-tagged)

## 3. Impacted Knowledge

| Artifact ID | Section | Nature of impact (missing / wrong / incomplete) | Blocking? |
|---|---|---|---|

## 4. Proposed Knowledge Update

## 5. Governance Triage (Harness/authority completes)

| Field | Value |
|---|---|
| Risk tier assigned | |
| Action (update artifact / spike / accept & document / reject) | |
| change_requested raised on | |
| Implementation resume condition | |

## 6. Lesson for the Harness (AIP-aeom-core-007)

| Field | Value |
|---|---|
| Generalizable lesson (one line, imperative) | |
| Gotcha pack it belongs to (`aeom/knowledge/gotchas/<pack>.md`), or `project-only` | |
| Acceptance item class that would have caught it earlier | |
| Appended to pack on (date) | |

## 7. Review Log

| Date | Reviewer domain | Verdict | Issues raised (IDs) |
|---|---|---|---|
