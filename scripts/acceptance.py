#!/usr/bin/env python3
"""acceptance — the acceptance suite: AEOM's machine-readable definition of done.

Implements AIP-aeom-core-007. One ACC artifact per project (governed prose:
purpose, coverage, review log) plus its data file acceptance.json (the items).
The items are written in the knowledge phase, frozen with the ACC, and executed
by an independent evaluator during the build. The build agent never edits them.

Usage:
    python acceptance.py init     --project <dir>                 # scaffold ACC + acceptance.json from the PO
    python acceptance.py validate --project <dir> [--json]        # schema, coverage, hash, placeholders
    python acceptance.py seal     --project <dir>                 # write suite_hash into the ACC (draft/revise only)
    python acceptance.py mark     --project <dir> --item AC-001 (--pass|--fail)
                                  --evidence <path> --actor <who> [--live] [--notes <text>] [--commit <sha judged>]
    python acceptance.py status   --project <dir> [--capability CAP-001] [--require-live] [--json]
    python acceptance.py stale    --project <dir> [--json]        # PASSes older than a later change to their slice
    python acceptance.py recheck  --project <dir> --since <sha> [--json]   # which verdicts judged at <sha> a fix reaches
    python acceptance.py add-items --project <dir> --from-increment <INC-….md>   # fold a frozen increment's items in
    python acceptance.py evidence-check --project <dir> --file <doc> [<doc> …] [--section "<heading text>"]

Deterministic rules enforced here:
  * Every PO capability (CAP-xx in PO §4) is covered by >=1 'must' item, or listed in
    deferred_capabilities with a reason. Items may not cite capabilities the PO lacks.
  * The spec part (everything but `status`) is hashed; once the ACC leaves draft/revise the
    hash must match — the suite cannot be quietly weakened mid-build.
  * `status` changes only through `mark`, which needs an existing evidence file and an
    ACC in state frozen or later. Every mark is appended to .aeom/evidence/acceptance_log.jsonl.
  * A PASS whose evidence report names a screenshot, recording or capture that does not exist is refused, and
    `evidence-check` lists the evidence files a spec or evaluation names that nobody has captured (PetCare 2026-12-06).
  * Placeholder text ('TODO') in any item fails validation, so an unfinished suite cannot freeze.
  * A verdict is tied to code: `mark` records the project's git HEAD (and whether tracked files had uncommitted
    changes). `stale_passes` lists every PASS whose commit is older than a later change to the files its slice touched;
    build_gate `--stage done` is red until each is re-run (DIS-gymkhata-009 P-9, review finding A-10). A slice is a
    group in the optional `slices.json` beside the suite (`{"slices": {"<name>": [item ids]}}`, in build order (numbered
    names sort numerically), with
    optional `"slice_paths": {"<name>": [globs]}`); without one, every item is its own slice whose files are the
    whole repo, so any later change makes a PASS stale.
  * Hardened after a probe of the rule (DIS-gymkhata-009 F-7, P-23): `mark --pass` refuses a tree with uncommitted or
    untracked product files; diffs use `--no-renames`; a verdict recorded dirty is stale; a slice with a passing item
    whose first-PASS commit this history lacks counts any later change; build_gate exempts items whose named test file
    a passing check `covers` in the same `--stage done` run. Evaluator-only items get one pass on the release commit
    (playbooks/evaluate.md).
  * Judging in parallel (implement.md §2d, 2026-12-07): `mark --commit <sha>` records the verdict against the commit
    the evaluator judged, even when HEAD has moved on since (review fixes merged meanwhile); it must be HEAD or in
    HEAD's history, and a PASS whose text evidence report does not name it is refused. `recheck --since <sha>` lists
    the verdicts judged at <sha> that the changes since can reach: a failed one; a test-backed one whose test changed
    or is picked by impact selection (.aeom/impact.json); an evaluator-only one whose slice_paths match a changed file,
    else whose capability has a picked test. Anything it cannot link to files (no impact.json, a test outside
    impact.json#specs, a capability with no scripted item, selection falling back to every test) is listed too.
    It narrows the re-check only: `stale_passes` and the done gate still judge every verdict by its commit.

  * (AIP-aeom-core-011) Coverage is also computed per scope-matrix cell, contract invariant and quality scenario:
    every in-scope cell of .aeom/scope_matrix.json needs a must item naming it in `scope_cells`; every contract
    invariant (I-nn rows) and every Architecture Spec §5 scenario (QA-nn rows) must be named by an item or by a
    build.json check (`invariants`, `qa`). A browser item states why it cannot be a scripted spec (`judgement`).
    These are FAILs for a project pinned to aeom_rules >= 11, warnings for an older project that has a scope matrix,
    and not checked otherwise.

Exit code: 0 pass, 1 fail.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib

PLACEHOLDER_RE = re.compile(r"\bTODO\b")
SEALABLE = {"draft", "revise"}


# --------------------------------------------------------------------------- locate

def find_acc(proj: Path) -> tuple[Path, dict] | None:
    accs = lib.artifacts_by_type(proj, "acceptance_suite")
    live = [(p, fm) for p, fm in accs if fm.get("state") not in {"superseded", "rejected"}]
    if len(live) > 1:
        lib.die(f"more than one live acceptance_suite in {proj}: {[fm['artifact_id'] for _, fm in live]}")
    return live[0] if live else None


def suite_path(acc_path: Path, fm: dict) -> Path:
    return acc_path.parent / (fm.get("suite_file") or "acceptance.json")


def spec_part(suite: dict) -> dict:
    return {k: v for k, v in suite.items() if k != "status"}


def suite_hash(suite: dict) -> str:
    return lib.canonical_hash(spec_part(suite))


def po_capabilities(proj: Path, acc_fm: dict) -> tuple[str | None, set[str]]:
    """CAP ids from the PO the ACC depends on (PO §4 if present, else whole body)."""
    po_ids = [d for d in (acc_fm.get("depends_on") or []) if d.startswith("PO-")]
    # Several files may carry one artifact_id (version snapshots such as PO-x-001.v0.8.2.md): the live artifact is the
    # file named exactly <id>.md; a snapshot is used only when no such file exists (DIS-gymkhata-009 fact 18).
    by_id: dict = {}
    for p, fm in lib.iter_artifacts(proj):
        aid = fm["artifact_id"]
        if aid not in by_id or p.name == f"{aid}.md":
            by_id[aid] = p
    for pid in po_ids:
        p = by_id.get(pid)
        if p is None:
            continue
        _, _, body = lib.split_frontmatter(p.read_text(encoding="utf-8"))
        m = re.search(r"^##\s*4\b.*?$(.*?)(?=^##\s*\d|\Z)", body, re.S | re.M)
        scope = m.group(1) if m else body
        return pid, set(lib.CAP_RE.findall(scope))
    return None, set()


def load_external_services(proj: Path) -> list[str]:
    p = proj / ".aeom" / "external_deps.json"
    if not p.exists():
        return []
    try:
        return [s["service"] for s in lib.load_json(p).get("services", [])]
    except Exception:
        return []


# --------------------------------------------------------------------------- coverage beyond capabilities (AIP-011)

def contract_invariants(proj: Path) -> set[str]:
    out = set()
    for p, fm in lib.live_artifacts(proj, "contract"):
        _, _, body = lib.split_frontmatter(p.read_text(encoding="utf-8"))
        out |= {f"{fm['artifact_id']}#{m}" for m in re.findall(r"^\|\s*(I-\d+)\s*\|", body, re.M)}
    return out


def quality_scenarios(proj: Path) -> set[str]:
    out = set()
    for p, _ in lib.live_artifacts(proj, "architecture_spec"):
        _, _, body = lib.split_frontmatter(p.read_text(encoding="utf-8"))
        m = re.search(r"^##\s*5\.[^\n]*\n(.*?)(?=^##\s|\Z)", body, re.S | re.M)
        out |= set(re.findall(r"^\|\s*(QA-\d+)\b", m.group(1) if m else "", re.M))
    return out


def _short(ids, n: int = 12) -> str:
    ids = sorted(ids)
    return f"{ids[:n]}{' …' if len(ids) > n else ''} ({len(ids)})"


def coverage_011(proj: Path, suite: dict, fail, warn, ok) -> None:
    import scope_matrix
    enforced = lib.rules_level(proj) >= lib.RULES_011
    try:
        m = scope_matrix.load(proj)
    except Exception:  # noqa: BLE001
        m = None
    if not enforced and m is None:
        return                                      # a project planned before AIP-011 that has not adopted it
    gap = fail if enforced else warn
    items = suite["items"]
    cfg = lib.load_build_config(proj) or {}
    checks = [c for g in (cfg.get("checks") or {}).values() for c in (g or [])]
    deferred = {d["id"] for d in suite.get("deferred_capabilities", [])}

    if m is None:
        fail("no scope matrix (.aeom/scope_matrix.json) — coverage per role, thing and event cannot be computed")
    elif any(r["level"] == "FAIL" for r in scope_matrix.validate(proj)[0]):
        gap("the scope matrix does not validate (scope_matrix.py validate) — cell coverage not computed")
    else:
        known = {c["id"] for c in m["cells"]}
        cited = {c for i in items for c in i.get("scope_cells", [])}
        if cited - known:
            fail(f"items cite scope cells the matrix lacks: {_short(cited - known)}")
        need = {c["id"] for c in scope_matrix.in_cells(m) if c.get("capability") not in deferred}
        have = {c for i in items if i["priority"] == "must" for c in i.get("scope_cells", [])}
        if need - have:
            gap(f"in-scope cells with no must item (`scope_cells`): {_short(need - have)}")
        else:
            ok(f"scope coverage: {len(need)} in-scope cells each have a must item")

    inv = contract_invariants(proj)
    cited_inv = {x for i in items for x in i.get("invariants", [])} | {x for c in checks for x in c.get("invariants", [])}
    if cited_inv - inv:
        gap(f"invariants cited that no live contract defines: {_short(cited_inv - inv)}")
    if inv - cited_inv:
        gap(f"contract invariants named by no acceptance item and no build.json check: {_short(inv - cited_inv)}")
    qa = quality_scenarios(proj)
    cited_qa = {x for i in items for x in i.get("qa", [])} | {x for c in checks for x in c.get("qa", [])}
    if qa - cited_qa:
        gap(f"quality scenarios named by no acceptance item and no build.json check: {_short(qa - cited_qa)}")
    if enforced:
        bare = [i["id"] for i in items if i["verify_by"] == "evaluator_browser" and not i.get("judgement")]
        if bare:
            fail(f"browser items with no `judgement`: {_short(bare)} — write each as a locked acceptance spec "
                 f"(verify_by e2e_test) or state why it cannot be scripted")


# --------------------------------------------------------------------------- validate

def validate(proj: Path) -> tuple[list[dict], dict | None]:
    res: list[dict] = []

    def fail(m): res.append({"level": "FAIL", "msg": m})
    def warn(m): res.append({"level": "WARN", "msg": m})
    def ok(m): res.append({"level": "OK", "msg": m})

    found = find_acc(proj)
    if not found:
        fail("no acceptance_suite (ACC) artifact in this project — run `acceptance.py init`")
        return res, None
    acc_path, fm = found
    sp = suite_path(acc_path, fm)
    if not sp.exists():
        fail(f"{fm['artifact_id']}: suite file missing: {sp}")
        return res, None
    try:
        suite = lib.load_json(sp)
    except Exception as e:  # noqa: BLE001
        fail(f"{sp}: not valid JSON ({e})")
        return res, None

    errs = lib.validate_against("acceptance_suite.schema.json", suite)
    for e in errs:
        fail(f"schema: {e}")
    if errs:
        return res, {"acc": fm, "suite": suite, "path": sp}

    if suite["acc_artifact"] != fm["artifact_id"]:
        fail(f"acc_artifact '{suite['acc_artifact']}' != artifact id '{fm['artifact_id']}'")
    if suite["project"] != fm.get("project"):
        fail(f"suite project '{suite['project']}' != artifact project '{fm.get('project')}'")

    ids = [i["id"] for i in suite["items"]]
    dups = sorted({x for x in ids if ids.count(x) > 1})
    if dups:
        fail(f"duplicate item ids: {dups}")
    stray = sorted(set(suite["status"]) - set(ids))
    if stray:
        fail(f"status entries for unknown items: {stray}")

    for it in suite["items"]:
        blob = json.dumps(it, ensure_ascii=False)
        if PLACEHOLDER_RE.search(blob):
            fail(f"{it['id']}: placeholder text (TODO) — finish the item before review")

    # Coverage against the PO
    po_id, caps = po_capabilities(proj, fm)
    if po_id is None:
        fail("ACC must depend_on the project's Product Overview (PO-…) so coverage can be checked")
    else:
        deferred = {d["id"] for d in suite.get("deferred_capabilities", [])}
        cited = {i["capability"] for i in suite["items"]}
        must_cov = {i["capability"] for i in suite["items"] if i["priority"] == "must"}
        invented = sorted(cited - caps)
        if invented:
            fail(f"items cite capabilities not in {po_id} §4: {invented} (invented scope)")
        bad_def = sorted(deferred - caps)
        if bad_def:
            fail(f"deferred_capabilities not in {po_id}: {bad_def}")
        uncovered = sorted(caps - must_cov - deferred)
        if uncovered:
            fail(f"capabilities with no 'must' acceptance item and no deferral: {uncovered}")
        else:
            ok(f"coverage: {len(caps) - len(deferred)}/{len(caps)} capabilities covered by must-items"
               + (f", {len(deferred)} deferred with reasons" if deferred else ""))

    coverage_011(proj, suite, fail, warn, ok)

    # Silent-failure coverage (AIP-008): external services need visible failure behaviour
    services = load_external_services(proj)
    err_items = [i for i in suite["items"] if i["category"] in {"error_state", "empty_state"}]
    if services and not err_items:
        fail(f"external services {services} but no error_state/empty_state items — "
             f"silent failure is untested (DIS-gov-graph-006/013 class)")
    for s in services:
        if not any(s.lower() in json.dumps(i).lower() for i in err_items):
            warn(f"no error_state/empty_state item mentions service '{s}'")
    if services and not any(i.get("requires_live") for i in suite["items"]):
        fail("external services present but no item has requires_live=true — "
             "nothing proves the build works against the real service (gov-graph mocked e2e)")

    # Hash discipline
    h = suite_hash(suite)
    recorded = (fm.get("suite_hash") or "").strip()
    state = fm.get("state")
    if state in SEALABLE:
        if recorded and recorded != h:
            warn(f"suite changed since last seal — run `acceptance.py seal` before submit_for_review")
        elif not recorded:
            warn("suite not sealed yet — run `acceptance.py seal` before submit_for_review")
    else:
        if recorded != h:
            fail(f"suite spec hash {h[:12]}… != sealed {recorded[:12] or '<none>'}… — the acceptance "
                 f"items changed while {fm['artifact_id']} is '{state}'. Revert, or raise_change_request.")
        else:
            ok(f"spec hash matches seal ({h[:12]}…)")

    if not any(r["level"] == "FAIL" for r in res):
        ok(f"{fm['artifact_id']}: {len(ids)} items valid")
    return res, {"acc": fm, "acc_path": acc_path, "suite": suite, "path": sp}


# --------------------------------------------------------------------------- commands

def cmd_init(proj: Path) -> int:
    pj = lib.load_json(proj / ".aeom" / "project.json")
    slug = pj["project"]
    if find_acc(proj):
        print("OK: acceptance suite already exists — nothing to do")
        return 0
    pos = [(p, fm) for p, fm in lib.artifacts_by_type(proj, "product_overview")
           if fm.get("state") not in {"superseded", "rejected"}]
    if not pos:
        lib.die("no live Product Overview to derive acceptance items from")
    po_path, po_fm = pos[-1]
    acc_id = f"ACC-{slug}-001"
    out_dir = proj / ".aeom" / "acceptance"
    out_dir.mkdir(parents=True, exist_ok=True)
    root = lib.aeom_root()
    text = (root / "templates" / "ACCEPTANCE_SUITE.md").read_text(encoding="utf-8")
    text = lib.set_frontmatter_scalar(text, "artifact_id", f'"{acc_id}"')
    text = lib.set_frontmatter_scalar(text, "project", f'"{slug}"')
    text = lib.set_frontmatter_scalar(text, "depends_on", f'["{po_fm["artifact_id"]}"]')
    if pj.get("owner"):
        text = lib.set_frontmatter_scalar(text, "owners", f'["{pj["owner"]}"]')
    (out_dir / f"{acc_id}.md").write_text(text, encoding="utf-8")

    _, _, body = lib.split_frontmatter(po_path.read_text(encoding="utf-8"))
    m = re.search(r"^##\s*4\b.*?$(.*?)(?=^##\s*\d|\Z)", body, re.S | re.M)
    caps = sorted(set(lib.CAP_RE.findall(m.group(1) if m else body)),
                  key=lambda c: int(c.split("-")[1]))
    suite = lib.load_json(root / "templates" / "acceptance.json")
    suite["project"] = slug
    suite["acc_artifact"] = acc_id
    suite["items"] = [{
        "id": f"AC-{n:03d}", "capability": cap, "category": "functional",
        "title": f"TODO: user-observable outcome for {cap}",
        "when": "TODO", "then": "TODO", "steps": ["TODO"],
        "verify_by": "evaluator_browser", "priority": "must"} for n, cap in enumerate(caps, 1)]
    suite["status"] = {}
    (out_dir / "acceptance.json").write_text(json.dumps(suite, indent=2, ensure_ascii=False) + "\n",
                                             encoding="utf-8")
    print(f"OK: created {acc_id} (draft) and acceptance.json with {len(caps)} placeholder items "
          f"from {po_fm['artifact_id']}. Replace every TODO, add error/empty-state and live items, "
          f"then seal and submit for review.")
    return 0


def cmd_validate(proj: Path, as_json: bool) -> int:
    res, _ = validate(proj)
    return lib.report(res, as_json)


def cmd_seal(proj: Path) -> int:
    res, ctx = validate(proj)
    fails = [r for r in res if r["level"] == "FAIL"]
    if fails or not ctx:
        for r in fails:
            print(f"FAIL: {r['msg']}")
        lib.die("suite does not validate; not sealing")
    fm = ctx["acc"]
    if fm["state"] not in SEALABLE:
        lib.die(f"{fm['artifact_id']} is '{fm['state']}' — sealing is only legal in draft/revise")
    h = suite_hash(ctx["suite"])
    p = ctx["acc_path"]
    text = p.read_text(encoding="utf-8")
    try:
        text = lib.set_frontmatter_scalar(text, "suite_hash", f'"{h}"')
    except ValueError:
        text = text.replace("\nstate:", f'\nsuite_hash: "{h}"\nstate:', 1)
    p.write_text(text, encoding="utf-8")
    print(f"OK: sealed {fm['artifact_id']} suite_hash={h}")
    return 0


# --------------------------------------------------------------------------- verdicts tied to commits (P-9)

EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def _git(proj: Path, *args: str) -> str | None:
    try:
        p = subprocess.run(["git", "-C", str(proj), *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=60)
    except Exception:  # noqa: BLE001
        return None
    return p.stdout if p.returncode == 0 else None


def _product(paths: list[str]) -> set[str]:
    """Tracked product files only: the harness folder .aeom/ is not code."""
    return {x.strip() for x in paths if x.strip() and ".aeom/" not in "/" + x.strip()}


def _dirty_files(proj: Path) -> list[str]:
    """Product files that differ from HEAD: modified, staged, deleted, and untracked files git does not ignore
    (DIS-gymkhata-009 F-7: a feature that exists only as new files is uncommitted work too)."""
    st = _git(proj, "status", "--porcelain", "--untracked-files=all", "--no-renames", "--", ".") or ""
    return sorted(_product([ln[3:].strip().strip('"') for ln in st.splitlines()]))


def git_head(proj: Path) -> tuple[str | None, bool]:
    """(HEAD sha, product files dirty, untracked included) or (None, False) when the project is not in git."""
    head = _git(proj, "rev-parse", "HEAD")
    if not head:
        return None, False
    return head.strip(), bool(_dirty_files(proj))


def _changed(proj: Path, a: str, b: str | None) -> set[str] | None:
    """Files changed from commit a to commit b (b None: to the working tree). None if git cannot say.
    `--no-renames`: a file renamed and edited counts under its old and its new name (F-7)."""
    out = _git(proj, "diff", "--name-only", "--no-renames", "--relative", a, *([b] if b else []), "--", ".")
    return None if out is None else _product(out.splitlines())


def _is_ancestor(proj: Path, a: str, b: str) -> bool:
    try:
        return subprocess.run(["git", "-C", str(proj), "merge-base", "--is-ancestor", a, b],
                              capture_output=True, timeout=60).returncode == 0
    except Exception:  # noqa: BLE001
        return False


def load_slices(suite_file: Path, suite: dict) -> tuple[list[tuple[str, list[str]]], dict]:
    p = suite_file.parent / "slices.json"
    ids = [i["id"] for i in suite["items"]]
    if not p.exists():
        return [(i, [i]) for i in ids], {}
    d = lib.load_json(p)
    order = [(str(k), list(v)) for k, v in (d.get("slices") or {}).items()]
    if order and all(k.isdigit() for k, _ in order):
        order.sort(key=lambda kv: int(kv[0]))          # numbered slices: build order is numeric order
    seen = {i for _, v in order for i in v}
    order += [(i, [i]) for i in ids if i not in seen]   # an item in no slice is its own slice
    return order, {str(k): v for k, v in (d.get("slice_paths") or {}).items()}


def _test_unchanged(proj: Path, path: str, st: dict, head: str) -> bool:
    """The `covers` exemption holds only while the item's named test is the one that was judged (Fable re-check N-4,
    DIS-gymkhata-009 P-30): a clean verdict commit in this history and no change to that file since (committed or
    not). A skipped, weakened or replaced test is a change, so the item is checked like any other."""
    c = st.get("commit")
    if not path or not c or st.get("dirty") or _git(proj, "cat-file", "-e", c) is None or not _is_ancestor(proj, c, head):
        return False
    later = _changed(proj, c, None)
    return later is not None and path not in later


def stale_passes(proj: Path, suite: dict, suite_file: Path,
                 fresh: set[str] | None = None) -> tuple[list[dict], list[str]]:
    """Every PASS whose commit is older than a later change to the files its slice touched (P-9).

    A slice touched the files declared in slice_paths, else the files changed between the slice before it and itself:
    from the newest first-PASS commit of the previous slice (the empty tree for the first) to its own newest
    first-PASS commit. First-PASS commits never move, so re-running a stale item does not widen another slice. A PASS is stale when a
    file its slice touched changed after the verdict's commit (committed or not), when it has no commit (recorded
    before P-9), when it was recorded on a dirty tree, or when its commit is not in this history. If any passing item
    of a slice has no first-PASS commit this history holds (a squash, a fresh clone), the slice's window is unknown and
    any later change counts (F-7). Items in `fresh` (their named test ran green in this gate run, build_gate) are not
    checked while that test file is unchanged since the verdict's commit (N-4, `_test_unchanged`). Returns (stale rows, warnings)."""
    head, _ = git_head(proj)
    if head is None:
        return [], ["the project is not a git repository: verdicts cannot be tied to commits (P-9 check skipped)"]
    fresh = fresh or set()
    test_of = {it["id"]: (it.get("check") or "").split("::", 1)[0].strip() for it in suite.get("items", [])}
    order, slice_paths = load_slices(suite_file, suite)
    status = suite.get("status") or {}
    stale: list[dict] = []
    prev_end = EMPTY_TREE
    for name, members in order:
        passing = [i for i in members if status.get(i, {}).get("passes")]
        commits = [status[i]["first_pass_commit"] for i in members
                   if i in status and status[i].get("first_pass_commit")
                   and _git(proj, "cat-file", "-e", status[i]["first_pass_commit"]) is not None]
        unknown = any(not status[i].get("first_pass_commit")
                      or _git(proj, "cat-file", "-e", status[i]["first_pass_commit"]) is None for i in passing)
        end = None
        for c in commits:                      # the newest verdict commit of the slice
            if end is None or _is_ancestor(proj, end, c):
                end = c
        if name in slice_paths:
            touched = None                     # matched by glob below
        elif unknown:
            touched = "any"                    # the window cannot be rebuilt: every later change counts
        elif end is None:
            touched = set()
        else:
            base = prev_end if (prev_end == EMPTY_TREE or _is_ancestor(proj, prev_end, end)) else EMPTY_TREE
            if base == end:                    # two slices first passed at one commit: count every file (strict)
                base = EMPTY_TREE
            touched = _changed(proj, base, end) or set()
        for i in members:
            st = status.get(i)
            if not st or not st.get("passes"):
                continue
            if i in fresh and _test_unchanged(proj, test_of.get(i, ""), st, head):
                continue
            c = st.get("commit")
            if not c:
                stale.append({"id": i, "slice": name, "commit": None, "why": "recorded without a commit"})
                continue
            if st.get("dirty"):
                stale.append({"id": i, "slice": name, "commit": c[:12],
                              "why": "recorded on a dirty tree (uncommitted work is not what was judged)"})
                continue
            if _git(proj, "cat-file", "-e", c) is None or not _is_ancestor(proj, c, head):
                stale.append({"id": i, "slice": name, "commit": c, "why": "its commit is not in this history"})
                continue
            later = _changed(proj, c, None)
            if later is None:
                stale.append({"id": i, "slice": name, "commit": c, "why": "git could not diff its commit"})
                continue
            if touched is None:
                hit = sorted(f for f in later if any(fnmatch.fnmatch(f, g) for g in slice_paths[name]))
            elif touched == "any":
                hit = sorted(later)
            else:
                hit = sorted(later & touched)
            if hit:
                stale.append({"id": i, "slice": name, "commit": c[:12],
                              "why": f"changed since: {', '.join(hit[:5])}{' …' if len(hit) > 5 else ''}"})
        if end is not None:
            prev_end = end
    return stale, []


