---
artifact_id: ""            # e.g. "CON-<project>-001"
artifact_type: contract
project: ""
version: 0.1.0
state: draft
risk_tier: high            # Per the AS §7 contracts-plan row this realizes; never below it.
depends_on: []             # MUST reference the frozen Architecture Spec (+ any spike/discovery it binds).
supersedes: null
owners: []
---

# Contract — <Name> (`<component>` ↔ `<component>`)

> **MASTER MOLD — INSTRUCTIONS TO THE REASONING ENGINE** (AIP-aeom-core-005; codifies the
> conventions the opengov-atlas and finance projects converged on independently)
> 1. **Precondition:** the Architecture Spec this realizes must be `frozen`, and this contract
>    must map to a named row of its §7 contracts plan. State that row in the preamble below.
> 2. **Machine-validatable or it is not a contract.** The normative content is executable
>    artifact text: DDL that runs, JSON Schemas that compile, typed interfaces that type-check.
>    Prose explains; it never substitutes.
> 3. **Validate the PUBLISHED text.** The validation script must extract the schemas/DDL from
>    this file itself, so the checked content and the published content cannot drift. Run it
>    before `submit_for_review`; record raw results in the Validation section as [E1]. Include
>    seeded violations (each rejected with its failing path), not only happy-path samples.
>    Where the contract binds an external endpoint, validate against a **live** payload.
> 4. Every invariant/acceptance row names the deterministic check that will enforce it at the
>    `implemented → verified` gate. An invariant with no named check is an opinion.
> 5. Knowledge ported from a spike report is transcribed **verbatim with citation** — the frozen
>    report is the authority, never memory.
> 6. No section may be deleted. `N/A — <reason>` is challengeable in review.
> 7. **(AIP-aeom-core-008)** Every external call this contract makes is bound in §7 to a REAL
>    captured response (`fixtures/external/…`, declared in `.aeom/external_deps.json`), its error
>    responses, the runtime schema that parses it, and the visible failure behaviour. A shape
>    nobody has seen in a real response is an `[A]` claim and cannot freeze.

> Realizes AS §7 <row>. **Machine-validatable:** <one sentence: what executes/validates and where the [E1] results live>.

## 1. Scope & Representation Rules

<What crosses this boundary; exactness/encoding rules (e.g. integer minor units, decimal
strings never floats); what is explicitly out of scope.>

## 2. Normative Content (authoritative)

<The DDL / JSON Schema / typed interface blocks. These blocks are what the validation script
extracts and executes.>

## 3. Invariants (acceptance criteria — each names its deterministic check)

| ID | Invariant | Enforced by | Deterministic check |
|---|---|---|---|
| I-01 | | | |

## 4. Evolution & Compatibility

<Versioning rule for this contract's own format; what a breaking change requires
(change_requested, migration/fixture obligations); what may never change.>

## 5. Sample Instances (validate against §2)

<At least one complete instance per schema; these are the fixtures the validation script runs.>

## 6. Contract Validation (results — [E1], machine + date; recorded before submit_for_review)

| Run | What | Result |
|---|---|---|
| 1 | | |

Validation script: <path> (disposable; extracts §2/§5 from this file — no drift).

## 7. External Reality Binding & Failure Semantics (AIP-aeom-core-008)

| Endpoint id (external_deps.json) | Captured fixture (real) | Error fixtures | Runtime schema | Visible behaviour on 401/403/429/5xx/timeout/empty |
|---|---|---|---|---|
| | | | | |

<Or `N/A — this contract has no external calls`. Unknown enum values: state how they degrade
(shown as-is + logged, never dropped). Rate limits: state throttling/backoff. Own-API clients:
state how the client is generated or type-checked from §2.>

## 8. Review Log

| Date | Reviewer domain | Verdict | Issues raised (IDs) |
|---|---|---|---|
