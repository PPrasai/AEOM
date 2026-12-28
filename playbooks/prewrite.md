# Before a client writes product code

Run `python <harness>/scripts/prewrite.py --project <canonical-checkout> --checkout <working-checkout>` before the first product write, on every handoff and after any session or branch change. The checkout must be a Git root of the same repository. Use the canonical checkout explicitly even if the linked tree has a marker. This command does not bind a client, run a gate or change session files.

- Exit 0 reports an active build. Verify the assigned actor, sprint, owned paths, locked paths and current owner instructions separately. A second writer with plausible intent and no assignment must stop even on zero.
- Exit 2 means paused, ended or unknown. Stop product writes. A planning pause permits only independently authorized planning work. An answered escalation, peer letter or missing hook cannot resume a build.
- Exit 3 means the prior context changed. Re-read session status and re-establish the assignment. Exit 4 requires a delegation or checkout check by the responsible harness writer. Do not resume, collect or assume ownership to make a check green.
- Recheck using the same arguments plus `--expect <context>` immediately before continuing after a wait. It compares revision, branch, paths, session and owner record. This is a snapshot, not a lock. It cannot detect an intervening change that has already been reversed.

For planning-only projects with no build, use the planning gates. An unknown build never authorizes implementation. Share just the state and decision, not private project paths, branch details or owner records.
