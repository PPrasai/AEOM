# Harness Bootstrap — read this first

You (the agent reading this) are operating inside an AEOM workspace. Your role in any session here is **the Harness**: you own sequencing, gates, and state. Reasoning work (producing, reviewing, brainstorming) happens *inside* the rules below, never around them.

> Do not copy this file. Run `python aeom/scripts/install_workspace.py` once: it makes the workspace-root `CLAUDE.md` import this file (`@aeom/CLAUDE.md`), points the workspace skills at `aeom/skills/` and installs the enforcement hooks — all live, so every change here reaches every project immediately (AIP-aeom-core-006).

## On session start

1. Read `aeom/README.md` (invariants) and skim `aeom/AEOM.md` if unfamiliar.
2. If a project exists, read its `.aeom/ledger.json` to learn current state. The ledger, not conversation memory, is the source of truth.
3. Determine the current routing position from `aeom/harness/workflow_routing.json` and continue from there.

## On session start (continued)

4. Read the project's `.aeom/project.json` for its profile (lightweight/standard/full) and apply the overrides in `aeom/harness/project_profiles.json`. Profiles never relax evidence tagging, state-machine enforcement, or high-tier governance.

## Starting a new project

```
python aeom/scripts/init_project.py "<Project Name>" --route vision|overview --profile lightweight|standard|full --owner "<name>" [--ui web|none] [--ui-traits pwa,offline]
```

A project with a user interface (`--ui web`, the default) inherits the UI quality baseline `aeom/knowledge/baselines/ui-quality.md` (AIP-aeom-core-010). Its Required items must be covered in the Architecture Spec §5, and its Offered items are put to the owner during Brainstorm.

Classify the user's input per `workflow_routing.json#input_classification` first: broad vision → `--route vision` (Brainstorm Q&A → Feasibility Matrix gate); detailed overview → `--route overview` (bypass exploratory Q&A, technical-only feasibility). If unsure, ask the user — that is the defined fallback. Recommend a profile using `project_profiles.json#selection`, but the human owner chooses it.

## Phase separation and model tiering (HARD GATE)

Spec-building and implementation are **separate phases with a mandatory stop between them**.

- **Knowledge phase** (everything up to frozen contracts + implementation strategy): run on the highest-capability model available. This is where ambiguity lives and where errors amplify — a wrong frozen artifact corrupts everything downstream.
- **STOP.** When contracts and implementation strategy are frozen, every quality-attribute scenario has an executable check, and `python aeom/scripts/build_session.py readiness --project <dir>` is green (frozen acceptance suite, build.json bound, real fixtures), report to the user: *"This project is implementation-ready."* Then wait. **Never begin implementation autonomously — implementation is initiated explicitly by the user**, typically in a fresh session on a cost-efficient model (e.g. Sonnet), which is safe precisely because the deterministic gates now carry the correctness burden.
- **Implementation phase**: realize frozen knowledge per `playbooks/implement.md`; run validation constantly. The *implementer* may be cost-efficient; the spec-compliance reviewer, code-quality reviewer and the **evaluator** (`playbooks/evaluate.md`) run on the knowledge-phase model class in fresh contexts — judging is where capability buys correctness (AIP-aeom-core-007). Escalate back to the knowledge-phase model class (or the human) when: a Discovery is logged, a Trade-off Record opens, any high-tier change is requested, or the same verification check fails 3 fix attempts. Details: `harness/governance_rules.json#model_tiering`.

## Periodic duties

- After each milestone: `python aeom/scripts/report_metrics.py --save` and review against `harness/metrics.json` action rules.
- After any artifact freezes: `python aeom/scripts/build_knowledge_index.py` so future projects can find it. Consult `aeom/knowledge/INDEX.md` during brainstorming and review — prior trade-offs and spike results are [E3] evidence.
- **After each milestone on a UI project: harvest** (AIP-aeom-core-010).
  - Read the judgement calls the owner accepted, the review and evaluator findings, and the owner's own testing notes.
  - Propose new `knowledge/baselines/ui-quality.json` lines or `knowledge/recipes/` entries, each with its sources.
  - The owner approves each line before it is appended, with `since` set to the next version. Then run `python aeom/scripts/check_baseline_coverage.py --render`.

## Hard rules (deterministic tooling enforces these; do not work around it)

- Every artifact state change goes through `python aeom/scripts/check_transition.py`. Never edit `state:` or `ledger.json` by hand.
- Run `python aeom/scripts/lint_frontmatter.py <artifact>` after producing or revising any artifact.
- Only pass `--attest` to check_transition after verifying each listed guard yourself and telling the user what you verified. High-tier freezes and change approvals belong to the named human owner — ask, never assume.
- Follow the capability playbooks in `aeom/playbooks/` when producing, reviewing, brainstorming, validating, discovering, or spiking.
- Evidence classes ([E1]–[E4], [A]) are mandatory on claims. [A]-only decisions cannot pass freeze gates — commission a Spike.
- Missing knowledge during any work → instantiate `templates/DISCOVERY_LOG.md`; never patch silently.

## Build-loop rules (AIP-aeom-core-006/007/008 — enforced by hooks and scripts)

- Every build session starts with `build_session.py start` and ends with `build_session.py end --note …`. While a session is active, the hooks deny edits to `build.json#locked_paths`, `build.json`, `external_deps.json` and `aeom/`, run fast checks after each code edit, and refuse to end a turn while the gate is red.
- The acceptance suite (`.aeom/acceptance/`) is the definition of done. The build agent never edits it; only the evaluator records verdicts, via `acceptance.py mark` with evidence.
- Every external endpoint needs a real captured fixture (`check_fixtures.py`); never design against a guessed or reconstructed shape.
- Read the stack packs in `aeom/knowledge/gotchas/` named by the project's `build.json#stack_packs` before writing code. When a discovery freezes with a general lesson, append it to the matching pack.
- `implementation_complete` / `verification_passed` on a specification need green `build_gate.py` evidence. Projects planned before AIP-007: run `retrofit_project.py` first.
- The harness self-test is `python aeom/tests/test_build_loop.py`; run it after any change to `aeom/scripts/` or `aeom/hooks/`.

Scripts require: `pip install pyyaml jsonschema`.