def cmd_stale(proj: Path, as_json: bool) -> int:
    res, ctx = validate(proj)
    if not ctx or any(r["level"] == "FAIL" for r in res):
        for r in res:
            if r["level"] == "FAIL":
                print(f"FAIL: {r['msg']}")
        return 1
    rows, warns = stale_passes(proj, ctx["suite"], ctx["path"])
    if as_json:
        print(json.dumps({"stale": rows, "warnings": warns}, indent=2))
    else:
        for w in warns:
            print(f"WARN: {w}")
        for r in rows:
            print(f"  STALE  {r['id']} (slice {r['slice']}, {r['commit']}): {r['why']}")
        print(f"RESULT: {len(rows)} PASS verdict(s) need a re-run")
    return 1 if rows else 0


def recheck(proj: Path, suite: dict, suite_file: Path, since: str) -> dict:
    """The verdicts judged at `since` that the changes since can reach (implement.md §2d). Deterministic: git and
    impact selection only. Conservative: what it cannot link to files is listed for a re-check."""
    sha = (_git(proj, "rev-parse", "--verify", "--quiet", f"{since}^{{commit}}") or "").strip()
    if not sha:
        lib.die(f"--since {since}: not a commit in {proj}")
    head, _ = git_head(proj)
    if head is None:
        lib.die("the project is not a git repository: verdicts are not tied to commits")
    if sha != head and not _is_ancestor(proj, sha, head):
        lib.die(f"--since {since}: not in HEAD's history")
    changed = _changed(proj, sha, None)
    if changed is None:
        lib.die(f"git could not diff {sha[:12]} against the working tree")
    changed |= set(_dirty_files(proj))                  # untracked product files are changes too
    status = suite.get("status") or {}
    judged = [it for it in suite["items"] if (status.get(it["id"]) or {}).get("commit") == sha]
    others = sum(1 for i, st in status.items() if st.get("commit") and st.get("commit") != sha)
    out = {"since": sha, "head": head, "changed": sorted(changed), "items": [], "other_verdicts": others}
    if not judged:
        return out

    import impact
    cfg = impact.load_cfg(proj) if changed else None
    sel = impact.select(proj, cfg, sha) if cfg else None
    picked = set((sel or {}).get("selected") or {})
    order, slice_paths = load_slices(suite_file, suite)
    slice_of = {i: name for name, members in order for i in members}

    def test_of(it: dict) -> str:
        path = (it.get("check") or "").split("::", 1)[0].strip()
        return path if path and (proj / path).is_file() else ""

    def scripted_reach(path: str) -> tuple[bool | None, str]:
        """(True/False, why) when the adapter can tell whether the change reaches the test, (None, why) when not."""
        if path in changed:
            return True, f"its test {path} changed"
        if cfg is None:
            return None, "no .aeom/impact.json: the files a test reaches are unknown"
        if not impact.match(path, cfg.get("specs", [])):
            return None, f"{path} is not in impact.json#specs: the files it reaches are unknown"
        if sel["fallback"]:
            return True, f"selection picks every test ({sel['unmapped'][0]} is accounted for by nothing)"
        if path in picked:
            r = sel["selected"][path][0]
            return True, f"impact selection picks {path} ({r['rule']}: {r['trigger']})"
        return False, f"impact selection does not pick {path}"

    by_cap: dict[str, list[str]] = {}
    for it in suite["items"]:
        if test_of(it):
            by_cap.setdefault(it["capability"], []).append(test_of(it))

    for it in judged:
        st = status[it["id"]]
        if not st.get("passes"):
            row = (True, f"FAIL at {sha[:12]}: re-check it on the fix")
        elif not changed:
            row = (False, "nothing changed since")
        elif test_of(it):
            hit, why = scripted_reach(test_of(it))
            row = (hit is not False, why)
        elif slice_of.get(it["id"]) in slice_paths:
            globs = slice_paths[slice_of[it["id"]]]
            hits = sorted(f for f in changed if any(fnmatch.fnmatch(f, g) for g in globs))
            row = ((True, f"its slice's slice_paths match {', '.join(hits[:3])}") if hits
                   else (False, "no changed file matches its slice's slice_paths"))
        elif not by_cap.get(it["capability"]):
            row = (True, f"{it['capability']} has no scripted item linking it to files")
        else:
            reach = [scripted_reach(p) for p in by_cap[it["capability"]]]
            hit = next((w for h, w in reach if h is not False), None)
            row = ((True, f"{it['capability']}: {hit}") if hit
                   else (False, f"none of {it['capability']}'s tests is reached by the change"))
        out["items"].append({"id": it["id"], "capability": it["capability"], "recheck": row[0], "why": row[1]})
    return out


