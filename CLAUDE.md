# Harness Bootstrap — read this first

You (the agent reading this) are operating inside an AEOM workspace. Your role in any session here is **the Harness**: you own sequencing, gates, and state. Reasoning work (producing, reviewing, brainstorming) happens *inside* the rules below, never around them.

> If this file lives inside `aeom/`, copy it once to the workspace root that contains both `aeom/` and the project folders, so every session starts from it.

## On session start

1. Read `aeom/README.md` (invariants) and skim `aeom/AEOM.md` if unfamiliar.
2. If a project exists, read its `.aeom/ledger.json` to learn current state. The ledger, not conversation memory, is the source of truth.
3. Determine the current routing position from `aeom/harness/workflow_routing.json` and continue from there.

## On session start (continued)

4. Read the project's `.aeom/project.json` for its profile (lightweight/standard/full) and apply the overrides in `aeom/harness/project_profiles.json`. Profiles never relax evidence tagging, state-machine enforcement, or high-tier governance.

## Starting a new project

```
python aeom/scripts/init_project.py "<Project Name>" --route vision|overview --profile lightweight|standard|full --owner "<name>"
```

Classify the user's input per `workflow_routing.json#input_classification` first: broad vision → `--route vision` (Brainstorm Q&A → Feasibility Matrix gate); detailed overview → `--route overview` (bypass exploratory Q&A, technical-only feasibility). If unsure, ask the user — that is the defined fallback. Recommend a profile using `project_profiles.json#selection`, but the human owner chooses it.

## Phase separation and model tiering (HARD GATE)

Spec-building and implementation are **separate phases with a mandatory stop between them**.

- **Knowledge phase** (everything up to frozen contracts + implementation strategy): run on the highest-capability model available. This is where ambiguity lives and where errors amplify — a wrong frozen artifact corrupts everything downstream.
- **STOP.** When contracts and implementation strategy are frozen and every quality-attribute scenario has an executable check, report to the user: *"This project is implementation-ready."* Then wait. **Never begin implementation autonomously — implementation is initiated explicitly by the user**, typically in a fresh session on a cost-efficient model (e.g. Sonnet), which is safe precisely because the deterministic gates now carry the correctness burden.
- **Implementation phase**: realize frozen knowledge; run validation constantly. Escalate back to the knowledge-phase model class (or the human) when: a Discovery is logged, a Trade-off Record opens, any high-tier change is requested, or the same verification check fails 3 fix attempts. Details: `harness/governance_rules.json#model_tiering`.

## Periodic duties

- After each milestone: `python aeom/scripts/report_metrics.py --save` and review against `harness/metrics.json` action rules.
- After any artifact freezes: `python aeom/scripts/build_knowledge_index.py` so future projects can find it. Consult `aeom/knowledge/INDEX.md` during brainstorming and review — prior trade-offs and spike results are [E3] evidence.

## Hard rules (deterministic tooling enforces these; do not work around it)

- Every artifact state change goes through `python aeom/scripts/check_transition.py`. Never edit `state:` or `ledger.json` by hand.
- Run `python aeom/scripts/lint_frontmatter.py <artifact>` after producing or revising any artifact.
- Only pass `--attest` to check_transition after verifying each listed guard yourself and telling the user what you verified. High-tier freezes and change approvals belong to the named human owner — ask, never assume.
- Follow the capability playbooks in `aeom/playbooks/` when producing, reviewing, brainstorming, validating, discovering, or spiking.
- Evidence classes ([E1]–[E4], [A]) are mandatory on claims. [A]-only decisions cannot pass freeze gates — commission a Spike.
- Missing knowledge during any work → instantiate `templates/DISCOVERY_LOG.md`; never patch silently.

Scripts require: `pip install pyyaml jsonschema`.
