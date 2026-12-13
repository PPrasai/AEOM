# Playbook — Increment (a change after release)

**Purpose:** plan a new wish or a small gap in minutes, without reopening every large frozen artifact.
Adopted by AIP-aeom-core-011 (`governance_rules.json#change_intake`).

## 1. Classify first

Every owner change request starts with `python aeom/scripts/findings.py intake --project <dir> --kind gap|new_wish
--what "<their words>" (--lesson KP-… | --no-lesson "<why>") --actor <you>`. It records the class and the lesson
the planner should learn from it (rule: `governance_rules.json#change_intake.lesson`; how to write it:
`playbooks/knowledge.md`). A defect is recorded with `defects.py add` instead, which asks for the same.

| Class | Meaning | Route |
|---|---|---|
| Defect | The product breaks an acceptance item | `defects.py add`; fix; no increment |
| Gap | The plan missed something inside the frozen scope | A Discovery with `change_class: gap` and `found_in: release`; a small one may be planned as an increment |
| New wish | Outside the frozen scope | An increment with `change_class: new_wish` |

Only defects and gaps count against the method. New wishes are counted apart, so feature creep does not read
as poor quality (`harness/metrics.json#defects_and_gaps_per_100_items_after_release`).

## 2. Write the increment

Instantiate `templates/INCREMENT.md` as `INC-<project>-NNN` (`depends_on` the Product Overview). It holds the
problem, the scope cells it adds or changes, the new acceptance items as a JSON block, and the contract
changes. If it needs a new role, thing or lifecycle event, add the cells to the scope matrix and ask the owner
to sign the card again: user-facing scope is the owner's decision.

## 3. Review and freeze

Product and quality review (ux as well on a UI project). Medium tier, unless it touches a high-tier criterion
(auth, payments, schema-breaking change), where the high-tier rules apply unchanged.

## 4. Fold it in

1. `check_transition.py --trigger raise_change_request` on the acceptance suite, citing the increment.
2. After `change_approved`: `python aeom/scripts/acceptance.py add-items --project <dir> --from-increment <INC file>`.
3. `acceptance.py seal`, resubmit, re-freeze.
4. Write the locked specs for the new items, then build it as one sprint (`playbooks/implement.md`).

The Product Overview, architecture and contracts are updated at the next milestone, in one change request
each that cites every increment since the last one. Until then the increment is the authority for what it adds.
An increment that contradicts a frozen contract is not small: it is a change request on that contract.
