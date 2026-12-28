# aeom/ — Global Engineering Operating Model Workspace

This workspace is the **master methodology and Harness configuration** for all projects in this organization. It teaches *how engineering is performed*. Individual projects define *what is being engineered*.

Specification: [AEOM.md](AEOM.md) (v1.1, Foundational Draft).

## Workspace Organization

This repository (`aeom`) acts as the core of a larger workspace structure. The typical workspace layout looks like this:

```text
aeom_workspace/
├── aeom/               # The core AEOM framework, methodology, and configuration (this repository)
├── [project-name]/     # Your actual engineered projects (e.g., gov-graph, opengov-atlas)
└── .claude/skills/     # Custom AI skills and playbooks for executing AEOM tasks
```

### Installing the harness into a workspace (live, no copies)

Run once from the workspace root (re-run after adding a skill to `aeom/skills/`):

```bash
python aeom/scripts/install_workspace.py
```

It points `<workspace>/.claude/skills/*` at `aeom/skills/*` (pointer skills, so improvements apply immediately), makes `<workspace>/CLAUDE.md` import `@aeom/CLAUDE.md`, and installs the enforcement hooks (`aeom/hooks/`) in the workspace settings and in every project's `.claude/settings.local.json`. Skills: `/start-project` (vision → buildable plan), `/start-implementation` (plan → verified software), `/evaluate` (independent acceptance run).

Projects planned before the build loop existed are brought up to date with `python aeom/scripts/retrofit_project.py --project <dir>` (or `--all`); `/start-implementation` runs it automatically.

## Layout

| Path | Purpose |
|---|---|
| `AEOM.md` | The Agentic Engineering Operating Model specification. Source of truth for methodology. |
| `templates/` | Master molds. On project initialization, the Harness copies the relevant templates into `<project>/.aeom/` to be filled out. Never fill out templates in place here. |
| `schemas/` | Machine-enforceable JSON Schemas: artifact lifecycle state machine, artifact front-matter contract, and per-project state ledger. |
| `harness/` | Harness configuration: workflow routing, governance rules (reviewers, risk tiers, approval authority, model tiering), project-scale profiles, and health metrics definitions. |
| `playbooks/` | Operating procedures for each engineering capability (Brainstorm, Produce, Review, Validate, Discover, Spike, Implement, Evaluate) and, since AIP-aeom-core-011, for QA, the Knowledge Manager, the cold read and increments; `multi_agent.md` for two agents from different clients on one project. |
| `scripts/` | Deterministic Harness tooling: `init_project`, `lint_frontmatter`, `check_transition`, `report_metrics`, `build_knowledge_index`. See `scripts/README.md`. |
| `knowledge/` | Generated institutional-knowledge index across all projects (`build_knowledge_index.py`), plus `knowledge/gotchas/` — stack lessons from past discoveries that the implementer and reviewers must read. AIP-aeom-core-011 adds curated entries (`entries.json`, `ENTRIES.md`, tool `scripts/knowledge.py`), the backend baseline, `standards/` and `starters/`. |
| `hooks/` | Claude Code hooks enforcing the hard rules deterministically (AIP-aeom-core-006). Installed live by `scripts/install_workspace.py`. |
| `tests/` | Harness self-tests (`python aeom/tests/test_build_loop.py`, `python aeom/tests/test_aip011.py`). |
| `CLAUDE.md` | Harness bootstrap read automatically by agent sessions. Imported (not copied) by the workspace-root `CLAUDE.md` via `install_workspace.py`. |

## How a project starts

1. The Harness classifies the initiating input per `harness/workflow_routing.json` (broad Vision Document vs. detailed Project Overview).
2. Templates are copied into the project's `.aeom/` directory; each copy receives YAML front-matter with a stable artifact ID.
3. Artifacts progress through the lifecycle defined in `schemas/artifact_state_machine.json`. All state changes are recorded in the project's state ledger (`schemas/state_ledger.schema.json`).
4. Approvals and conflict resolution follow `harness/governance_rules.json`; ceremony scales with the project profile (`harness/project_profiles.json`).

## Non-negotiable invariants

1. **Knowledge Before Code** — no implementation task starts unless its upstream artifacts are `frozen`.
2. **Evidence Before Opinion** — every claim in an artifact carries an evidence class; unsupported claims are recorded as assumptions and routed to Discovery or Spike.
3. **Deterministic Truth Before Reasoning** — where a linter, schema validator, test, or benchmark can decide, no reasoning engine may overrule it.
4. **Progressive Freezing** — changes to `frozen`+ artifacts occur only via the `change_requested` transition with governance approval. There is no informal path.
5. **Done is defined before code** — every project has a frozen acceptance suite; only an independent evaluator, operating the running product, records that an item passes (AIP-aeom-core-007).
6. **Implementation is user-initiated** — when knowledge is frozen and gates are green, the Harness reports "implementation-ready" and stops. A human starts implementation explicitly (typically on a cost-efficient model; see `harness/governance_rules.json#model_tiering`).
7. **The owner signs the scope** — user-facing scope is the owner's decision: the Product Overview freezes only after the owner signs the scope card, and a change after release is classified (defect, gap, new wish) before it is planned (AIP-aeom-core-011).
8. **Don't wait** — no agent idles on a blocker while a next task is unblocked; only the owner's freezes, high-tier approvals, merges and the implementation start wait for the owner. Rule `GOV-dont-wait` (`harness/governance_rules.json#dont_wait`).

## Evolving this workspace

Changes to anything in `aeom/` are **AEOM Improvement Proposals** (high-risk by governance default) and follow the same lifecycle as any artifact. Project-local discoveries stay in the project; only generalizable lessons are promoted here. Health metrics (`harness/metrics.json`) decide whether the methodology is actually compounding — a regressing metric triggers a proposal.
