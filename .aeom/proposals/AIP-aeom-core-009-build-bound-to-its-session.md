---
artifact_id: AIP-aeom-core-009
artifact_type: aeom_improvement_proposal
project: aeom-core
version: 0.1.0
state: draft
risk_tier: high
depends_on: ["AIP-aeom-core-006"]
supersedes: null
owners: ["Parikshit"]
open_questions_remaining: 0
---

# AEOM Improvement Proposal — A Build Is Bound to the Claude Session That Drives It

> Raised 2026-12-04 while planning GymKhata's next sessions [E2: owner asked that neither the build agent nor
> the planner be blocked]. Registered under the AIP-002 path.

## 1. Findings

1. **A planning session is held to another session's build gate.** The Stop hook finds an active build by
   globbing `*/.aeom/build_session.json` from the workspace root, the folder that both planning and build
   sessions run from. A planner working while a build is active would run that build's
   `build_gate --stage <stop_stage>` at every turn end, and could not finish a turn while the build is red
   [E1: `hooks/aeom_hook.py` `active_projects`, `stop`, read 2026-12-04].
2. **The post-edit fast checks follow the file, not the session.** Any session that edits a file matched by
   `fast_check_globs` in a project with an active build runs that project's fast gate [E1: `post`].

## 2. Change

| # | Where | Change |
|---|---|---|
| 1 | `hooks/aeom_hook.py` | `bind_owner`: the session that runs `build_session.py start/status/end` or `build_gate.py --project <p>` is written to `<p>/.aeom/build_owner.json`, and a later such command re-binds it (after a /clear or a resumed session). `build_session.py readiness` never binds. |
| 2 | same | `owned_elsewhere`: the Stop gate and the post-edit fast checks skip a project whose build belongs to another session. With no session id in the event or no owner on file, the old behaviour holds. |
| 3 | same | Rule 6 locks (locked paths, `build.json`, `external_deps.json`, `aeom/`) still apply to every session. `build_owner.json` is harness-written (rule 5). |
| 4 | `tests/test_build_loop.py` | Four checks: binding by `status`, no re-binding by `readiness`, the other session's stop allowed while the owner's is blocked, locks unchanged, the owner file is protected [E1: 76/76, 2026-12-04]. |

## 3. Residual

- Running a planner and a build at once still needs some discipline. The two share one product checkout, so
  planner files there make the tree dirty and `acceptance.py mark` refuses. The embedded-postgres runners
  share a port. A change request on a frozen artifact turns readiness red for the next `build_session.py
  start`. The GymKhata owner chose to run the build and the planner one at a time [E2, 2026-12-04].
  This change only removes the hook-level blocker [A: concurrent use is not exercised beyond the self-test].
