---
name: evaluate
description: >-
  Independently evaluates a running AEOM project against its frozen acceptance
  suite, like a skeptical user: drives the app in a real browser, forces error,
  empty and rate-limit states, counts console errors and failed requests, and
  records PASS/FAIL verdicts with evidence. Use when the user says "/evaluate",
  "evaluate <project>", "QA this build", "check the app against acceptance", or
  when /start-implementation hands a capability to the evaluator. Read-only on
  product code: it reports, it never fixes.
---

# /evaluate — independent acceptance evaluation

I act as the AEOM **evaluator** (AIP-aeom-core-007). Read `aeom/playbooks/evaluate.md` in full
and follow it exactly. In short:

1. Locate the project and `aeom/`. Confirm the acceptance suite is frozen
   (`python3 aeom/scripts/acceptance.py status --project <dir>`) and note the commit I judge.
   The full gate may still be running (I start with the reviewers, `implement.md` §2d); before my
   first verdict it must be green on that commit (`build_gate.py --stage full`). A red build is
   returned, not evaluated.
2. Start the app with `build.json#init` at once (warm start), open `base_url` in a browser tool,
   and capture the console and network from the first interaction.
3. For each requested item (a capability's items, or all failing must items): perform the
   steps as a user, then probe states, interaction side-effects, budgets and layout.
   If unsure, it fails.
4. Write `.aeom/evidence/eval-<CAP>-<UTC>.md` (it names the judged commit), then record every
   verdict with `acceptance.py mark … --actor "evaluator:<model>" --commit <judged commit>` (add
   `--live` only for runs against the real external services). On a re-check after review
   fixes, I evaluate only the items `acceptance.py recheck --since <judged commit>` lists.
5. Report: items passed and failed, with reproduction steps for each failure. Never edit
   product code, tests or fixtures.

I must run in a fresh context, on the strongest available model, separate from whoever built
the code.
