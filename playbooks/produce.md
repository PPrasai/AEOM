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

## One rule, one place (AIP-aeom-core-011)
State each rule once, in the artifact that owns it, under a stable id (CAP-, QA-, I-, AC-, SM-). Everywhere else, cite the id; do not restate the rule. A restated rule drifts, and the two versions become a contradiction the implementer finds mid-build. Ids are also what `context_pack.py` uses to cut a pack out of large artifacts: prose that names no id reaches no pack.

## Build-loop artifacts (AIP-aeom-core-007/008)
In the contracts phase, Produce also creates: the **acceptance suite** (`templates/ACCEPTANCE_SUITE.md` + `acceptance.json`, via `acceptance.py init`), the **build binding** (`.aeom/build.json`), and the **external reality manifest** (`.aeom/external_deps.json` with real captured fixtures). Acceptance items describe what a user observes, never implementation; they include unhappy paths (error, empty, rate-limited, partial) and interaction side-effects. Seal the suite before review.

**AIP-aeom-core-011 additions, contracts phase:**
- **Coverage is per scope cell, contract invariant and quality scenario.** Each acceptance item names what it proves (`scope_cells`, `invariants`, `qa`); a build.json check may name `invariants` and `qa` too. `acceptance.py validate` computes what is uncovered.
- **Scripted items are locked specs, written now.** Every item a script can check is `verify_by: e2e_test` with its spec file under `build.json#locked_paths`, driving the real user path (no sign-in shortcut). An `evaluator_browser` item states its `judgement`: why it cannot be scripted.
- **Sprint contracts are written now,** one file per sprint in `.aeom/sprints/`: the acceptance item ids (about six at most), the files expected to change, the tests written first. The build reads them; it does not write them.
- **The toolchain scaffold and its proof.** Create the scaffold the build starts from (manifest, configuration, gate scripts, empty layers; `starter.py apply` if a starter exists) and run `build_session.py toolchain-proof`. Every command in build.json must run green on it. This is build binding, not product code.
- **Cold read** every slice (`playbooks/cold_read.md`) before the specification freezes.

## During revise cycles
- Address every open Issue by ID; each edit cites the Issue it resolves.
- Disputing an Issue is legitimate — record the dispute; conflicting reviewer positions escalate to a Trade-off Record.
- Bump patch version on resubmit.

## Anti-patterns
- Filling gaps with plausible invention instead of logging an assumption or Discovery.
- Producing architecture during Brainstorm, or relitigating frozen decisions during Produce.
- Writing content that cannot name its verification method.
