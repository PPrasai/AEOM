# scripts/ — deterministic Harness tooling

Each tool is deterministic: same inputs → same verdict, exit code 0/1, `--json` for machine-readable reports where applicable. These tools are what make "Deterministic Truth Before Reasoning" enforceable rather than aspirational.

**Dependencies:** Python 3.10+, `pip install pyyaml jsonschema`

## Implemented

| Tool | Purpose |
|---|---|
| `lint_frontmatter.py <artifact.md>...` | Validate artifact front-matter against `schemas/artifact_frontmatter.schema.json` plus ID-prefix/type coherence, self-dependency and duplicate checks. Master molds in `templates/` intentionally fail (empty IDs) — lint instantiated artifacts. |
| `check_transition.py --artifact <p> --trigger <t> --actor <who> [...]` | The only legal way to change artifact state. Verifies transition legality against the state machine, lints, enforces evidence/rationale requirements, checks ledger integrity and front-matter/ledger agreement, prints non-automatable guards as a checklist requiring `--attest`, then atomically appends the ledger entry and rewrites `state:`/`version:`. Handles the change_denied return-to-previous rule and version discipline (patch on resubmit, minor on change_approved). `--dry-run` to test legality. |
| `init_project.py "<Name>" --route vision|overview [--profile lightweight|standard|full] [--owner <name>] [--workspace <dir>]` | Scaffold `<workspace>/<project>/` with `src/` and `.aeom/` (ledger, `project.json` with route+profile, first artifact instantiated from the matching mold), then print the routing steps to follow. Default workspace: sibling of `aeom/`. |
| `report_metrics.py [--workspace <dir>] [--project <slug>] [--save]` | Compute the health metrics defined in `harness/metrics.json` from ledgers + artifact evidence tags. `--save` writes to `<project>/.aeom/metrics/<date>.json`. |
| `build_knowledge_index.py [--workspace <dir>]` | Index all settled artifacts (frozen/implemented/verified/superseded/rejected) across projects into `aeom/knowledge/index.json` + `INDEX.md`, so institutional knowledge is findable rather than write-only. |
| `acceptance.py init|validate|seal|mark|status|stale|recheck|evidence-check --project <dir>` | The acceptance suite (AIP-007): scaffold from the PO, validate coverage/placeholders/hash, seal before review, record evaluator verdicts with evidence and the git commit, report status, list PASSes made stale by a later change to their slice's files (`--stage done` is red while any exist). `evidence-check --file <doc>` lists evidence files a document names that do not exist; `mark --pass` refuses such a report. `mark --commit <sha>` records a verdict against the commit the evaluator judged; `recheck --since <sha>` lists the verdicts judged there that later changes reach (impact selection), for a narrow re-check after review fixes (implement.md §2d). |
| `build_gate.py --project <dir> --stage fast|full|capability|done` | Run the checks bound in `.aeom/build.json` cumulatively, plus acceptance and fixtures at the later stages; writes `.aeom/evidence/gate-*.json`. Required evidence for `implementation_complete`/`verification_passed` on a specification. AIP-011: cheap groups first and stop at the first red group (`--keep-going`), reuse of green results on an unchanged tree (`--no-reuse`), parallel checks, flaky retries, `--only-failed`, `--checks`, capability narrowing, timings for every run. |
| `build_session.py readiness|start|end|status|toolchain-proof|pause|resume|delegate|collect --project <dir>` | AIP-011: `toolchain-proof` runs init, smoke and the full stage on the scaffold; readiness requires it, the signed scope matrix, the cold reads and the locked specs for projects pinned to `aeom_rules >= 11`. Implementation readiness gate; session start (init, smoke, orientation, activates hook locks) and end (progress note; refuses a red gate without `--red-ack`). `pause --for <id>`/`resume`: a planning step inside a build without ending the session. `delegate --sprint`/`collect`: the Stop gate waits while a background implementer works. Readiness (and start, toolchain-proof) warns when `impact.json#ci` is configured but a full-stage e2e check lacks `"ci": true`, `"select": "impact"` or `{specs}`. |
| `check_fixtures.py validate|capture --project <dir>` | External reality manifest (AIP-008): refuse missing/reconstructed fixtures and missing runtime schemas; `capture` records a real HTTP response with provenance. |
| `retrofit_project.py --project <dir> | --all [--dry-run]` | Add build.json, external_deps.json, a draft ACC and progress.md to a project planned before AIP-007, without touching existing artifacts; lists remaining knowledge work. |
| `install_workspace.py [--workspace <dir>] [--dry-run]` | Install live pointer skills, the `@aeom/CLAUDE.md` import and the enforcement hooks (AIP-006). Idempotent. |
| `scope_matrix.py init|validate|card|signoff|status --project <dir>` | AIP-011. Who can do what to which thing: every role × thing × lifecycle event answered; renders the scope card; records the owner's sign-off, which the Product Overview freeze requires. |
| `cold_read.py record|status --project <dir>` | AIP-011. Records what a fresh implementer-class reader would have to guess, per slice; readiness needs a record with no open question made against the current plan. |
| `context_pack.py build|ids --project <dir>` | AIP-011. Builds the minimum context for one capability or slice from the ids it names; lists rules stated in more than one artifact. |
| `findings.py add|list|stats|forward|escalate|answer|correct --project <dir>` | AIP-011. The implementer's plan-correction log with root-cause classes, the forward pass at slice close, and owner escalations with their outcome. `answer` takes the owner from project.json; `correct` fixes the owner name on an answer already recorded (append-only). |
| `defects.py add|resolve|list --project <dir>` | AIP-011. QA defect log: severity, reproduction, clause violated. An open blocker turns every gate stage red; a major blocks its capability. `--kind test_race` resolves only with a `--fix-commit` that adds no sleep, retry or longer timeout. |
| `board.py snapshot|roadmap|ack|polled|due|where --project <dir>` | The owner board (`playbooks/owner_board.md`): builds the project's status document from its own state for the agent to write to the board page; keeps the roadmap and the trail of the owner's interventions in `.aeom/board/`; `due` says when the inbox was not read for 30 min (the Stop hook reminds). |
| `stability.py --project <dir> -- <e2e command prefix>` | Repeats each e2e spec the branch can break: changed specs and specs that reach a changed file, via `impact.py` or relative imports; above `--max-specs` 15 it asks for `--specs` or `--all` (default 5x, `--retries=0`) with `AEOM_CPU_THROTTLE=4` for the CPU-throttle fixture, under the heavy lock; saves `.aeom/evidence/stability-*.json`. Run before a PR. |
| `knowledge.py propose|curate|promote|contradict|pack|cite|expire-check|report|index|import-gotchas` | AIP-011. The Knowledge Manager's tool: curated entries with status, sample size, scope and re-check date; context packs; usage; expiry. |
| `lane.py run|status --project <dir>` | AIP-011. Background gate on one commit in its own worktree. Off unless `build.json#lanes.enabled`. |
| `knowledge_vcs.py init|snapshot|log --project <dir>` | AIP-011. Local git history for a project's `.aeom/` when the product repo does not track it; `check_transition.py` commits after each state change. |
| `starter.py snapshot|list|apply` | AIP-011. Keep a green walking skeleton per stack and copy it into a new project. |
| `imcp.py --root <dir> --actor <name> send|inbox|ack|status|watch` | Numbered letters between two agents that cannot call each other (`playbooks/multi_agent.md`). Never overwrites a letter, refuses to send while the peer has unacknowledged ones, refuses to acknowledge across a gap, reports what is unconfirmed or expired. Local files only; grants no authority. |
| `prewrite.py --project <root> [--checkout <dir>] [--expect <context>]` | Read-only: is a build session active, paused, ended or unknown, for a client without the hooks (`playbooks/prewrite.md`). Exit 0 is not permission to write. |
| `run_receipt.py --project <dir> [--build-id-file <marker>] -- <command>` | Records commit, uncommitted inputs and an optional build marker before and after a command run outside the gate, and says when they moved. Never gate evidence. |
| `aeom_lib.py` | Shared helpers (front-matter parsing, surgical scalar edits preserving comments, ledger lookup, semver bumps). Not a CLI. |

