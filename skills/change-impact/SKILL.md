---
name: change-impact
description: >-
  Runs only the tests a change can break, never the whole suite. Use any time you are
  about to run tests after a change: "run the tests", before a commit, at PR draft,
  at PR ready, after fixing a defect; and when asked "which tests does this change
  affect". Picks unit, database and e2e tests from the diff, says why each was
  picked, and records a miss when CI finds one the selection skipped, so the
  adapter improves over time.
---

# change-impact: run what the change can break

Full test runs are slow and too frequent. Run only the tests the diff reaches (AIP-aeom-core-012,
`playbooks/implement.md` §2b). The selection will sometimes miss a test. That is expected: record the
miss and fix the link (see "Evolving"). Do not run everything to be safe.

## Procedure

1. **Diff against the base.** Default base: `git merge-base HEAD origin/main` (use the repo's default
   branch if it is not `main`). Include the working tree and untracked files.
   `git diff --name-only <base>` plus `git ls-files --others --exclude-standard`.
   If the owner or a check names another base, use that.
2. **Unit and contract tests.** Use the runner's own related-files mode on the changed source files,
   for example `pnpm exec vitest related <files> --run` (jest: `--findRelatedTests`; pytest: the test
   files for the changed modules). Also run each test file the change itself edited or added.
3. **Database and RLS tests.** Only when the diff touches migrations, schema, policies, seeds or the
   files the project's DB tests read. Otherwise skip them and say so.
4. **E2e.** `python aeom/scripts/impact.py select --project <dir> --base <ref>` lists the specs the
   change reaches, each with its reason. Run exactly those, through the heavy lock, in the
   foreground: `python aeom/scripts/heavy.py run --label e2e --project <dir> -- <e2e command> <specs>`
   (`--format args` prints them ready to append). Never background it with `&`.
   If the project has no `.aeom/impact.json`, say so and run the e2e specs for the changed
   routes or features by name; do not run the whole suite.
   A changed file nothing accounts for makes `select` return every spec on purpose. Do not run
   them locally either: tell the owner which file was unaccounted for and fix the adapter (rule or graph),
   then re-select.
5. **Never run the whole suite** except (a) once before a merge to main, or (b) when the owner asks.
   Say plainly which of these applies when you do. At PR draft and PR ready, run the selection,
   not everything. A narrowed run is never transition evidence; the gate and CI own that.
6. **Report the selection** before running it (and again in the PR or session note):

   ```
   Base: <ref> (<n> files changed)
   unit  src/a.test.ts        related to src/a.ts (vitest related)
   unit  src/b.test.ts        edited in this change
   db    skipped              no migration, schema or policy changed
   e2e   tests/e2e/x.spec.ts  imports src/app/x/page.tsx (graph)
   e2e   tests/e2e/y.spec.ts  rule route-url: /settings
   not run: 41 e2e specs, 12 db tests (not reached)
   ```

   One line per test, with the reason. A missed test is then easy to diagnose later.

## Evolving: when the selection misses a test

A miss is a test that CI, or the pre-merge full run, failed and `select` did not pick.

1. After every push run `python aeom/scripts/impact.py ci-check --project <dir>`. It records misses.
2. Triage each with one cause and evidence: `impact.py triage --id M-001 --cause <c> --evidence "…" --actor <who>`.
   - `missing_link`: the change reached the test by a path the adapter does not model. Add a rule
     (or fix the graph command) that describes that link, then `impact.py verify-fix --id M-001`.
   - `flaky`, `spec_interference`, `environment`: fix the test or CI, not the adapter.
   - `env_timing`: fix the wait so the test waits for proof the app settled
     (`knowledge/recipes/ui-checks-playwright.md#settled`) and pass `--fix-commit <sha>`.
3. **Never** fix a miss by widening: no `widen`, `fallback`, `ignore`, `specs`, `support` or
   `guards` change, no rule that names the missed test, and no "run everything". `verify-fix` rejects these.
4. **Never** fix a timing failure with a sleep, `waitForTimeout`, a retry, `test.slow()` or a longer
   timeout. Triage refuses it.
5. Propose the lesson to the Knowledge Manager (`knowledge.py propose`).
