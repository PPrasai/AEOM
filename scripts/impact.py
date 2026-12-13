#!/usr/bin/env python3
"""impact — pick the tests a change can break, watch CI for the ones it missed, and accept only
correct fixes to the project's adapter (AIP-aeom-core-012).

The harness owns the logic; each project describes itself in .aeom/impact.json (schemas/impact_config.schema.json):
how to read its import graph, which files are tests, and the rules that link a changed file to a test.

Usage (run from anywhere; paths are relative to the project folder):
    python impact.py select     --project <dir> [--base REF] [--json] [--format list|args] [--no-record]
    python impact.py ci-check   --project <dir> [--sha SHA] [--report FILE --conclusion success|failure]
    python impact.py triage     --project <dir> --id M-001 --cause missing_link|flaky|spec_interference|environment|env_timing
                                     --evidence "..." [--fix-commit SHA] --actor <who>
    python impact.py verify-fix --project <dir> --id M-001 --actor <who>
    python impact.py status     --project <dir> [--json]

select      changed files since --base (default: the upstream of the branch, else HEAD) plus the working tree
            and untracked files. Tests are picked by (1) the import graph: a test that imports, directly or not,
            a changed file; (2) the rules; (3) `widen` entries for shared paths; (4) `fallback`: a changed file
            that nothing accounts for (see below) and no `ignore` glob covers selects every test (`all`), so an
            unknown change never selects less. Each picked test carries its reasons. A file counts as accounted for
            only when it, or a file that imports it, is a test, a file a rule reads or a widen path; being in the
            graph is not enough. Rules read a test's text together with the helpers it imports (`support` globs).
ci-check    reads the CI result of a commit (GitHub through `gh`, or a report file for other CI systems), and
            compares the failed tests with what `select` picks for the commits since the last green CI run.
            With no --sha it reads HEAD when a remote branch contains it, else the newest commit HEAD shares
            with its upstream (CI never saw local commits), and says so in a note.
            The range CI covers starts at the last green CI commit, else where the commit left the remote's
            default branch; with neither, failures are 'uncompared' (neither caught nor a miss). A re-run of the
            last green commit compares nothing: its failures are misses to triage (usually flaky).
            Exit: 0 CI green, 1 a miss or a CI with no report, 2 CI not finished, 3 CI failed with no miss.
            An untriaged miss recorded over an empty range (older harness) is re-selected with its adapter
            snapshot over that range and closes as not_a_miss when its test is picked.
            A failed test that was not picked is a MISS, recorded open in .aeom/impact/misses.jsonl. A CI run that
            ends without a test report (a broken workflow) is recorded as ci_broken. Both turn every gate stage red.
triage      every miss gets one cause, with evidence:
              missing_link       the change reached the test along a path the adapter does not model:
                                 fix the adapter, then verify-fix. Only this cause changes the adapter.
              flaky              the test fails without the change (base commit, or passes on a re-run): a defect.
              spec_interference  the test failed because another test left state behind: fix the tests (--fix-commit).
              environment        CI-only difference (OS, fresh database, ports): fix CI (--fix-commit).
              env_timing         a timing race CI's slower machines expose (the test passes locally): fix the
                                 test or the app so it waits for proof the app has settled (--fix-commit). The
                                 fix commit is refused if it adds a sleep, a retry, test.slow or a longer
                                 timeout (aeom_lib.timing_fix_problems); the adapter is unchanged.
verify-fix  accepts an adapter change for a missing_link miss only if it is a correct improvement:
              - it does not touch specs, support, widen, ignore, fallback or guards (no widening, no hiding);
              - no new or changed rule names the failed test;
              - re-selecting the miss commit now picks the test, for a reason the change added;
              - replaying recent commits, each new or changed rule stays narrow (guards.max_rule_spec_share of
                the tests when it fires; guards.max_rule_commit_share of the other commits, once there are
                guards.min_replay_commits of them);
              - every earlier replay case still picks its test.
            Then the miss closes and becomes a permanent replay case (.aeom/impact/replays.json).

Same inputs -> same verdict: no reasoning here. The graph is read from the current tree when replaying old
commits (an approximation, stated in every replay report).
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib

CONFIG = "impact.json"
CAUSES = ("missing_link", "flaky", "spec_interference", "environment", "env_timing")
STRUCTURAL = ("specs", "support", "widen", "ignore", "fallback", "guards")
DEFAULT_GUARDS = {"max_rule_spec_share": 0.25, "max_rule_commit_share": 0.5, "replay_commits": 30,
                  "min_replay_commits": 5}


# --------------------------------------------------------------------------- config and files

def idir(proj: Path) -> Path:
    d = proj / ".aeom" / "impact"
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_cfg(proj: Path) -> dict | None:
    p = proj / ".aeom" / CONFIG
    if not p.exists():
        return None
    cfg = lib.load_json(p)
    errs = lib.validate_against("impact_config.schema.json", cfg)
    if errs:
        lib.die("impact.json schema: " + "; ".join(errs))
    return cfg


def guards(cfg: dict) -> dict:
    return {**DEFAULT_GUARDS, **(cfg.get("guards") or {})}


def match(path: str, globs) -> bool:
    if isinstance(globs, str):
        globs = [globs]
    return any(fnmatch.fnmatch(path, g) for g in globs or [])


def all_specs(proj: Path, cfg: dict) -> list[str]:
    return [f for f in lib.list_files(proj) if match(f, cfg["specs"])]


def read(proj: Path, rel: str) -> str:
    try:
        return (proj / rel).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def git(proj: Path, *args: str) -> str | None:
    return lib.git(proj, *args)


def head(proj: Path) -> str | None:
    out = git(proj, "rev-parse", "HEAD")
    return out.strip() if out else None


def pushed_head(proj: Path) -> tuple[str | None, str]:
    """(sha, note): the commit ci-check reads when no --sha is given. HEAD if a remote branch contains it;
    otherwise the newest remote branch tip HEAD contains (CI never saw the local commits; this works with an
    upstream or with explicit-refspec pushes); with none, HEAD, with a note saying CI cannot have run on it."""
    h = head(proj)
    if not h:
        return None, ""
    on_remote = git(proj, "branch", "-r", "--contains", h)
    if on_remote and on_remote.strip():
        return h, ""
    refs = git(proj, "for-each-ref", "refs/remotes", "--merged", "HEAD", "--sort=-committerdate",
               "--format=%(objectname) %(refname:short) %(symref)") or ""
    for line in refs.splitlines():
        parts = line.split()
        if len(parts) == 2:                              # skip symbolic refs such as origin/HEAD
            return parts[0], (f"HEAD {h[:12]} is not pushed; checking {parts[0][:12]} ({parts[1]}), the newest "
                              f"pushed commit it contains (push, then ci-check again)")
    return h, f"HEAD {h[:12]} is not pushed and contains no pushed commit: CI has not run on it"


def _rev(proj: Path, ref: str) -> str | None:
    out = git(proj, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    return out.strip() if out and out.strip() else None


def default_branch(proj: Path) -> str | None:
    """A remote's default branch (<remote>/HEAD, else <remote>/main or <remote>/master). Remotes are tried in this
    order: the upstream's, then origin, then the others. A default branch with another name and no <remote>/HEAD
    is not found (git remote set-head <remote> --auto sets it)."""
    up = git(proj, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    remotes = [r for r in (git(proj, "remote") or "").split() if r]
    order = ([up.strip().split("/", 1)[0]] if up and "/" in up else []) + ["origin"] + remotes
    for remote in dict.fromkeys(r for r in order if r in remotes):
        sym = git(proj, "symbolic-ref", "--quiet", "--short", f"refs/remotes/{remote}/HEAD")
        for ref in ([sym.strip()] if sym and sym.strip() else []) + [f"{remote}/main", f"{remote}/master"]:
            if _rev(proj, ref):
                return ref
    return None


def is_ancestor(proj: Path, a: str, b: str) -> bool:
    """a is b or an ancestor of b."""
    import subprocess as sp
    return sp.run(["git", "-C", str(proj), "merge-base", "--is-ancestor", a, b], capture_output=True).returncode == 0


def ci_base(proj: Path, st: dict, sha: str) -> tuple[str | None, str]:
    """(base sha, where it came from) for the commits a CI run at sha covers: the last green CI commit (or, after
    a rewrite, its common ancestor with sha), else where sha left the remote's default branch. Not sha itself
    (an empty range picks nothing and would turn every CI failure into a miss), except for a re-run of the last
    green commit: nothing changed, so a failure there is a miss to triage (usually flaky). None: nothing
    earlier to compare with; the failures are 'uncompared'."""
    if st.get("last_green") == sha:
        return sha, "re-run of the last green CI commit: nothing changed"
    cands = [(st.get("last_green"), "last green CI run")]
    db = default_branch(proj)
    if db:
        cands.append((db, f"where it left {db}"))
    for ref, why in cands:
        if not ref or not _rev(proj, ref):
            continue
        mb = git(proj, "merge-base", ref, sha)
        mb = mb.strip() if mb else ""
        if mb and mb != sha:
            return mb, why
    return None, "no earlier commit to compare with"


def default_base(proj: Path, at: Path | None = None) -> str:
    """Where local selection starts: the newest commit CI has reported on (the last green run, else the last
    finished run) that HEAD contains, so the range holds every change CI has not judged yet. Before CI has reported
    on any commit in HEAD's history: where HEAD left the remote's default branch, else the upstream, else HEAD.
    (The upstream alone is wrong after a push: it is HEAD itself, the range is empty and nothing is picked while CI
    has not finished.)"""
    g = at or proj                     # a sprint worktree: its HEAD, the project's CI state (one repository)
    head = _rev(g, "HEAD")
    if head:
        st = ci_state(proj)
        for key in ("last_green", "last_checked"):
            c = _rev(g, str(st.get(key) or ""))
            if c and (c == head or is_ancestor(g, c, head)):
                return c
        db = default_branch(g)
        if db:
            mb = git(g, "merge-base", db, head)
            if mb and mb.strip():
                return mb.strip()
    up = git(g, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    return up.strip() if up and up.strip() else "HEAD"


def local_select(proj: Path, cfg: dict, base: str | None = None, at: Path | None = None) -> dict:
    """Selection for a local run. With the default base, the tests CI failed at that base are picked too: a range
    that starts at a red CI commit must not leave its failures unrun. at: the project folder inside a sprint
    worktree, whose tree is selected over (the CI state stays the project's)."""
    explicit = base is not None
    base = base or default_base(proj, at)
    g = at or proj
    sel = select(g, cfg, base)
    st = ci_state(proj)
    if not explicit and st.get("last_checked") and _rev(g, base) == _rev(g, st["last_checked"]):
        for s in st.get("failed", []):
            if s in set(all_specs(g, cfg)):
                sel["selected"].setdefault(s, []).append({"rule": "ci_failed", "trigger": base,
                                                          "via": "failed in CI at the base"})
        sel["selected"] = {s: sel["selected"][s] for s in sorted(sel["selected"])}
        sel["all"] = sel["fallback"] or (bool(sel["total_specs"]) and len(sel["selected"]) == sel["total_specs"])
    return sel


# --------------------------------------------------------------------------- changes

def changes(proj: Path, base: str, head_ref: str | None = None) -> dict[str, list[str]]:
    """{file: changed lines (+/-, without the marker)} between base and head_ref (None: the working tree, plus
    untracked files). Paths are relative to the project folder."""
    rng = [base, head_ref] if head_ref else [base]
    names = git(proj, "diff", "--name-only", "--relative", "--no-renames", *rng, "--", ".")
    if names is None:
        lib.die(f"git diff against {base} failed (is {proj} a git repository, and {base} a commit?)")
    files = [f for f in names.splitlines() if f.strip()]
    if not head_ref:
        others = git(proj, "ls-files", "-o", "--exclude-standard", "--", ".") or ""
        files += [f for f in others.splitlines() if f.strip()]
    out: dict[str, list[str]] = {}
    for f in sorted(set(files)):
        if lib._is_harness_path(f):
            continue
        d = git(proj, "diff", "-U0", "--relative", "--no-renames", *rng, "--", f)
        if d:
            out[f] = [ln[1:] for ln in d.splitlines()
                      if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]
        else:          # untracked: every line is new
            out[f] = read(proj, f).splitlines()
    return out


# --------------------------------------------------------------------------- graph

def load_graph(proj: Path, cfg: dict) -> dict[str, set[str]] | None:
    """Reverse import graph {file: files that import it}, or None when the project gives no graph."""
    g = cfg.get("graph")
    if not g:
        return None
    cwd = proj / (g.get("cwd") or ".")
    p = subprocess.run(lib.shell_cmd(g["cmd"]), shell=True, cwd=str(cwd), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=int(g.get("timeout_s", 300)))
    if p.returncode != 0:
        lib.die(f"graph.cmd failed (exit {p.returncode}): {(p.stderr or p.stdout)[-800:]}")
    data = json.loads(p.stdout)
    prefix = (g.get("prefix") or "").strip("/")
    norm = lambda s: ((prefix + "/" if prefix else "") + s.replace("\\", "/").lstrip("./")).lstrip("/")  # noqa: E731
    rev: dict[str, set[str]] = {}
    if g.get("format", "edges") == "depcruise":
        for m in data.get("modules", []):
            src = norm(m["source"])
            rev.setdefault(src, set())
            for d in m.get("dependencies", []):
                if d.get("resolved"):
                    rev.setdefault(norm(d["resolved"]), set()).add(src)
    else:
        for a, b in data.get("edges", []):
            rev.setdefault(norm(b), set()).add(norm(a))
            rev.setdefault(norm(a), set())
    out = g.get("exclude")          # files whose effect a rule models better than their importers do
    if out:
        rev = {f: {i for i in imp if not match(i, out)} for f, imp in rev.items() if not match(f, out)}
    return rev


def dependents(rev: dict[str, set[str]] | None, changed: list[str]) -> set[str]:
    """The changed files and everything that imports them, directly or not."""
    seen = set(changed)
    todo = list(changed)
    while rev is not None and todo:
        f = todo.pop()
        for d in rev.get(f, ()):
            if d not in seen:
                seen.add(d)
                todo.append(d)
    return seen


def helpers(rev: dict[str, set[str]] | None, spec: str, globs) -> list[str]:
    """The test helpers (files matching the `support` globs) a test imports, directly or through other helpers:
    their text counts as the test's own when rules look for a URL or a text in it."""
    if rev is None or not globs:
        return []
    fwd = _forward(rev)
    seen, todo = set(), [spec]
    while todo:
        for d in fwd.get(todo.pop(), ()):
            if d not in seen and match(d, globs):
                seen.add(d)
                todo.append(d)
    return sorted(seen)


_FWD: dict[int, tuple[dict, dict[str, set[str]]]] = {}


def _forward(rev: dict[str, set[str]]) -> dict[str, set[str]]:
    """The forward graph {file: files it imports}, built once per reverse graph."""
    hit = _FWD.get(id(rev))
    if hit is None or hit[0] is not rev:
        fwd: dict[str, set[str]] = {}
        for b, importers in rev.items():
            for a in importers:
                fwd.setdefault(a, set()).add(b)
        _FWD.clear()
        _FWD[id(rev)] = hit = (rev, fwd)
    return hit[1]


# --------------------------------------------------------------------------- rules

PARAM_DEFAULT = r"\[[^\]]+\]"
# A URL starts right after a string quote, a template interpolation (`${base}/x`) or a host (`//host:port/x`), never
# inside a comment (`// note`) or a regex literal (`/dig/`); it ends at the string end, a query or a fragment.
URL_START = r"(?:[\"'`}]|//[\w.-]+(?::\d+)?)"
URL_END = r"(?=[\"'`?#\s)]|/[\"'`?#\s)]|$)"


def path_token_regex(rule: dict, f: str) -> re.Pattern | None:
    tok = f
    for a, b in rule.get("transforms", []):
        tok = re.sub(a, b, tok)
    if tok is None:
        return None
    parts = re.split(f"({rule.get('param', PARAM_DEFAULT)})", tok)
    body = "".join(r"[^/\"'`?#\s]+" if re.fullmatch(rule.get("param", PARAM_DEFAULT), p) else re.escape(p)
                   for p in parts if p)
    if not body:
        body = "/"
    return re.compile(URL_START + body + URL_END)


def apply_rules(proj: Path, cfg: dict, changed: dict[str, list[str]], affected: set[str], specs: list[str],
                texts: dict[str, str]) -> dict[str, list[dict]]:
    """{spec: [reason, …]} from the rules."""
    picked: dict[str, list[dict]] = {}

    def add(spec: str, rule: str, trigger: str, via: str) -> None:
        picked.setdefault(spec, []).append({"rule": rule, "trigger": trigger, "via": via})

    for rule in cfg.get("rules", []):
        kind, rid = rule["kind"], rule["id"]
        if kind == "path_token":
            for f in sorted(x for x in affected if match(x, rule["files"])):
                rx = path_token_regex(rule, f)
                if rx is None:
                    continue
                for s in specs:
                    m = rx.search(texts[s])
                    if m:
                        add(s, rid, f, m.group(0))
        elif kind == "diff_tokens":
            rx = re.compile(rule["token_regex"])
            min_len = int(rule.get("min_length", 4))
            for f in sorted(x for x in changed if match(x, rule["files"])):
                toks = {t for ln in changed[f] for t in rx.findall(ln)}
                toks = {t if isinstance(t, str) else next((x for x in t if x), "") for t in toks}
                for t in sorted(x for x in toks if len(x) >= min_len):
                    for s in specs:
                        if t in texts[s]:
                            add(s, rid, f, t)
        elif kind == "name_match":
            rx = re.compile(rule["capture"])
            for f in sorted(x for x in affected if match(x, rule["files"])):
                m = rx.search(f)
                if not m:
                    continue
                spec_rx = rule["spec_regex"]
                for i, g in enumerate(m.groups(), 1):
                    spec_rx = spec_rx.replace("{" + str(i) + "}", re.escape(g or ""))
                for s in specs:
                    if re.search(spec_rx, s):
                        add(s, rid, f, spec_rx)
        elif kind == "content_ref":
            # a test that mentions a changed file by a name derived from its path (e.g. a fixture, a page object)
            for f in sorted(x for x in affected if match(x, rule["files"])):
                tok = f
                for a, b in rule.get("transforms", []):
                    tok = re.sub(a, b, tok)
                if not tok:
                    continue
                for s in specs:
                    if tok in texts[s]:
                        add(s, rid, f, tok)
    return picked


# --------------------------------------------------------------------------- selection

def select(proj: Path, cfg: dict, base: str, head_ref: str | None = None, *,
           rev: dict[str, set[str]] | None = None, graph_loaded: bool = False) -> dict:
    changed = changes(proj, base, head_ref)
    specs = all_specs(proj, cfg)
    if not graph_loaded:
        rev = load_graph(proj, cfg)
    affected = dependents(rev, list(changed))
    texts = {s: read(proj, s) + "".join("\n" + read(proj, h) for h in helpers(rev, s, cfg.get("support")))
             for s in specs}
    picked: dict[str, list[dict]] = {}

    reach = {c: dependents(rev, [c]) for c in changed}
    for s in specs:                                   # (1) the import graph, and a changed test itself
        if s in changed:
            picked.setdefault(s, []).append({"rule": "changed", "trigger": s, "via": "the test changed"})
        elif s in affected:
            trigger = next((c for c in changed if s in reach[c]), "?")
            picked.setdefault(s, []).append({"rule": "graph", "trigger": trigger, "via": "imports"})
    for s, rs in apply_rules(proj, cfg, changed, affected, specs, texts).items():     # (2) rules
        picked.setdefault(s, []).extend(rs)
    for w in cfg.get("widen", []):                    # (3) shared paths
        hits = [c for c in changed if match(c, w["paths"])]
        if hits:
            for s in specs:
                if match(s, w["specs"]):
                    picked.setdefault(s, []).append({"rule": "widen", "trigger": hits[0], "via": w.get("why", "")})

    # A changed file is accounted for when it, or a file that imports it, is a test, or is the trigger of a pick
    # (a rule or a widen entry that picked a test through it). A file a rule reads but picks nothing through is
    # not: a route whose URL no test names would otherwise select no test at all. Being in the graph alone says
    # nothing either: a file whose importers reach none of these (a module wired up outside the import graph)
    # would select no test.
    spec_set = set(specs)
    triggers = {r["trigger"] for rs in picked.values() for r in rs if r["rule"] not in ("changed", "graph")}
    for w in cfg.get("widen", []):
        if any(match(s, w["specs"]) for s in specs):
            triggers |= {c for c in changed if match(c, w["paths"])}
    unmapped = [c for c in changed
                if not match(c, cfg.get("ignore", []))
                and not any(f in spec_set or f in triggers for f in reach[c])]
    everything = bool(unmapped) and cfg.get("fallback", "all") == "all"
    if everything:                                    # (4) an unknown change never selects less
        for s in specs:
            picked.setdefault(s, []).append({"rule": "fallback", "trigger": unmapped[0],
                                             "via": "a changed file nothing accounts for"})
    return {"base": base, "head": head_ref or "worktree", "changed": sorted(changed), "unmapped": unmapped,
            "fallback": everything, "all": everything or (bool(specs) and len(picked) == len(specs)), "total_specs": len(specs),
            "selected": {s: picked[s] for s in sorted(picked)}, "adapter_hash": lib.canonical_hash(cfg)}


def record(proj: Path, sel: dict) -> None:
    lib.append_jsonl(idir(proj) / "selections.jsonl",
                     {"at": lib.utc_now(), "sha": head(proj), **{k: sel[k] for k in
                      ("base", "head", "all", "total_specs", "adapter_hash", "unmapped")},
                      "selected": sorted(sel["selected"])})


# --------------------------------------------------------------------------- CI

def failed_tests(report: dict, fmt: str) -> tuple[set[str], set[str]]:
    """(failed test files, flaky test files) from a CI test report."""
    failed, flaky = set(), set()
    if fmt == "playwright-json":
        def walk(suite: dict, file: str | None) -> None:
            file = suite.get("file") or file
            for sp in suite.get("specs", []):
                f = (sp.get("file") or file or "").replace("\\", "/")
                for t in sp.get("tests", []):
                    st = t.get("status")
                    if st == "unexpected":
                        failed.add(f)
                    elif st == "flaky":
                        flaky.add(f)
            for s in suite.get("suites", []):
                walk(s, file)
        for s in report.get("suites", []):
            walk(s, None)
    elif fmt == "failed-list":
        failed = {x.strip() for x in report.get("failed", []) if x.strip()}
        flaky = {x.strip() for x in report.get("flaky", []) if x.strip()}
    return failed, flaky


def spec_path(proj: Path, cfg: dict, f: str) -> str:
    """A report's test file path as a project-relative test path (reports often drop the test folder)."""
    specs = all_specs(proj, cfg)
    if f in specs:
        return f
    # only at a folder boundary: a bare "settings.spec.ts" must not also match "catalog-hours-settings.spec.ts"
    ends = [s for s in specs if s.endswith("/" + f.lstrip("/"))]
    return ends[0] if len(ends) == 1 else f


def gh_ci(proj: Path, ci: dict, sha: str) -> dict:
    """{state: pending|missing|broken|done, conclusion, run_id, url, report?} for the CI run of sha on GitHub."""
    wf = ci.get("workflow")
    args = ["gh", "run", "list", "--commit", sha, "--json", "databaseId,status,conclusion,url,event,workflowName"]
    if wf:
        args += ["--workflow", wf]
    p = subprocess.run(args, cwd=str(proj), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        return {"state": "missing", "why": (p.stderr or p.stdout).strip()[-300:]}
    runs = json.loads(p.stdout or "[]")
    ev = ci.get("event")
    runs = [r for r in runs if not ev or r.get("event") == ev]
    if not runs:
        return {"state": "missing", "why": f"no CI run for {sha[:12]}"}
    r = runs[0]
    out = {"run_id": r["databaseId"], "url": r.get("url"), "conclusion": r.get("conclusion")}
    if r.get("status") != "completed":
        return {**out, "state": "pending"}
    tmp = Path(tempfile.mkdtemp(prefix="aeom-ci-"))
    d = subprocess.run(["gh", "run", "download", str(r["databaseId"]), "-n", ci["artifact"], "-D", str(tmp)],
                       cwd=str(proj), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if d.returncode != 0:
        # A download that failed (network, proxy, a slow 30 MB artifact) says nothing about the run: never call it "broken"
        # (that turns every gate red as "CI ran no tests"). It is "missing": the next ci-check downloads again.
        return {**out, "state": "missing",
                "why": f"could not download artifact '{ci['artifact']}' of CI run {r['databaseId']}: "
                       f"{(d.stderr or d.stdout).strip()[-300:]}"}
    rep = next(iter(tmp.rglob(Path(ci["report"]).name)), None)
    if rep is None:
        return {**out, "state": "broken",
                "why": f"CI run {r['databaseId']} ended {r.get('conclusion')} with no '{ci['report']}' in "
                       f"artifact '{ci['artifact']}' (a workflow that never ran its tests?)"}
    return {**out, "state": "done", "report": json.loads(rep.read_text(encoding="utf-8", errors="replace"))}


def cmd_ci(proj: Path, ci: dict, sha: str) -> dict:
    """CI systems other than GitHub: ci.status_cmd (with {sha}) prints JSON
    {"state": "pending|missing|done", "conclusion": "success|failure", "url": "...", "report_file": "..."}."""
    p = subprocess.run(lib.shell_cmd(ci["status_cmd"].replace("{sha}", sha)), shell=True, cwd=str(proj), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=300)
    if p.returncode != 0:
        return {"state": "missing", "why": (p.stderr or p.stdout).strip()[-300:]}
    res = json.loads(p.stdout)
    if res.get("state") == "done":
        rf = res.get("report_file")
        if not rf or not (proj / rf).exists():
            return {**res, "state": "broken", "why": f"CI finished {res.get('conclusion')} with no test report"}
        res["report"] = lib.load_json(proj / rf)
    return res


def ci_result(proj: Path, cfg: dict, sha: str) -> dict:
    ci = cfg.get("ci") or {}
    if ci.get("provider") == "command":
        return cmd_ci(proj, ci, sha)
    if ci.get("provider", "github") == "github" and ci.get("artifact"):
        return gh_ci(proj, ci, sha)
    return {"state": "missing", "why": "impact.json#ci is not configured"}


def ci_state(proj: Path) -> dict:
    p = idir(proj) / "ci_state.json"
    return lib.load_json(p) if p.exists() else {}


def misses(proj: Path) -> dict[str, dict]:
    """{id: folded state} from the append-only misses log."""
    out: dict[str, dict] = {}
    for e in lib.read_jsonl(idir(proj) / "misses.jsonl"):
        m = out.setdefault(e["id"], {"id": e["id"]})
        m.update({k: v for k, v in e.items() if k not in ("event",)})
        m["status"] = {"open": "open", "triage": "triaged", "closed": "closed"}.get(e["event"], m.get("status"))
    return out


def recheck_unresolved_spec_misses(proj: Path, cfg: dict) -> list[dict]:
    """Misses recorded under a report name that did not resolve to one test path (before spec_path matched only at a
    folder boundary, "settings.spec.ts" also matched "catalog-hours-settings.spec.ts" and stayed bare, so it was never
    in the selection). Each one not closed yet is resolved again and selected again over its own base with the adapter
    snapshot it was recorded with; when that picks the resolved test it closes as not_a_miss, with the reasons as
    evidence. One that is still not picked stays as it was: it is a real miss."""
    out = []
    specs = set(all_specs(proj, cfg))
    for m in misses(proj).values():
        if m.get("status") == "closed" or m.get("spec") in specs:
            continue
        spec = spec_path(proj, cfg, str(m.get("spec", "")))
        snap = idir(proj) / "adapters" / str(m.get("adapter", ""))
        base = _rev(proj, str(m.get("base", "")))
        if spec not in specs or not snap.is_file() or not base or not _rev(proj, m["sha"]):
            continue
        snap_cfg = lib.load_json(snap)
        if lib.canonical_hash(snap_cfg)[:16] != snap.stem:
            continue                                     # an edited snapshot proves nothing
        sel = select(proj, snap_cfg, base, m["sha"])
        if spec not in sel["selected"]:
            continue
        reasons = "; ".join(f"{r['rule']}: {r['trigger']}" for r in sel["selected"][spec][:3])
        lib.append_jsonl(idir(proj) / "misses.jsonl", {
            "id": m["id"], "event": "closed", "at": lib.utc_now(), "cause": "not_a_miss", "actor": "impact.py",
            "spec": spec, "evidence": f"recorded under the unresolved name {m.get('spec')}; it is {spec}, and over "
                                      f"{base[:12]}..{m['sha'][:12]} the adapter {snap.name} picks it: {reasons}"})
        out.append({"id": m["id"], "spec": spec, "closed": "not_a_miss", "base": base,
                    "why": f"recorded under the unresolved name {m.get('spec')}"})
    return out


def recheck_empty_range_misses(proj: Path, st: dict) -> list[dict]:
    """Misses recorded over an empty range (changed == [], before ci_base existed the base could be the CI commit
    itself) were never selection misses. Each untriaged one is selected again over ci_base with the adapter
    snapshot it was recorded with; when that picks its test it closes as not_a_miss, with the reasons as
    evidence. One that is still not picked stays open: it is a real miss."""
    out = []
    for m in misses(proj).values():
        if m.get("status") != "open" or m.get("changed") != [] or "base_why" in m:
            continue                                     # base_why: recorded by ci_base, not the old bug
        snap = idir(proj) / "adapters" / str(m.get("adapter", ""))
        old_base = _rev(proj, str(m.get("base", "")))
        if not snap.is_file() or not _rev(proj, m["sha"]) or not old_base or not is_ancestor(proj, m["sha"], old_base):
            continue                                     # the bug's signature: the base already contained the commit
        snap_cfg = lib.load_json(snap)
        if lib.canonical_hash(snap_cfg)[:16] != snap.stem:
            continue                                     # an edited snapshot proves nothing
        base, why = ci_base(proj, st, m["sha"])
        if not base or base == m["sha"]:
            continue
        sel = select(proj, snap_cfg, base, m["sha"])
        if m["spec"] not in sel["selected"]:
            continue
        reasons = "; ".join(f"{r['rule']}: {r['trigger']}" for r in sel["selected"][m["spec"]][:3])
        lib.append_jsonl(idir(proj) / "misses.jsonl", {
            "id": m["id"], "event": "closed", "at": lib.utc_now(), "cause": "not_a_miss", "actor": "impact.py",
            "base": base, "evidence": f"recorded over an empty range ({m.get('base')}..{m['sha'][:12]}); over "
                                      f"{base[:12]}..{m['sha'][:12]} ({why}) the adapter {snap.name} picks it: "
                                      f"{reasons}"})
        out.append({"id": m["id"], "spec": m["spec"], "closed": "not_a_miss", "base": base})
    return out


def open_problems(proj: Path) -> list[str]:
    """What turns every gate stage red: open or untriaged misses, and a CI that runs no tests."""
    if not (proj / ".aeom" / CONFIG).exists():
        return []
    probs = []
    for m in misses(proj).values():
        if m.get("status") != "closed":
            what = ("untriaged" if m["status"] == "open" else f"cause {m.get('cause')}, fix not verified")
            probs.append(f"impact miss {m['id']} ({what}): {m['spec']} failed in CI at {m['sha'][:12]} but the "
                         f"selection did not pick it — impact.py triage / verify-fix")
    st = ci_state(proj)
    if st.get("broken"):
        probs.append(f"CI ran no tests at {st['broken']['sha'][:12]}: {st['broken']['why']} — fix CI, then "
                     f"impact.py ci-check")
    return probs


def ci_check(proj: Path, cfg: dict, sha: str | None, report_file: str | None, conclusion: str | None) -> dict:
    note = ""
    if not sha:
        sha, note = pushed_head(proj)
    if not sha:
        lib.die("no commit to check: give --sha, or run inside a git repository with a commit")
    full = _rev(proj, sha)
    if not full:
        lib.die(f"--sha {sha} is not a commit in {proj}")
    sha = full
    ci = cfg.get("ci") or {}
    st = ci_state(proj)
    rechecked = recheck_empty_range_misses(proj, st) + recheck_unresolved_spec_misses(proj, cfg)
    if report_file:
        res = {"state": "done", "conclusion": conclusion or "failure", "run_id": "file", "url": report_file,
               "report": lib.load_json(Path(report_file))}
    elif ci.get("provider") == "command" or ci.get("artifact"):
        res = ci_result(proj, cfg, sha)
    else:
        lib.die("impact.json#ci needs provider github (artifact, report) or command (status_cmd), or --report FILE")
    out = {"sha": sha, "state": res["state"], "run": res.get("url"), "misses": [], "caught": [], "uncompared": [],
           "flaky": []}
    if note:
        out["note"] = note
    if rechecked:
        out["rechecked"] = rechecked
    if res["state"] in ("pending", "missing"):
        out["why"] = res.get("why", "CI has not finished")
        return out
    if res["state"] == "broken":
        st["broken"] = {"sha": sha, "why": res["why"], "at": lib.utc_now()}
        lib.write_json_atomic(idir(proj) / "ci_state.json", st)
        out["why"] = res["why"]
        return out
    st.pop("broken", None)
    failed, flaky = failed_tests(res["report"], ci.get("format", "playwright-json"))
    failed = {spec_path(proj, cfg, f) for f in failed}
    out["flaky"] = sorted(spec_path(proj, cfg, f) for f in flaky)
    base, base_why = ci_base(proj, st, sha)
    out["base"] = f"{base[:12]} ({base_why})" if base else base_why
    if failed and not base:
        out["uncompared"] = sorted(failed)      # nothing to compare with: neither caught nor a miss
    elif failed:
        sel = select(proj, cfg, base, sha)
        lock = lib.file_lock(idir(proj) / "misses.jsonl")      # two ci-checks at once: one id per miss
        lock.__enter__()
        known = {(m["sha"], m["spec"]) for m in misses(proj).values()}
        n = len(misses(proj))
        for f in sorted(failed):
            if f in sel["selected"]:
                out["caught"].append(f)
            elif (sha, f) not in known:
                n += 1
                mid = f"M-{n:03d}"
                snap = idir(proj) / "adapters" / f"{sel['adapter_hash'][:16]}.json"
                snap.parent.mkdir(parents=True, exist_ok=True)
                if not snap.exists():
                    lib.write_json_atomic(snap, cfg)
                lib.append_jsonl(idir(proj) / "misses.jsonl",
                                 {"id": mid, "event": "open", "at": lib.utc_now(), "sha": sha, "base": base,
                                  "base_why": base_why,
                                  "spec": f, "run": res.get("url"), "changed": sel["changed"],
                                  "adapter": snap.name})
                out["misses"].append({"id": mid, "spec": f})
        lock.__exit__(None, None, None)
    out["ci_failed"] = bool(failed) or res.get("conclusion") != "success"
    lg = st.get("last_green")
    if not out["ci_failed"] and (not lg or not _rev(proj, lg) or is_ancestor(proj, lg, sha)):
        st["last_green"] = sha                   # never moves backwards (a fallback commit, an older re-run)
    st["last_checked"] = sha
    st["failed"] = sorted(failed)                # local selection from this commit re-runs them (local_select)
    lib.write_json_atomic(idir(proj) / "ci_state.json", st)
    return out


# --------------------------------------------------------------------------- triage and verify-fix

def triage(proj: Path, mid: str, cause: str, evidence: str, fix_commit: str | None, actor: str) -> str:
    m = misses(proj).get(mid)
    if not m:
        lib.die(f"no miss {mid}")
    if m["status"] == "closed":
        lib.die(f"{mid} is already closed")
    if not evidence.strip():
        lib.die("--evidence is required: say what shows the cause (a run, a re-run, a commit)")
    if cause in ("spec_interference", "environment", "env_timing"):
        if not fix_commit or git(proj, "cat-file", "-e", f"{fix_commit}^{{commit}}") is None:
            lib.die(f"cause {cause} needs --fix-commit: the commit that fixes the tests or CI")
    if cause == "env_timing":
        problems, notes = lib.timing_fix_problems(proj, fix_commit)
        for n in notes:
            print(f"NOTE: {n}")
        if problems:
            lib.die("a timing race is fixed by waiting for proof the app has settled, never by a sleep, a retry or "
                    "a longer timeout (knowledge/recipes/ui-checks-playwright.md#settled):\n  "
                    + "\n  ".join(problems))
    rec = {"id": mid, "event": "triage", "at": lib.utc_now(), "cause": cause, "evidence": evidence,
           "actor": actor}
    if fix_commit:
        rec["fix_commit"] = fix_commit
    lib.append_jsonl(idir(proj) / "misses.jsonl", rec)
    if cause == "missing_link":
        return f"{mid} triaged missing_link: change the adapter (.aeom/impact.json), then verify-fix --id {mid}"
    lib.append_jsonl(idir(proj) / "misses.jsonl", {"id": mid, "event": "closed", "at": lib.utc_now(),
                                                   "cause": cause, "actor": actor})
    if cause == "flaky":
        lib.append_jsonl(lib.evidence_dir(proj) / "flaky_log.jsonl",
                         {"ts": lib.utc_now(), "stage": "ci", "group": "e2e", "name": m["spec"],
                          "evidence": evidence})
        return f"{mid} closed as flaky; record a defect for it (defects.py add) — the adapter is unchanged"
    return f"{mid} closed as {cause} (fixed in {fix_commit[:12]}); the adapter is unchanged"


def _rule_map(cfg: dict) -> dict[str, str]:
    return {r["id"]: lib.canonical_hash(r) for r in cfg.get("rules", [])}


def replay_commits(proj: Path, n: int) -> list[str]:
    out = git(proj, "rev-list", "--first-parent", f"--max-count={n}", "HEAD") or ""
    return [c for c in out.split() if git(proj, "rev-parse", "--verify", "--quiet", f"{c}^") is not None]


def verify_fix(proj: Path, cfg: dict, mid: str, actor: str) -> dict:
    m = misses(proj).get(mid)
    if not m:
        lib.die(f"no miss {mid}")
    if m.get("status") != "triaged" or m.get("cause") != "missing_link":
        lib.die(f"{mid} must be triaged as missing_link first (status {m.get('status')}, cause {m.get('cause')})")
    old = lib.load_json(idir(proj) / "adapters" / m["adapter"])
    rep = {"id": mid, "spec": m["spec"], "problems": [], "notes": [
        "replays read the import graph of the current tree for every commit (an approximation)"]}
    for k in STRUCTURAL:
        if lib.canonical_hash(old.get(k)) != lib.canonical_hash(cfg.get(k)):
            rep["problems"].append(f"'{k}' changed: a fix may only add or refine rules (or the graph), never "
                                   f"widen, hide or relax the guards — that needs the owner, outside a fix")
    if lib.canonical_hash((old.get("graph") or {}).get("exclude")) != lib.canonical_hash((cfg.get("graph") or {}).get("exclude")):
        rep["problems"].append("'graph.exclude' changed: leaving files out of the graph needs the owner, outside a fix")
    o, n = _rule_map(old), _rule_map(cfg)
    changed_rules = sorted(r for r in n if o.get(r) != n[r])
    graph_changed = lib.canonical_hash(old.get("graph")) != lib.canonical_hash(cfg.get("graph"))
    if not changed_rules and not graph_changed:
        rep["problems"].append("the adapter has no new or changed rule and the same graph: nothing was fixed")
    stem = Path(m["spec"]).name.split(".")[0]
    for r in cfg.get("rules", []):
        if r["id"] in changed_rules:
            blob = json.dumps(r)
            if m["spec"] in blob or (len(stem) > 3 and stem in blob) or _regex_names(r, m["spec"], stem):
                rep["problems"].append(f"rule {r['id']} names the failed test ({m['spec']}): a rule must describe "
                                       f"the kind of link, not the test that was missed")
            if r["kind"] == "name_match" and not re.search(r"\{\d+\}", r.get("spec_regex", "")):
                rep["problems"].append(f"rule {r['id']}: a name_match spec_regex must use a capture ({{1}}, …): "
                                       f"without one it picks the same tests whatever changed")
    rev = load_graph(proj, cfg)
    fixed_reasons = set(changed_rules) | ({"graph"} if graph_changed else set())
    m_base = _rev(proj, str(m.get("base", "")))
    if not m_base:
        lib.die(f"{mid}: its base {m.get('base')} no longer resolves to a commit; re-run ci-check --sha {m['sha'][:12]}")
    sel = select(proj, cfg, m_base, m["sha"], rev=rev, graph_loaded=True)
    why = [r["rule"] for r in sel["selected"].get(m["spec"], [])]
    if not set(why) & fixed_reasons:
        rep["problems"].append(f"re-selecting {m['sha'][:12]} does not pick {m['spec']} through the change "
                               f"(reasons now: {why or 'none'})")
    rep["miss_replay"] = {"picked": m["spec"] in sel["selected"], "reasons": why}

    g = guards(cfg)
    commits = replay_commits(proj, int(g["replay_commits"]))
    measured = changed_rules + (["graph"] if graph_changed else [])
    fires = {r: 0 for r in measured}
    share = {r: [] for r in measured}
    others = 0                           # replayed commits other than the miss commit, where the rule must fire
    old_rev = load_graph(proj, old) if graph_changed else rev
    for c in commits:
        new_sel = select(proj, cfg, f"{c}^", c, rev=rev, graph_loaded=True)
        old_sel = select(proj, old, f"{c}^", c, rev=old_rev, graph_loaded=True)
        if new_sel["fallback"]:          # an unknown change picks everything anyway: says nothing about a rule
            continue
        is_miss = c == m["sha"]
        others += 0 if is_miss else 1
        added = set(new_sel["selected"]) - set(old_sel["selected"])
        for r in measured:
            by_r = {s for s, rs in new_sel["selected"].items() if any(x["rule"] == r for x in rs)}
            if r == "graph":             # what the new graph picks that the old one did not: the same guards apply
                by_r -= {s for s, rs in old_sel["selected"].items() if any(x["rule"] == "graph" for x in rs)}
            if by_r:
                fires[r] += 0 if is_miss else 1
                share[r].append(len(by_r) / max(1, new_sel["total_specs"]))
        rep.setdefault("replayed", []).append({"commit": c[:12], "added": sorted(added)})
    for r in measured:
        avg = sum(share[r]) / len(share[r]) if share[r] else 0.0
        cshare = fires[r] / max(1, others)
        rep.setdefault("rules", {})[r] = {"fires_share": round(cshare, 3), "avg_spec_share": round(avg, 3),
                                          "commits": others}
        if avg > g["max_rule_spec_share"]:
            rep["problems"].append(f"rule {r} picks {avg:.0%} of the tests when it fires (guard "
                                   f"{g['max_rule_spec_share']:.0%}): too broad to be one link")
        if others >= g["min_replay_commits"] and cshare > g["max_rule_commit_share"]:
            rep["problems"].append(f"rule {r} fires on {cshare:.0%} of the last {others} other commits (guard "
                                   f"{g['max_rule_commit_share']:.0%}): it does not tell changes apart")
        elif others < g["min_replay_commits"]:
            rep["notes"].append(f"rule {r}: only {others} other commits to replay (guard needs "
                                f"{g['min_replay_commits']}); the commit-share guard was not applied")

    cases = replays(proj)
    for case in cases:
        c_base = _rev(proj, str(case.get("base", "")))
        if not c_base:                   # an old case that held a ref which no longer resolves
            c_base = f"{case['sha']}^"
            rep["notes"].append(f"replay case {case['id']}: base {case.get('base')} no longer resolves; replayed "
                                f"over its parent commit")
        s = select(proj, cfg, c_base, case["sha"], rev=rev, graph_loaded=True)
        if case["spec"] not in s["selected"]:
            rep["problems"].append(f"replay case {case['id']} ({case['spec']} at {case['sha'][:12]}) is no longer "
                                   f"picked")
    rep["ok"] = not rep["problems"]
    if rep["ok"]:
        cases.append({"id": mid, "sha": m["sha"], "base": m_base, "spec": m["spec"], "rules": sorted(fixed_reasons)})
        lib.write_json_atomic(idir(proj) / "replays.json", {"cases": cases})
        lib.append_jsonl(idir(proj) / "misses.jsonl", {"id": mid, "event": "closed", "at": lib.utc_now(),
                                                       "cause": "missing_link", "actor": actor,
                                                       "rules": sorted(fixed_reasons),
                                                       "adapter_hash": lib.canonical_hash(cfg)})
    lib.append_jsonl(idir(proj) / "verify_log.jsonl", {"at": lib.utc_now(), "actor": actor,
                                                       **{k: v for k, v in rep.items() if k != "replayed"}})
    return rep


def _regex_names(rule: dict, spec: str, stem: str) -> bool:
    """True when a pattern of the rule that is matched against test paths names the missed test by itself: a regex
    such as 'sett.ngs' hides the name from a plain substring check. Text between capture placeholders is read
    alone; it must not match four or more characters of the test's own name."""
    pats = [rule.get("spec_regex", "")] if rule["kind"] == "name_match" else []
    for pat in pats:
        for seg in re.split(r"\{\d+\}", pat):
            try:
                rx = re.compile(seg)
            except re.error:
                continue
            for hay in (Path(spec).name, stem):
                mm = rx.search(hay)
                if mm and len(mm.group(0)) >= 4 \
                        and not re.fullmatch(r"\W*(spec|test)\W*([tj]sx?)?", mm.group(0)):   # '.spec.ts' names no test
                    return True
    return False


def replays(proj: Path) -> list[dict]:
    p = idir(proj) / "replays.json"
    return lib.load_json(p).get("cases", []) if p.exists() else []


# --------------------------------------------------------------------------- CLI

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("cmd", choices=["select", "ci-check", "triage", "verify-fix", "status"])
    ap.add_argument("--project", required=True)
    ap.add_argument("--base")
    ap.add_argument("--sha")
    ap.add_argument("--report")
    ap.add_argument("--conclusion", choices=["success", "failure"])
    ap.add_argument("--id")
    ap.add_argument("--cause", choices=CAUSES)
    ap.add_argument("--evidence", default="")
    ap.add_argument("--fix-commit")
    ap.add_argument("--actor", default="agent")
    ap.add_argument("--format", choices=["list", "args"], default="list")
    ap.add_argument("--no-record", action="store_true")
    ap.add_argument("--json", dest="as_json", action="store_true")
    a = ap.parse_args()
    proj = Path(a.project).resolve()
    cfg = load_cfg(proj)
    if cfg is None:
        lib.die(f"{proj} has no .aeom/{CONFIG}: no test selection is configured (every test runs)")

    if a.cmd == "select":
        sel = local_select(proj, cfg, a.base)
        if not a.no_record:
            record(proj, sel)
        if a.as_json:
            print(json.dumps(sel, indent=2))
        elif a.format == "args":
            print("" if sel["all"] else " ".join(sel["selected"]))
        else:
            print(f"{len(sel['selected'])}/{sel['total_specs']} tests picked (base {sel['base']})"
                  + (" — ALL: " + ", ".join(sel["unmapped"][:5]) if sel["unmapped"] else ""))
            for s, rs in sel["selected"].items():
                print(f"  {s}  <- " + "; ".join(f"{r['rule']}: {r['trigger']}" for r in rs[:3]))
        return 0
    if a.cmd == "ci-check":
        out = ci_check(proj, cfg, a.sha, a.report, a.conclusion)
        print(json.dumps(out, indent=2) if a.as_json else
              f"CI {out['state']} at {out['sha'][:12]}: {len(out['misses'])} miss(es) "
              + ", ".join(f"{m['id']} {m['spec']}" for m in out["misses"])
              + (f"; caught {len(out['caught'])}" if out["caught"] else "")
              + (f"; uncompared {len(out['uncompared'])} (no earlier commit to compare with)"
                 if out.get("uncompared") else "")
              + (f" — {out['why']}" if out.get("why") else "")
              + (f"\n  base: {out['base']}" if out.get("base") else "")
              + "".join(f"\n  {r['id']} {r['spec']}: closed as not_a_miss ({r.get('why', 'recorded over an empty range')}; "
                        f"picked over {r['base'][:12]}..)" for r in out.get("rechecked", []))
              + (f"\n  note: {out['note']}" if out.get("note") else ""))
        if out["misses"] or out["state"] == "broken":
            return 1
        return 2 if out["state"] != "done" else (3 if out.get("ci_failed") else 0)
    if a.cmd == "triage":
        if not (a.id and a.cause):
            lib.die("triage needs --id and --cause")
        print(triage(proj, a.id, a.cause, a.evidence, a.fix_commit, a.actor))
        return 0
    if a.cmd == "verify-fix":
        if not a.id:
            lib.die("verify-fix needs --id")
        rep = verify_fix(proj, cfg, a.id, a.actor)
        if a.as_json:
            print(json.dumps(rep, indent=2))
        else:
            print(f"{a.id}: {'ACCEPTED' if rep['ok'] else 'REJECTED'}")
            for p in rep["problems"]:
                print(f"  PROBLEM  {p}")
            for r, v in (rep.get("rules") or {}).items():
                print(f"  rule {r}: fires on {v['fires_share']:.0%} of commits, picks {v['avg_spec_share']:.0%}")
        return 0 if rep["ok"] else 1
    probs = open_problems(proj)
    st = {"misses": list(misses(proj).values()), "ci": ci_state(proj), "replay_cases": len(replays(proj)),
          "problems": probs}
    print(json.dumps(st, indent=2) if a.as_json else ("\n".join(probs) or "no open misses; CI state ok"))
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
