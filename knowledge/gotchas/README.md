# Stack gotcha packs

Prior projects' build defects, one line each, so the next implementer does not repeat them
(AIP-aeom-core-007, `governance_rules.json#gotcha_governance`).
Standards every UI project should meet from the start are not defects; they live in `../baselines/` and are
read at planning time (AIP-aeom-core-010).

- **Who reads them:** the implementer and the code-quality reviewer read every pack named in the
  project's `.aeom/build.json#stack_packs`; Discovery gap analysis (A2) scans all of them.
- **Who writes them:** when a discovery freezes with a lesson that generalizes beyond its
  project, the harness appends one line to the matching pack, citing the DIS id. Appending is a
  low-tier knowledge addition; rewording or deleting lines is an AIP.
- **Line format:** `- <rule, imperative> — <what went wrong> (DIS-<project>-NNN)`.
- A pack line is a review Issue when violated: "the code repeats DIS-x-NNN".
- **Every pack line is also a knowledge entry** (AIP-aeom-core-011): after appending a line, run
  `python aeom/scripts/knowledge.py import-gotchas`. The entry adds status, sample size, scope, re-check
  date and usage (`../ENTRIES.md`, `playbooks/knowledge.md`).

| Pack | Covers |
|---|---|
| `external-apis.md` | Third-party HTTP/RPC services: shapes, auth, limits, drift |
| `ui-interaction.md` | Selection, drill-down, graph/canvas views, layout coverage |
| `react-state.md` | React + client state stores (Zustand, React Query) |
| `offline-sync.md` | Local-first clients, sync protocols, schema evolution |
| `budgets.md` | Bundle / precache / performance budgets |
| `polkadot.md` | Polkadot / Substrate / Subscan specifics |
| `better-auth.md` | Better Auth sessions, account linking, hooks, verification |
| `postgres.md` | PostgreSQL locking, definer functions, RLS-adjacent grants |