def cmd_recheck(proj: Path, since: str, as_json: bool) -> int:
    res, ctx = validate(proj)
    if not ctx or any(r["level"] == "FAIL" for r in res):
        for r in res:
            if r["level"] == "FAIL":
                print(f"FAIL: {r['msg']}")
        return 1
    out = recheck(proj, ctx["suite"], ctx["path"], since)
    todo = [r for r in out["items"] if r["recheck"]]
    if as_json:
        print(json.dumps(out, indent=2))
    else:
        print(f"since {out['since'][:12]} (HEAD {out['head'][:12]}): {len(out['changed'])} product file(s) changed, "
              f"{len(out['items'])} verdict(s) judged at that commit")
        for r in out["items"]:
            print(f"  {'RECHECK' if r['recheck'] else 'KEEP   '}  {r['id']} ({r['capability']}): {r['why']}")
        if out["other_verdicts"]:
            print(f"NOTE: {out['other_verdicts']} verdict(s) were judged at other commits: `acceptance.py stale` "
                  f"judges those")
        print(f"RESULT: {len(todo)} item(s) to re-check; the rest keep their verdict at {out['since'][:12]} "
              f"(the done gate still checks every verdict against its commit)")
    return 1 if todo else 0


def _write_suite(path: Path, suite: dict) -> None:
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(suite, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def evidence_bases(proj: Path, doc: Path | None = None) -> list[Path]:
    """Where a named evidence file may live: beside the document, the project, .aeom/evidence, the repository."""
    bases = [doc.parent] if doc else []
    bases += [proj, proj / ".aeom" / "evidence", proj / ".aeom"]
    top = lib.git(proj, "rev-parse", "--show-toplevel")
    if top:
        bases.append(Path(top.strip()))
    return bases


def cmd_evidence_check(proj: Path, files: list[str], section: str | None = None) -> int:
    """List the evidence files that documents (a spec, an evaluation) name but nobody has captured. With
    `section`, only the part of each document under the first heading that contains it (one PR's section of a spec
    that also names evidence for work not built yet)."""
    total = 0
    for f in files:
        p = Path(f) if Path(f).is_absolute() else proj / f
        if not p.exists():
            lib.die(f"no such file: {p}")
        text = p.read_text(encoding="utf-8", errors="replace")
        if section:
            part = lib.markdown_section(text, section)
            if part is None:
                lib.die(f"{f}: no heading contains '{section}'")
            text = part
        missing = lib.missing_evidence(text, evidence_bases(proj, p))
        refs = lib.evidence_refs(text)
        print(f"{f}{f' (section {section!r})' if section else ''}: {len(refs)} evidence file(s) named, "
              f"{len(missing)} missing")
        for m in missing:
            print(f"  MISSING {m}")
        total += len(missing)
    print(f"RESULT: {'PASS' if not total else f'FAIL ({total} missing)'}")
    return 0 if not total else 1


def cmd_mark(proj: Path, item: str, passed: bool, evidence: str, actor: str,
             live: bool, notes: str, judged: str | None = None) -> int:
    res, ctx = validate(proj)
    fails = [r for r in res if r["level"] == "FAIL"]
    if fails or not ctx:
        for r in fails:
            print(f"FAIL: {r['msg']}")
        lib.die("suite does not validate; refusing to record a verdict against it")
    fm, suite = ctx["acc"], ctx["suite"]
    if fm["state"] not in lib.SETTLED:
        lib.die(f"{fm['artifact_id']} is '{fm['state']}' — verdicts are recorded only against a frozen suite")
    items = {i["id"]: i for i in suite["items"]}
    if item not in items:
        lib.die(f"unknown item {item}")
    ev = Path(evidence)
    if not ev.is_absolute():
        ev = proj / evidence
    if not ev.exists():
        lib.die(f"evidence file not found: {ev} — a verdict without evidence is an opinion")
    if passed and ev.is_file() and ev.suffix.lower() in (".md", ".txt", ".json", ".log", ".html"):
        missing = lib.missing_evidence(ev.read_text(encoding="utf-8", errors="replace"), evidence_bases(proj, ev))
        if missing:
            lib.die(f"the evidence report names {len(missing)} file(s) that do not exist: {', '.join(missing[:8])}"
                    f"{' …' if len(missing) > 8 else ''}. Capture them (or correct the names) before a PASS.")
    if live and not items[item].get("requires_live"):
        print(f"WARN: {item} does not require live; recording live_passed anyway")
    head, _ = git_head(proj)
    if judged:                                 # the commit the evaluator judged (implement.md §2d)
        sha = (_git(proj, "rev-parse", "--verify", "--quiet", f"{judged}^{{commit}}") or "").strip()
        if not sha or head is None:
            lib.die(f"--commit {judged}: not a commit of this project's git history")
        if sha != head and not _is_ancestor(proj, sha, head):
            lib.die(f"--commit {judged}: not HEAD and not in HEAD's history — evaluate a commit of this branch")
        if passed and ev.is_file() and ev.suffix.lower() in (".md", ".txt", ".json", ".log", ".html") \
                and sha[:7] not in ev.read_text(encoding="utf-8", errors="replace"):
            lib.die(f"the evidence report does not name the commit it judged ({sha[:7]}): write it in the report "
                    f"before a PASS")
        judged = None if sha == head else sha

    st = suite["status"].get(item, {"passes": False, "fail_count": 0, "first_verdict": None})
    st.setdefault("fail_count", 0)
    if st.get("first_verdict") in (None, ""):
        st["first_verdict"] = "pass" if passed else "fail"
    st["passes"] = bool(passed)
    if not passed:
        st["fail_count"] = st["fail_count"] + 1
    if live:
        st["live_passed"] = bool(passed)
    st["last_run"] = lib.utc_now()
    st["by"] = actor
    try:
        st["evidence"] = str(ev.resolve().relative_to(proj.resolve())).replace("\\", "/")
    except ValueError:
        st["evidence"] = str(ev)
    if notes:
        st["notes"] = notes
    commit, dirty = (judged, False) if judged else git_head(proj)
    if passed and commit and dirty:            # F-7: a PASS judges a commit, never uncommitted or untracked work
        files = _dirty_files(proj)
        lib.die(f"the working tree has uncommitted or untracked product files ({', '.join(files[:5])}"
                f"{' …' if len(files) > 5 else ''}) — commit them (or remove them) and evaluate that commit; "
                f"a PASS is never recorded on a dirty tree")
    st["commit"] = commit
    st["dirty"] = dirty
    if passed and commit and not st.get("first_pass_commit"):
        st["first_pass_commit"] = commit       # fixes the slice's build window (stale_passes)
    if judged:
        print(f"NOTE: recorded against the judged commit {judged[:12]}, not HEAD {head[:12]}: `acceptance.py "
              f"recheck --since {judged[:12]}` lists the verdicts the changes since can reach")
    if commit is None:
        print("WARN: the project is not a git repository — this verdict is not tied to a commit (P-9)")
    elif dirty:
        print("WARN: the tree has uncommitted or untracked product files — this FAIL is recorded against HEAD")
    suite["status"][item] = st

    if suite_hash(suite) != (fm.get("suite_hash") or "").strip():  # paranoia: spec untouched
        lib.die("internal: spec hash drift while marking — aborting without write")
    _write_suite(ctx["path"], suite)

    log = lib.evidence_dir(proj) / "acceptance_log.jsonl"
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": st["last_run"], "item": item, "capability": items[item]["capability"],
                            "verdict": "pass" if passed else "fail", "live": live, "actor": actor,
                            "evidence": st["evidence"], "commit": commit, "dirty": dirty}) + "\n")
    print(f"OK: {item} -> {'PASS' if passed else 'FAIL'}"
          f"{' (live)' if live else ''} by {actor}; fail_count={st['fail_count']}")
    if not passed and st["fail_count"] >= 3:
        print(f"ESCALATE: {item} has failed {st['fail_count']} times — governance_rules.json#model_tiering "
              f"requires escalation to the knowledge-phase model class or the owner.")
    return 0


