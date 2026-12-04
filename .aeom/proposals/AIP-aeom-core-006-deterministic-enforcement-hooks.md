---
artifact_id: AIP-aeom-core-006
artifact_type: aeom_improvement_proposal
project: aeom-core
version: 0.1.0
state: frozen
risk_tier: high
depends_on: []
supersedes: null
owners: ["Parikshit"]
open_questions_remaining: 0
---

# AEOM Improvement Proposal — Deterministic Enforcement via Hooks, Installed Live

> Applied on the owner's explicit session instruction (2026-11-23): *"Please add these
> improvements to the aeom. Ongoing projects should be able to use these improvements as soon
> as they are changed."* [E2 — owner message]. Registered under the AIP-002 path.

## 1. Findings

1. **The hard rules are requests, not checks.** `CLAUDE.md` says "never edit `ledger.json` or
   `state:` by hand", "run lint after every artifact", "never work around tooling" — but nothing
   stops an agent that doesn't follow the instructions, except `check_transition.py` when it is
   eventually called [E1: CLAUDE.md "Hard rules"; no hook config exists in the workspace]. This
   contradicts the Deterministic Truth Before Reasoning principle as applied to the harness itself.
2. **Improvements never reached ongoing projects.** Skills were copied from `aeom/skills/` into
   `<workspace>/.claude/skills/` (README "Using the Skills" step 1), and `CLAUDE.md` was meant to be
   copied to the workspace root. On 2026-11-23 the workspace root had **no** `CLAUDE.md` at all, and
   the skills were July copies [E1: workspace listing]. Every AIP since then reached projects only if
   someone re-copied.
3. **Nothing prevents finishing on a broken build.** An agent can end its turn with failing tests;
   the only stop is its own judgement [E1: no Stop-time check exists].

## 2. Changes (exact)

| # | File | Change |
|---|---|---|
| 1 | `hooks/aeom_hook.py`, `hooks/run.sh` (new) | One dispatcher for Claude Code `PreToolUse`/`PostToolUse`/`Stop`. **Pre** denies: ledger writes; edits to artifacts in frozen/implemented/verified/superseded/rejected; hand edits of a `state:` line; new artifacts created outside `draft`; edits to `acceptance.json` once its ACC left draft/revise; hand-written harness evidence (`gate-*.json`, `acceptance_log.jsonl`, `build_session.json`); and, during an active build session, edits to `build.json#locked_paths`, `build.json`, `external_deps.json` and `aeom/`. Bash: pattern-based denial of ledger/state/acceptance rewrites (best-effort, documented). **Post** lints edited artifacts and runs `build_gate --stage fast` after code edits in an active session, feeding failures back as a block. **Stop** refuses to end a turn on a red gate during an active session; after 3 consecutive blocks it allows the stop, writes `stop-gate-red-*.json` evidence and announces escalation (matches `model_tiering` "3 failed attempts"). Errors fail **open** and are logged; no third-party imports. `run.sh` picks python3/python/py so it works under Git Bash on Windows. |
| 2 | `scripts/install_workspace.py` (new) | Installs hooks into `<workspace>/.claude/settings.json`, every project's `.claude/settings.local.json` and `aeom/.claude/settings.local.json`; the hook command walks up from the session directory to find `aeom/hooks/run.sh` (no absolute paths; backslashes normalised). Replaces copied skills with **pointer skills** that read `aeom/skills/<name>/SKILL.md` live (backs up a non-pointer original). Makes the workspace `CLAUDE.md` import `@aeom/CLAUDE.md`. Idempotent; preserves unrelated settings. |
| 3 | `harness/governance_rules.json` | New `enforcement` section: layers (hooks + scripts), failure policy (hooks fail open, scripts fail closed), known limits. |
| 4 | `CLAUDE.md`, `README.md` | "Copy this file" replaced by "run install_workspace.py"; build-loop rules section; layout rows for `hooks/` and `tests/`. |

## 3. Why this is safe

- Every hook rule mirrors a rule that already existed in `CLAUDE.md`, the state machine or the new
  AIP-007/008 scripts; hooks add no authority and relax nothing. They only make the existing rules
  fire *earlier* (at the edit, not at the next transition).
- Fail-open hooks cannot brick a session; the scripts — which fail closed — re-check the same rules
  at every transition, so a broken or absent hook never makes governance weaker than before.
- Pointer skills remove drift; they do not change what any skill does.
- Known limits are stated, not hidden: Bash detection is pattern-based; hooks run only where Claude
  Code loads the settings (other surfaces rely on the scripts).

## 4. Validation (results — [E1], device VM, 2026-11-23; recorded before submit)

Validation script: `tests/test_build_loop.py` (permanent self-test; 57 offline checks + 1 network).

| Run | What | Result |
|---|---|---|
| 1 | Pre hook, 18 cases: ledger edit / frozen artifact / state-line edit / artifact born frozen / frozen acceptance.json / hand-written gate evidence / `sed -i` on ledger / redirect rewriting state → **deny**; draft body edit / harness script touching ledger / reading ledger / locked path outside session / product code in session → **allow**; locked path, build.json, aeom/ during session → **deny** | 18/18 as specified |
| 2 | Post hook: green fast check silent; red fast check blocks with the tool output (`TS2322` surfaced); artifact lint failure blocks | 3/3 |
| 3 | Stop hook: red gate blocks ×3, 4th allowed with `ESCALATED` message + evidence file; session found from workspace root; green resets counter | 4/4 |
| 4 | Installer: writes hook settings; idempotent (no duplicate entries on re-run); installed command locates `aeom/hooks/run.sh` from a project dir with POSIX and with backslash `CLAUDE_PROJECT_DIR` | 4/4 |
| 5 | Regression: all 92 existing artifacts across the workspace lint PASS under the extended schema; `check_transition --dry-run` on SPEC-finance-001 unchanged | pass |
| 6 | Defect found and fixed during validation: hook rule for `aeom/` edits keyed on the edited file's project (none) instead of the session's — fixed to check active sessions from the event cwd | re-run green |

## 5. Review Log

| Date | Reviewer domain | Verdict | Issues raised (IDs) |
|---|---|---|---|
| 2026-11-23 | architecture | approve | none — hooks are a second enforcement layer over unchanged authorities; fail-open/fail-closed split keeps the scripts authoritative; live pointers remove the copy-drift that kept AIPs from reaching projects. |
| 2026-11-23 | quality | approve | none — §4 runs are real executions of the installed launcher (`sh run.sh`) with Claude Code hook payloads, including the Windows path form; limits (Bash heuristics, surfaces without hooks) are recorded rather than claimed away. |
