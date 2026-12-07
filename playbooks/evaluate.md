# Playbook — Evaluate (independent acceptance)

**Purpose:** Decide, as a skeptical user would, whether the running product meets its frozen
acceptance items. Adopted by AIP-aeom-core-007.

**Why a separate evaluator:** a model grading its own work is lenient — it finds a problem and
then talks itself into approving it. A separate evaluator with its own context and its own
instructions is far easier to make skeptical [E2: Anthropic, *Harness design for long-running
application development*, 2026]. Unit tests and curl checks alone missed features that did not
work end to end; driving a real browser as a user caught them [E2: Anthropic, *Effective
harnesses for long-running agents*, 2025].

## Independence (hard rules)

1. **Fresh context, knowledge-phase model class.** Never the implementer's context.
2. **Read-only on the product.** The evaluator does not edit product code, tests or fixtures.
   It reports; the implementer fixes.
3. **Use the app, don't read the code.** Verdicts come from operating the running product
   (browser automation: Playwright MCP, Claude in Chrome, the built-in browser, or Playwright
   scripts). Reading source is allowed only to *explain* a failure already observed.
4. **Only the evaluator records verdicts**, via `acceptance.py mark`, each with an evidence file.

## Procedure (per capability, or per item set)

1. Note the commit you judge (`git rev-parse HEAD`, on a clean tree) and write it at the top of
   the evidence report. You usually start together with the reviewers while the gate still runs
   (`playbooks/implement.md` §2d). Before your first verdict, confirm `build_gate.py --stage full`
   is green for that commit. If it is red, record nothing and return: do not evaluate a red build.
   A check already green on the same tree is reused, so this costs seconds after the
   implementer's green run (AIP-aeom-core-011).
2. Start the app (`build.json#init`) at once, while the gate runs (warm start), and open
   `base_url`. Open the browser console and network panel (or capture them in the script)
   **before** the first interaction.
3. For each acceptance item: perform the `steps` exactly as a user would, observe the `then`.
   Then probe around it:
   - **States:** force loading, empty, error (401/403/429/5xx/timeout via the recorded error
     fixtures or route interception) and partial data. Each must be visibly distinct. A blank
     area where data should be is a FAIL, never "probably still loading".
   - **Interaction side-effects:** after the click, check the *rest* of the view — selection,
     siblings, counts, layout (DIS-gov-graph-015/016).
   - **Budgets:** console errors and failed network requests during the item must not exceed
     `build.json#e2e_budgets` (default 0 / 0).
   - **Layout:** the screen matches its design reference, if the suite has one (DIS-petcare-004).
   - **Baseline sweep (UI projects, AIP-aeom-core-010):** cite the UQ id with every finding.
     - Run every screen you touch at 390 px, a tablet width and 1280 px, in every theme (UQ-01, UQ-02, UQ-06).
     - Rotate or resize across a breakpoint in the middle of a form (UQ-04).
     - Use the keyboard only, and note every time focus lands on `body` (UQ-10).
     - Turn on `prefers-reduced-motion` (UQ-13).
     - Go offline, then sync (UQ-25).
     - Force a failed write (UQ-19).
     - Look for stale errors or toasts after the state changes (UQ-20).
     - Run the label-in-name and hit-target recipes (UQ-08, UQ-09; `knowledge/recipes/`). axe alone is not enough.
4. Write the evidence: `.aeom/evidence/eval-<CAP>-<UTC>.md` with, per item: verdict, what was
   done, what was observed, console/network counts, screenshot paths. For failures: exact
   reproduction steps and the observed vs expected outcome.
5. Record each verdict: `python aeom/scripts/acceptance.py mark --project <dir> --item AC-… (--pass|--fail) --evidence .aeom/evidence/eval-….md --actor "evaluator:<model>" --commit <the commit you judged>`. Evaluate a committed tree: `mark` stores the judged commit with the verdict (HEAD without `--commit`), and a PASS whose slice's files change later is stale. `--commit` refuses a PASS whose report does not name that commit. Before the final `--stage done`, run `acceptance.py stale --project <dir>` and re-run every item it lists (DIS-gymkhata-009 P-9).
   **Re-check after review fixes (implement.md §2d):** evaluate only the items `acceptance.py recheck --since <the commit you judged>` lists; the others keep their verdict.
   `mark --pass` is refused while the tree has uncommitted or untracked product files: commit first (F-7).
   **Release pass (F-7, P-23):** shared files (message catalogues, shells) change in nearly every slice, so earlier
   evaluator-only verdicts go stale again and again. Do not chase them slice by slice. When the last slice is built,
   tag the release commit, then run **one** evaluator pass on that commit over every `evaluator_browser` item that
   `acceptance.py stale` lists, and record each verdict against it. Test-backed items need no re-run by hand when
   their check declares `covers` in build.json: `build_gate --stage done` exempts an item whose named test file a
   passing check ran in the same gate run.
   Items with `requires_live: true` additionally need one pass against the **real** external
   service (no mocks, no fixtures) recorded with `--live`.
6. Return the failing items and the evidence file to the implementer as its next task list.
7. **(AIP-aeom-core-011)** Log each failure as a defect with its severity, reproduction steps and the
   spec clause it violates (`defects.py add`, `playbooks/qa.md`). A blocker (data leak, security hole,
   payment error, data loss) stops the build: say so first, before the rest of the report.
8. **Use your own accounts and data.** Create test accounts inside the run and remove them after; never
   leave them in a database another check reads (shared state broke two specs in GymKhata slice 1).

**What is scripted is not judged by hand (AIP-aeom-core-011).** The evaluator's own items are the
`evaluator_browser` ones, each with a stated `judgement`. Everything a script can check is a locked
spec the gate already ran; the baseline sweep above is run from `knowledge/recipes/` scripts where one
exists, and by hand only for what no script covers.

## Calibration (the evaluator's bias must be toward FAIL)

- If you are unsure whether it passes, it fails. Write down why you were unsure.
- Found a problem? It stays a FAIL. Do not re-test until it passes by luck, and do not reason
  your way to "acceptable".
- "Works except for…" is a FAIL with a note, not a PASS with a note.
- Test what a real user would do next, not only the step list (double-click, back button,
  refresh, a second item, a long name, an empty input).
- A green unit suite is not evidence for an acceptance item.

## Anti-patterns

- Evaluating from the implementer's summary or the diff instead of the running app.
- Happy-path-only evaluation of an item whose category is `error_state` or `empty_state`.
- Marking against mocks an item that requires live verification (gov-graph's e2e suite mocked
  every route, which is how eight external-API defects reached the owner).
- Approving an item because the remaining issue "is outside this item": file it as a new
  Discovery (`found_by: evaluator`) instead of dropping it.

## Tuning the evaluator (owner + harness, between projects)

Read evaluator logs where its verdict differed from the owner's later judgement. Each
divergence becomes a calibration line in this playbook or a new acceptance item class. Escaped
defects (`harness/metrics.json#escaped_defects`) are the signal.