def cmd_add_items(proj: Path, inc: str) -> int:
    """Fold the acceptance items of a frozen increment into the suite (AIP-aeom-core-011). The suite must be open
    for change (draft or revise, i.e. after raise_change_request and change_approved); seal it again afterwards."""
    found = find_acc(proj)
    if not found:
        lib.die("no acceptance suite in this project")
    acc_path, fm = found
    if fm.get("state") not in SEALABLE:
        lib.die(f"{fm['artifact_id']} is '{fm.get('state')}' — raise a change request on it citing the increment, "
                f"have it approved, then add the items while it is in revise")
    ip = Path(inc)
    ifm, _, body = lib.split_frontmatter(ip.read_text(encoding="utf-8"))
    if not ifm or ifm.get("artifact_type") != "increment":
        lib.die(f"{ip} is not an increment artifact")
    if ifm.get("state") not in lib.SETTLED:
        lib.die(f"{ifm['artifact_id']} is '{ifm.get('state')}' — freeze the increment before folding its items in")
    m = re.search(r"```acceptance-items\s*\n(.*?)\n```", body, re.S)
    if not m:
        lib.die("the increment has no ```acceptance-items block")
    try:
        new = json.loads(m.group(1))
    except ValueError as e:
        lib.die(f"the acceptance-items block is not valid JSON ({e})")
    sp = suite_path(acc_path, fm)
    suite = lib.load_json(sp)
    have = {i["id"] for i in suite["items"]}
    clash = sorted(i.get("id") for i in new if i.get("id") in have)
    if clash:
        lib.die(f"item ids already in the suite: {clash}")
    for i in new:
        i.setdefault("trace", []).append(ifm["artifact_id"])
    suite["items"] += new
    errs = lib.validate_against("acceptance_suite.schema.json", suite)
    if errs:
        lib.die("the suite would not validate with these items:\n  - " + "\n  - ".join(errs[:10]))
    _write_suite(sp, suite)
    print(f"OK: added {len(new)} item(s) from {ifm['artifact_id']}. Now `acceptance.py seal`, resubmit and re-freeze.")
    return 0


