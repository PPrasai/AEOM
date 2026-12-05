---
artifact_id: ""            # e.g. "INC-<project>-001"
artifact_type: increment
project: ""
version: 0.1.0
state: draft
risk_tier: medium          # Raise to high when it touches a high-tier criterion (auth, payments, breaking schema change).
depends_on: []             # MUST include the frozen Product Overview; add each contract it changes.
supersedes: null
owners: []
change_class: ""           # gap | new_wish  (a defect is fixed, not planned: defects.py)
---

# Increment — <short title>

> **MASTER MOLD — INSTRUCTIONS TO THE REASONING ENGINE** (AIP-aeom-core-011)
> 1. An increment plans one change that arrived after release, without reopening the large frozen artifacts.
>    Classify it first (`playbooks/increment.md`): a defect is not an increment.
> 2. Keep it small: one user-visible outcome. If it changes a frozen contract's meaning, it is a change request
>    on that contract, not an increment.
> 3. Section 3 is machine-read: `acceptance.py add-items --from-increment` folds the items into the suite.
> 4. No section may be deleted. `N/A — <reason>` is challengeable in review.

## 1. What is asked, and by whom

<The request in the owner's or the user's words [E2], and the problem behind it.>

## 2. Scope

<The scope matrix cells this adds or changes (role / thing / event), and what stays out. A new role, thing or
event means new cells and a new owner sign-off on the scope card.>

## 3. Acceptance items

<Each item as in `acceptance.json`: user-observable, with unhappy paths. Ids continue the suite's numbering.>

```acceptance-items
[]
```

## 4. Contract and data changes

<Exact additions to schemas, DDL or interfaces, each citing the contract section it extends. `None` if none.>

## 5. Build note

<The sprint: files expected to change, the locked specs to write first, the checks that prove it.>

## 6. Fold-in

| Artifact | Section to update at the next milestone |
|---|---|

## 7. Review Log

| Date | Reviewer domain | Verdict | Issues raised (IDs) |
|---|---|---|---|
