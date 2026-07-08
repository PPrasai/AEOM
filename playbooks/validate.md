# Playbook — Validate

**Purpose:** Establish engineering truth through objective, deterministic verification. Validation results outrank any reasoning-based judgement on the same question.

## Scope of deterministic checks
- **Knowledge artifacts:** front-matter lint (`schemas/artifact_frontmatter.schema.json`), required-section checks, evidence-tag coverage, dependency-state checks, ledger consistency (`schemas/state_ledger.schema.json`), state-transition legality (`schemas/artifact_state_machine.json`).
- **Contracts:** OpenAPI validation, schema validation, breaking-change diff against frozen versions.
- **Implementation:** unit/integration tests, compiler/type checks, linters, static analysis, security scanning, dependency audit, performance benchmarks against ARCHITECTURE_SPEC §5 targets.

## Rules
1. Validation runs **before** reasoning-based review on the same artifact, every time (`workflow_routing.json` global rules).
2. A red deterministic result is a hard stop for the transition it guards. No reasoning engine and no reviewer may override it; the only paths are fix, or a governed waiver recorded in the ledger at the artifact's risk tier.
3. `implemented → verified` is granted by deterministic validation **only**. If a quality-attribute scenario has no executable check, the gap itself is a blocking finding — create the check or the artifact stays `implemented`.
4. Every validation run links its evidence (reports, logs) into the ledger entry it supports.

## Anti-patterns
- "The tests are probably fine" — running validation is never optional where a check exists.
- Writing quality-attribute scenarios (ARCHITECTURE_SPEC §5) that no tool can measure.
- Treating a green scanner as proof of absence — deterministic tools bound, not exhaust, their domain; note residual risk for the reviewer.
