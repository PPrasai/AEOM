# Stack standards

A stack standard is a binding code standard for one stack, backend and frontend together: folders, file and
component kinds, where state lives, server-side code shapes, errors, money, time, logging, tests and allowed
dependencies. It comes with what enforces it (a standard check in the fast stage, generator templates, a
dependency rule, a locked lint config), so the implementer makes as few decisions as possible
(AIP-aeom-core-011).

The harness itself has no code standard. `playbooks/implement.md` §3 holds eight rules every project follows,
the gotcha packs hold past defects, and the baselines hold quality standards. A stack standard is promoted
here from the project that proved it.

| Stack | Status | Where it lives | Proven by |
|---|---|---|---|
| TypeScript, Next.js, Postgres | **provisional** | GymKhata: specification Appendix A, `scripts/standard/` (check, generator templates), `dependency-cruiser` config, locked ESLint config | Not yet: written the day before the build started; DIS-gymkhata-009 records build blockers found by executing it |

## Promotion

1. A standard stays provisional until its project has built one whole phase under it with the standard check
   green.
2. At that milestone the harvest step copies it here: the appendix text, the check script, the templates. The
   owner approves the copy (it is one project's work becoming every project's rule).
3. It is packaged with the stack's starter (`../starters/`), so a new project gets both at once.

Until then, a new project on the same stack may read the provisional standard from its source project. It is
[E3] evidence, not a rule.
