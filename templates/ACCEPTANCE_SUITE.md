---
artifact_id: ""            # e.g. "ACC-<project>-001" — one live suite per project
artifact_type: acceptance_suite
project: ""
version: 0.1.0
state: draft
risk_tier: medium          # Raise to high when any covered capability is high-tier (auth, payments, PII).
depends_on: []             # MUST include the frozen Product Overview; add the contracts whose invariants items check.
supersedes: null
owners: []
suite_file: acceptance.json   # sibling data file; items live there, not in this prose
suite_hash: ""             # written by `acceptance.py seal`; never hand-edited
---

# Acceptance Suite — <Product>

> **MASTER MOLD — INSTRUCTIONS TO THE REASONING ENGINE** (AIP-aeom-core-007)
> 1. **This is the definition of done, written before code.** Every item is a user-observable
>    behaviour the build must exhibit. The build agent may never edit items; only the evaluator
>    records verdicts, via `acceptance.py mark`.
> 2. **Coverage is computed, not claimed.** Every PO §4 capability needs ≥1 `must` item, or an
>    entry in `deferred_capabilities` with a reason. `acceptance.py validate` enforces this.
> 3. **Test the unhappy paths users will actually hit.** For every data view: loading, empty,
>    error and partial states must be distinguishable (`empty_state` / `error_state` items). For
>    every external service: at least one error item (401/403/429/timeout) and one
>    `requires_live: true` item. Silent emptiness is a defect (DIS-gov-graph-006, -013).
> 4. **Write outcomes, not implementations.** "THEN the panel lists the account's votes with
>    conviction and amount", never "THEN useVotes() returns data". If only code inspection could
>    check it, it is not an acceptance item.
> 5. **Interaction state is where agents fail.** For every clickable element in a complex view,
>    add an item for what happens to the *rest* of the view when it is clicked (DIS-gov-graph-015,
>    -016). For every screen in the design, add an item that it exists in the designed layout
>    (DIS-petcare-004).
> 6. **Invariants become properties.** Where a contract invariant holds for all inputs (money
>    sums, ordering, idempotency, round-trips), use `verify_by: property_test` with a
>    `property` stated as FOR ALL … SHALL ….
> 7. Seal (`acceptance.py seal`) after the last edit and before `submit_for_review`. Once frozen,
>    the hash is checked on every verdict; weakening the suite requires `raise_change_request`.
> 8. **(AIP-aeom-core-011) Coverage is per scope cell, contract invariant and quality scenario.** Each item
>    names what it proves: `scope_cells` (SM ids), `invariants` (`CON-…#I-nn`), `qa` (QA ids). Every in-scope
>    cell needs a must item; every invariant and scenario needs an item or a named build.json check.
> 9. **(AIP-aeom-core-011) What a script can check is a locked spec, written now.** Use `verify_by: e2e_test`
>    with the spec file under `build.json#locked_paths`, on the real user path: no sign-in shortcut, no
>    test-only entry point for the flow under test. An `evaluator_browser` item states its `judgement`: why
>    it cannot be scripted.

> Realizes PO §4 capabilities as executable acceptance. **Machine-validatable:**
> `python aeom/scripts/acceptance.py validate --project <dir>`.

## 1. Scope & Coverage Summary

| Capability | Must items | Should items | Error/empty items | Live items | Scope cells covered | Deferred? |
|---|---|---|---|---|---|---|
| CAP-… | | | | | | |

## 2. Evaluation Protocol (how the evaluator runs these)

<Where the app runs (build.json#init, base_url), which browser tool, which items need real
external services, console/network budgets (build.json#e2e_budgets), and the evidence each
verdict must leave in `.aeom/evidence/`.>

<UI projects (AIP-aeom-core-010): the baseline sweep in `playbooks/evaluate.md` step 3 runs for each
capability, and every finding cites its UQ id.>

## 3. Deferred Capabilities (reason each)

<Mirror of acceptance.json#deferred_capabilities with the owner/evidence behind each deferral,
or `None`.>

## 4. Validation (results — [E1], machine + date; recorded before submit_for_review)

| Run | What | Result |
|---|---|---|
| 1 | `acceptance.py validate` | |
| 2 | `acceptance.py seal` | |

## 5. Review Log

| Date | Reviewer domain | Verdict | Issues raised (IDs) |
|---|---|---|---|
