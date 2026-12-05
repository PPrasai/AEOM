---
artifact_id: ""            # e.g. "SPEC-<project>-001"
artifact_type: specification
project: ""
version: 0.1.0
state: draft
risk_tier: medium
depends_on: []             # MUST reference the frozen Architecture Spec and every contract it sequences.
supersedes: null
owners: []
---

# Specification — Implementation Strategy

> **MASTER MOLD — INSTRUCTIONS TO THE REASONING ENGINE** (AIP-aeom-core-005)
> 1. **Precondition:** the Architecture Spec (§8 seed) and all contracts this sequences are
>    `frozen`. This document realizes AS §8; it does not relitigate architecture or stack.
> 2. **Every PO capability lands in exactly the slices that build it.** A capability assigned
>    nowhere is a plan hole; the product reviewer checks the trace.
> 3. **Every slice DoD is deterministic** — named QA checks, contract validation suites, greps.
>    "Slice done, tests later" is the anti-pattern this document exists to forbid.
> 4. Carry spike validity limits forward as named risks with tripwires, and state which slice
>    discharges each carried obligation (e.g. a live smoke named by a spike report).
> 5. Implementation is a **separate, user-initiated phase**. This document sequences it; it
>    never begins it.
> 6. No section may be deleted. `N/A — <reason>` is challengeable in review.
> 7. **(AIP-aeom-core-007)** Slice 0 is always the **walking skeleton**: the thinnest end-to-end
>    path through every layer, including one real external call, run exactly as production
>    runs. Every slice names the acceptance item ids (ACC) it must turn green; a slice's DoD
>    includes `build_gate.py --stage capability` for its capabilities.
> 8. **(AIP-aeom-core-007)** §5 has a machine-readable twin: `.aeom/build.json`
>    (`templates/build.json`). Every command, check, locked path and stack pack named in §5 is
>    bound there with no TODOs; `build_session.py readiness` refuses the project otherwise.

> Realizes AS §8. Sequences the build into verifiable slices, each ending green on named
> deterministic checks. Implementation is a **separate, user-initiated phase** (never begun here).

> 9. **(AIP-aeom-core-011)** Each slice is cut into **sprints** here, not during the build: one
>    contract per sprint in `.aeom/sprints/` (about six acceptance items at most, the files expected
>    to change, the tests written first). Sprints that share no file may be marked parallel-safe.
> 10. **(AIP-aeom-core-011)** The plan is run before it is called ready: the toolchain scaffold
>    exists and `build_session.py toolchain-proof` is green with the build.json bound in §5; every
>    slice has a cold read with no open question (`playbooks/cold_read.md`).

## 1. Ground Rules (carried from frozen artifacts)

<Port-from-report rules for spike-derived semantics; dependency-direction enforcement from
first commit; what needs no further spiking and why; stack recap with pointer to frozen FM
flip conditions.>

<UI projects (AIP-aeom-core-010): list the applicable UQ ids (`check_baseline_coverage.py --list`) as ground
rules. Before freeze, check every label and counted text in the copy tables against UQ-09 (label in name)
and UQ-18 (singular and plural).>

## 2. Build Order (capability slices → Definition of Done)

| # | Slice | Capabilities (PO §4) | Acceptance items (ACC) | Sprints (`.aeom/sprints/`) | Contracts | Slice DoD (deterministic) |
|---|---|---|---|---|---|---|
| 0 | Walking skeleton | — | smoke | 0.1 | | `build_gate.py --stage full` green; init + smoke run; live checks run once |
| 1 | | | AC-… | 1.1, 1.2 | | `build_gate.py --stage capability --capability CAP-…` green; whole e2e once at slice close |

<UI projects: each slice lists its screens and states. Each is rendered at the baseline widths and in every
theme (UQ-01, UQ-06), and the slice names the layout-fingerprint entries it replaces or adds (UQ-05).>

## 3. Definition of Done — `implemented → verified` (whole project)

<The single verify run's required outputs: every QA scenario green, contract validation suites
re-run inside the shipped build, evidence links for the ledger.>

## 4. Risks Carried Into Implementation (with owners and tripwires)

| Risk | Source | Tripwire during build |
|---|---|---|

## 5. Implementation Binding (repo, toolchain, and every named-but-undefined knob)

<The section that removes implementer ambiguity: repository location and layout, package
manager and versions, what "CI" concretely means for this project, a settings/configuration
registry giving every key named anywhere in the contracts a defined default, and any
convention (sign rules, fixture identities) a fresh implementation agent would otherwise
have to guess. If a knob is named in a frozen artifact but bound nowhere, bind it here.
Mirror every command and check into `.aeom/build.json` (init, smoke, fast/full/contract/
property/invariant/mutation/live checks, locked paths, e2e budgets, stack packs).
AIP-aeom-core-011: keep the fast stage to seconds (lint of changed files with a cache,
incremental typecheck); mark checks that share no port, database or file `parallel`; give a
check `inputs` when it reads only some files; give e2e a `capability_cmd` that runs the specs
tagged with one capability; `retry: 1` only on checks with a known timing risk. Record the
`toolchain-proof` result here as [E1].>

## 6. What Implementation Must NOT Do (governance boundary)

<Explicit prohibitions with the deterministic check that makes each a failing build.>

## 7. Review Log

| Date | Reviewer domain | Verdict | Issues raised (IDs) |
|---|---|---|---|
