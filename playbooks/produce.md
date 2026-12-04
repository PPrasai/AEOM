# Playbook — Produce

**Purpose:** Create engineering artifacts (Architecture, Specifications, Contracts, Implementation, Documentation) that *realize prior decisions* — never invent the product mid-production.

## Preconditions (Harness enforces)
1. Every `depends_on` target is `frozen` or later.
2. The correct master mold from `templates/` is instantiated with valid front-matter (artifact ID assigned, tier set).
3. The Harness has assembled minimal deterministic context: the frozen upstream artifacts, applicable playbooks, and relevant prior institutional knowledge — nothing else.

## Procedure
1. Fill the mold section by section. Sections may not be deleted; `N/A` requires a reason.
2. Tag every claim with an evidence class. Untagged claims are moved to the artifact's Assumptions section — the freeze gate counts them.
3. When a decision point arises that upstream artifacts do not settle: **stop inventing.** Small and in-domain → record in the decision log with alternatives. Contested or cross-domain → escalate for a Trade-off Record. Missing knowledge → log a Discovery.
4. Self-check against the artifact's freeze-gate criteria before submitting (`draft → review` guards in the state machine).
5. Submit for review. Never self-approve; never edit state.

## Build-loop artifacts (AIP-aeom-core-007/008)
In the contracts phase, Produce also creates: the **acceptance suite** (`templates/ACCEPTANCE_SUITE.md` + `acceptance.json`, via `acceptance.py init`), the **build binding** (`.aeom/build.json`), and the **external reality manifest** (`.aeom/external_deps.json` with real captured fixtures). Acceptance items describe what a user observes, never implementation; they include unhappy paths (error, empty, rate-limited, partial) and interaction side-effects. Seal the suite before review.

## During revise cycles
- Address every open Issue by ID; each edit cites the Issue it resolves.
- Disputing an Issue is legitimate — record the dispute; conflicting reviewer positions escalate to a Trade-off Record.
- Bump patch version on resubmit.

## Anti-patterns
- Filling gaps with plausible invention instead of logging an assumption or Discovery.
- Producing architecture during Brainstorm, or relitigating frozen decisions during Produce.
- Writing content that cannot name its verification method.
