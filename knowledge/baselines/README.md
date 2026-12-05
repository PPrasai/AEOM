# Baselines

A baseline is a set of quality standards that every project of a kind inherits **before** planning starts
(AIP-aeom-core-010). A gotcha pack is different: it records one build defect per line, after the fact, and only
the build reads it. A baseline is read at planning time, so its items become acceptance checks before any code
is written.

| Baseline | Applies when | Source of truth |
|---|---|---|
| `ui-quality` | `.aeom/project.json#ui` is an object (the project has a user interface) | `ui-quality.json`; `ui-quality.md` is the readable form |
| `backend-quality` (AIP-aeom-core-011) | `.aeom/project.json#backend` is an object (the project has server-side code) | `backend-quality.json`; `backend-quality.md` is the readable form. Every line starts as `proposed` and is not enforced until the owner approves it |

## How a project uses it

- **Init.** `init_project.py --ui web|none [--ui-traits pwa,offline]` writes
  `project.json#ui = {"baseline": <version>, "traits": [...]}`, or `false`. The version is pinned. A later
  baseline version does not turn a frozen project red; it is adopted at the project's next planning cycle.
- **Offered items.** Brainstorm Q&A puts each Offered item to the owner as a question. The answer goes into the
  PO as a §6 constraint: in, or out with the reason.
- **Required items.** Each one appears in the Architecture Spec §5, either as a QA scenario with a named check or
  as `UQ-nn N/A: <reason>`. For UQ-06 (themes), the reason must cite the owner's decision.
  - The lightweight profile requires only the items marked `"lightweight": true`.
  - Items with `"when": "pwa"` or `"when": "offline"` apply only if the project has that trait.
- **Enforced:** `scripts/check_baseline_coverage.py --project <dir>` runs:
  - inside `check_transition.py` when an Architecture Spec is approved or frozen;
  - inside `build_session.py readiness`.

  `--list` prints the items a project must cover.
- **Reviewed and evaluated.** The ux reviewer checks artifacts against the baseline, and a violated item is an
  Issue: "violates UQ-nn". The evaluator's baseline sweep cites UQ ids.

## How it grows

- **Harvest step, after each milestone.** The harness reads:
  - the judgement calls the owner accepted;
  - the review and evaluator findings;
  - the owner's own testing notes.

  From these it proposes new lines or recipes, each with its sources.
- **Adding a line:** medium tier. The owner approves it, and the harness appends it with `since` set to the new
  version. This needs no AIP (owner decision, 2026-12-05).
- **Rewording or removing a line, or moving it between Required and Offered:** an AIP.
- **Check recipes** live in `../recipes/`.