## Self-test

`python aeom/tests/test_build_loop.py` (add `AEOM_TEST_NETWORK=1` for a real capture) builds a throwaway project and exercises every rule above through the real scripts and the real hook launcher. `python aeom/tests/test_aip011.py` does the same for the AIP-011 tools and gate-runner behaviour; `test_aip012.py` for test selection; `test_probation.py` for the 2026-12-06 probation fixes; `test_board.py` for the owner board; `test_imcp.py` for letters between agents; `test_prewrite.py` and `test_run_receipt.py` for the two tools of that name.

## Planned

1. `validate_ledger` — full ledger audit: monotonic seq, every entry pair matches a legal transition, front-matter agreement across all artifacts, dependency-state invariants (depends_on targets frozen+).
2. `trace_check` — traceability: PO capabilities ↔ architecture sections ↔ contracts; PO constraints ↔ feasibility drivers; QA scenarios ↔ named deterministic checks.

## Example lifecycle

```bash
python aeom/scripts/init_project.py "Demo App" --route vision --profile standard --owner "Parikshit"
python aeom/scripts/lint_frontmatter.py demo-app/.aeom/VIS-demo-app-001.md
python aeom/scripts/check_transition.py --artifact demo-app/.aeom/VIS-demo-app-001.md \
    --trigger submit_for_review --actor parikshit --attest
python aeom/scripts/report_metrics.py --save
python aeom/scripts/build_knowledge_index.py
```
