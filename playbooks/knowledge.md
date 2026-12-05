# Playbook — Knowledge Manager

**Purpose:** keep AEOM's institutional knowledge accurate, small and easy to retrieve, so each project learns
from the last. Adopted by AIP-aeom-core-011 (`governance_rules.json#roles.knowledge_manager`). Tool:
`python aeom/scripts/knowledge.py`.

**Write path:** any agent proposes. Only the Knowledge Manager writes. Only the owner promotes an entry to a rule.

## What an entry is

| Field | Content |
|---|---|
| Claim | One sentence stating the learning |
| Type | engineering, product, domain, user evidence, or process |
| Status | hypothesis, observed once, confirmed, or rule (also: expired, merged) |
| Evidence | The projects and artifacts it came from |
| Sample size | The number of independent projects behind it (computed) |
| Scope | Where it applies, and where it explicitly does not |
| Re-check date | When it must be revalidated or expire |
| Usage | Which agents cited it, and when (`knowledge/usage.jsonl`) |

Stack gotcha packs stay the form the implementer reads. Every pack line is also an entry
(`knowledge.py import-gotchas`), which adds the fields above.

## Consultation protocol (every agent)

- **Before work:** request a pack for your phase and list the entries you will apply.
  `knowledge.py pack --phase plan|implement|review|evaluate [--domain postgres,offline-sync] --project <slug> --by <you>`.
  A pack holds at most 12 entries. Never read the whole base.
- **During work:** ask again when you hit a discovery or an unfamiliar problem. Record what you used:
  `knowledge.py cite --entry KE-… --project <slug> --phase … --by <you>`.
- **After work:** propose anything new (`knowledge.py propose …`), and flag an entry that turned out wrong
  (`knowledge.py contradict …`, with the evidence).
- A discovery or finding that an existing entry already described is a **repeat mistake**: set `matches_entry`
  on it. Repeats are counted (`harness/metrics.json#repeat_mistakes`).

## What the Knowledge Manager does

| Trigger | Action |
|---|---|
| A proposal arrives | `knowledge.py proposals`, then `curate --accept`, `--merge-into KE-…` (same lesson, new evidence) or `--reject --why …` |
| A phase ends | Read the phase's discoveries, findings (`findings.py stats`), defects and review notes; propose what generalizes |
| Monthly, and at each project close | `knowledge.py expire-check`, then `knowledge.py report` for the owner |
| A contradiction is flagged | Settle it: narrow the scope, merge, or propose expiry. Never edit the claim silently |

Curation needs no approval. Promotion does: `knowledge.py promote --entry KE-… --owner "<name>" --said "<their words>"`.

## Guardrails (enforced by the tool)

- An entry backed by one project stays "observed once" and cannot become a rule.
- A contradicted entry cannot be promoted, and stays as written until it is settled.
- An entry not cited for two re-check cycles is proposed for expiry, never dropped silently. Retiring a rule is
  the owner's decision.
- The Knowledge Manager runs on the knowledge-phase model class, in a fresh context.
