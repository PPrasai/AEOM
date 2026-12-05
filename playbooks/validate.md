# Playbook — Validate

**Purpose:** Establish engineering truth through objective, deterministic verification. Validation results outrank any reasoning-based judgement on the same question.

## Scope of deterministic checks
- **Knowledge artifacts:** front-matter lint (`schemas/artifact_frontmatter.schema.json`), required-section checks, evidence-tag coverage, dependency-state checks, ledger consistency (`schemas/state_ledger.schema.json`), state-transition legality (`schemas/artifact_state_machine.json`).
- **Contracts:** OpenAPI validation, schema validation, breaking-change diff against frozen versions.
- **Implementation:** unit/integration tests, compiler/type checks, linters, static analysis, security scanning, dependency audit, performance benchmarks against ARCHITECTURE_SPEC §5 targets.
- **Build loop (AIP-aeom-core-006/007/008):** all of the above are bound in `.aeom/build.json` and run by `scripts/build_gate.py` in cumulative stages — `fast` (after every code edit, via hook), `full` (Stop hook, every capability), `capability` (+ the capability's acceptance items), `done` (+ mutation testing, live checks against real services, every must item incl. live verification, real fixtures with runtime schemas). `acceptance.py validate`, `check_fixtures.py validate` and `build_session.py readiness` are deterministic precursors for the acceptance suite and the implementation phase.
- **Gate runner (AIP-aeom-core-011):** groups run cheapest first (fast, contract, property, invariant, full) and a run stops at the first red group; a check green on the same tree (or the same declared `inputs`) is reused, never at stage `done`; `parallel` checks run side by side; a pass on a re-run is recorded as flaky; `--only-failed`, `--checks` and `capability_cmd` runs are partial or narrowed and are never transition evidence; every executed check is timed in `.aeom/evidence/check_timings.jsonl`. An open blocker defect makes every stage red.
- **Planning gates (AIP-aeom-core-011, aeom_rules >= 11):** `scope_matrix.py validate` and the owner's sign-off; `acceptance.py validate` coverage per scope cell, invariant and scenario; `build_session.py toolchain-proof`; `cold_read.py status`.
- **Test strength:** mutation testing on core logic (Stryker, mutmut, …) measures whether the tests the build agent wrote actually fail when the code is wrong; property-based tests (fast-check, Hypothesis) check contract invariants across generated inputs. A green suite of weak tests is not evidence.

## Rules
1. Validation runs **before** reasoning-based review on the same artifact, every time (`workflow_routing.json` global rules).
2. A red deterministic result is a hard stop for the transition it guards. No reasoning engine and no reviewer may override it; the only paths are fix, or a governed waiver recorded in the ledger at the artifact's risk tier.
3. `implemented → verified` is granted by deterministic validation **only**. If a quality-attribute scenario has no executable check, the gap itself is a blocking finding — create the check or the artifact stays `implemented`.
4. Every validation run links its evidence (reports, logs) into the ledger entry it supports. `implementation_complete` and `verification_passed` on a specification require a GREEN `build_gate` evidence file (`.aeom/evidence/gate-*.json`, stage full+ / done); `check_transition.py` refuses otherwise.
5. Acceptance verdicts are recorded only by the independent evaluator (`playbooks/evaluate.md`) through `acceptance.py mark`, each with an evidence file. Mocked end-to-end runs never satisfy a `requires_live` item.

## Anti-patterns
- "The tests are probably fine" — running validation is never optional where a check exists.
- Writing quality-attribute scenarios (ARCHITECTURE_SPEC §5) that no tool can measure.
- End-to-end suites that mock every external route and are then cited as proof the integration works (gov-graph).
- Treating a green scanner as proof of absence — deterministic tools bound, not exhaust, their domain; note residual risk for the reviewer.
