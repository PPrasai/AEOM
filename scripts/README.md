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
| `aeom_lib.py` | Shared helpers (front-matter parsing, surgical scalar edits preserving comments, ledger lookup, semver bumps). Not a CLI. |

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