def summarize(suite: dict, capability: str | None, require_live: bool) -> dict:
    rows = []
    for it in suite["items"]:
        if capability and it["capability"] != capability:
            continue
        st = suite["status"].get(it["id"], {})
        ok = bool(st.get("passes"))
        if require_live and it.get("requires_live"):
            ok = ok and bool(st.get("live_passed"))
        rows.append({"id": it["id"], "capability": it["capability"], "priority": it["priority"],
                     "category": it["category"], "pass": ok, "fail_count": st.get("fail_count", 0),
                     "requires_live": bool(it.get("requires_live")), "live_passed": st.get("live_passed")})
    must = [r for r in rows if r["priority"] == "must"]
    return {"items": rows, "must_total": len(must), "must_passing": sum(r["pass"] for r in must),
            "green": bool(must) and all(r["pass"] for r in must)}


def cmd_status(proj: Path, capability: str | None, require_live: bool, as_json: bool) -> int:
    res, ctx = validate(proj)
    fails = [r for r in res if r["level"] == "FAIL"]
    if fails or not ctx:
        for r in fails:
            print(f"FAIL: {r['msg']}")
        return 1
    s = summarize(ctx["suite"], capability, require_live)
    if as_json:
        print(json.dumps(s, indent=2))
    else:
        for r in s["items"]:
            live = " live✓" if r["live_passed"] else (" live✗" if r["requires_live"] else "")
            print(f"  {'PASS' if r['pass'] else 'fail'}  {r['id']} {r['capability']} "
                  f"[{r['priority']}/{r['category']}]{live}  fails={r['fail_count']}")
        print(f"RESULT: {s['must_passing']}/{s['must_total']} must-items passing — "
              f"{'GREEN' if s['green'] else 'RED'}")
    return 0 if s["green"] else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["init", "validate", "seal", "mark", "status", "stale", "add-items",
                                        "evidence-check", "recheck"])
    ap.add_argument("--commit", help="mark: the commit the evaluator judged (default HEAD)")
    ap.add_argument("--since", help="recheck: the commit the verdicts were judged at")
    ap.add_argument("--file", nargs="+", help="evidence-check: the documents (a spec, an evaluation) to check")
    ap.add_argument("--section", help="evidence-check: only the part under the first heading containing this text")
    ap.add_argument("--from-increment", help="add-items: the frozen INC artifact whose items to fold in")
    ap.add_argument("--project", required=True, help="project folder (contains .aeom/)")
    ap.add_argument("--item")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--pass", dest="passed", action="store_true")
    g.add_argument("--fail", dest="failed", action="store_true")
    ap.add_argument("--evidence")
    ap.add_argument("--actor")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--notes", default="")
    ap.add_argument("--capability")
    ap.add_argument("--require-live", action="store_true")
    ap.add_argument("--json", dest="as_json", action="store_true")
    a = ap.parse_args()

    proj = Path(a.project).resolve()
    if not (proj / ".aeom" / "project.json").exists():
        lib.die(f"{proj} is not an AEOM project (no .aeom/project.json)")
    if a.command == "init":
        return cmd_init(proj)
    if a.command == "validate":
        return cmd_validate(proj, a.as_json)
    if a.command == "seal":
        return cmd_seal(proj)
    if a.command == "status":
        return cmd_status(proj, a.capability, a.require_live, a.as_json)
    if a.command == "stale":
        return cmd_stale(proj, a.as_json)
    if a.command == "recheck":
        if not a.since:
            lib.die("recheck needs --since <the commit the verdicts were judged at>")
        return cmd_recheck(proj, a.since, a.as_json)
    if a.command == "add-items":
        if not a.from_increment:
            lib.die("add-items needs --from-increment <INC-….md>")
        return cmd_add_items(proj, a.from_increment)
    if a.command == "evidence-check":
        if not a.file:
            lib.die("evidence-check needs --file <doc> [<doc> …]")
        return cmd_evidence_check(proj, a.file, a.section)
    if a.command == "mark":
        if not a.item or not a.evidence or not a.actor or not (a.passed or a.failed):
            lib.die("mark needs --item, (--pass|--fail), --evidence and --actor")
        return cmd_mark(proj, a.item, a.passed, a.evidence, a.actor, a.live, a.notes, a.commit)
    return 1


if __name__ == "__main__":
    sys.exit(main())
