#!/usr/bin/env python3
"""Self-test for AIP-aeom-core-012: test selection by blast radius, CI watching, miss triage and verify-fix.

    python aeom/tests/test_aip012.py

Builds a throwaway git project with a small app, eight e2e specs, an import graph and a fake CI, then drives
scripts/impact.py and scripts/build_gate.py through the whole loop: select, gate narrowing, CI stand-in,
a miss, a rejected widening fix, a rejected fix that names the test, a rejected broad fix, an accepted fix,
and the other triage causes. Exit 0 iff every check behaves as specified.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

if os.name == "nt" and not sys.flags.utf8_mode:
    sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.argv]))
os.environ["PYTHONUTF8"] = "1"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_build_loop as t  # noqa: E402
from test_aip011 import git, set_cfg, gate, names, frozen_acc  # noqa: E402

S, PY = t.S, t.PY
check, run = t.check, t.run
GIT = shutil.which("git")

SPECS = {
    "members": "test('members', async ({ page }) => { await page.goto('/members'); });",
    "staff": "test('staff', async ({ page }) => { await page.goto('/staff/roles'); });",
    "home": "test('home', async ({ page }) => { await page.goto('/'); });",
    "settings": "test('settings', async ({ page }) => { await page.goto('/settings');\n"
                "  await expect(page.getByRole('button', { name: 'Save changes' })).toBeVisible(); });",
    "billing": "test('billing', async ({ page }) => { await page.goto('/billing'); });",
    "profile": "import { PROFILE } from './support/urls';\n"
               "test('profile', async ({ page }) => { await page.goto(PROFILE); });",
    "search": "test('search', async ({ page }) => { await page.goto('/search?q=x'); });",
    "help": "test('help', async ({ page }) => { await page.goto('/help#top'); });",
    "notes": "// a comment that ends in a slash: see /\n"
             "test('notes', async ({ page }) => { expect('dig').toMatch(/dig/); await page.goto('/notes'); });",
}
EDGES = [["src/app/members/page.tsx", "src/shared/ui/Button.tsx"],
         ["src/app/staff/roles/page.tsx", "src/shared/ui/Text.tsx"],
         ["src/app/settings/page.tsx", "src/shared/ui/Text.tsx"],
         ["src/app/page.tsx", "src/shared/ui/Text.tsx"],
         ["src/i18n/index.ts", "messages/en.json"],
         ["src/app/members/page.tsx", "src/i18n/index.ts"],
         ["tests/e2e/profile.spec.ts", "tests/e2e/support/urls.ts"],
         ["src/worker/run.ts", "src/lib/mail.ts"]]


def impact(proj: Path, *args: str) -> subprocess.CompletedProcess:
    return run(str(S / "impact.py"), args[0], "--project", str(proj), *args[1:])


def commit(proj: Path, msg: str) -> str:
    git(proj, "add", "-A")
    git(proj, "commit", "-q", "-m", msg)
    return git(proj, "rev-parse", "HEAD")


def write(proj: Path, rel: str, text: str) -> None:
    p = proj / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def ci_result(proj: Path, sha: str, conclusion: str, failed: list[str] | None, report: bool = True) -> None:
    """What the fake CI says about a commit: a Playwright-shaped report with the failed spec files."""
    rec = {"state": "done", "conclusion": conclusion, "url": f"ci://{sha[:7]}"}
    if report:
        suites = [{"file": f"{n}.spec.ts", "specs": [{"title": n, "tests": [
            {"status": "unexpected" if f"tests/e2e/{n}.spec.ts" in (failed or []) else "expected"}]}]}
                  for n in SPECS]
        write(proj, f"ci/{sha}.report.json", json.dumps({"suites": suites}))
        rec["report_file"] = f"ci/{sha}.report.json"
    write(proj, f"ci/{sha}.json", json.dumps(rec))


def adapter(proj: Path, **over) -> dict:
    cfg = {"version": 1, "specs": ["tests/e2e/*.spec.ts"],
           "graph": {"cmd": f'"{PY}" graph.py', "format": "edges"},
           "rules": [{"id": "route-url", "kind": "path_token", "why": "a route file is the page its URL opens",
                      "files": "src/app/*page.tsx",
                      "transforms": [["^src/app", ""], ["/page\\.tsx$", ""], ["^page\\.tsx$", ""]]}],
           "support": ["tests/e2e/support/*"],
           "ignore": ["docs/*", "ci/*"], "fallback": "all",
           "ci": {"provider": "command", "status_cmd": f'"{PY}" ci_status.py {{sha}}'},
           "guards": {"max_rule_spec_share": 0.25, "max_rule_commit_share": 0.5, "replay_commits": 10}}
    cfg.update(over)
    (proj / ".aeom" / "impact.json").write_text(json.dumps(cfg, indent=2))
    return cfg


def setup(ws: Path) -> tuple[Path, Path]:
    proj = t.make_project(ws)
    (proj / ".gitignore").write_text(".aeom/\nci/\ne2e_args.json\n")   # the fake CI and the arg recorder
    for n, body in SPECS.items():
        write(proj, f"tests/e2e/{n}.spec.ts", body + "\n")
    write(proj, "tests/e2e/support/urls.ts", "export const PROFILE = `${BASE}/profile`;\n")
    for a, b in EDGES:
        if not (proj / a).exists():
            write(proj, a, f"import x from '{b}';\n")
        if not b.endswith(".json") and not (proj / b).exists():
            write(proj, b, "export default 1;\n")
    write(proj, "messages/en.json", '{\n  "save": "Save changes",\n  "title": "Settings"\n}\n')
    write(proj, "docs/readme.md", "notes\n")
    write(proj, "graph.py", "import json\nprint(json.dumps({'edges': " + json.dumps(EDGES) + "}))\n")
    write(proj, "ci_status.py",
          "import json,os,sys\np=os.path.join('ci',sys.argv[1]+'.json')\n"
          "print(open(p).read() if os.path.exists(p) else json.dumps({'state':'missing','why':'no run'}))\n")
    write(proj, "record_args.py", "import sys,json\nopen('e2e_args.json','w').write(json.dumps(sys.argv[1:]))\n")
    adapter(proj)
    set_cfg(proj, stop_stage=None, checks={
        "fast": [{"name": "typecheck", "cmd": f'"{PY}" -c "print(0)"'}],
        "full": [{"name": "e2e", "cmd": f'"{PY}" record_args.py {{specs}}', "select": "impact", "ci": True,
                  "cache": False}]})
    git(proj, "init", "-q", "-b", "main")
    remote = ws / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], capture_output=True)
    git(proj, "remote", "add", "origin", str(remote))
    commit(proj, "app")
    git(proj, "push", "-q", "-u", "origin", "main")
    return proj, remote


def picked(proj: Path) -> dict:
    r = impact(proj, "select", "--json", "--no-record", "--base", "HEAD")
    return json.loads(r.stdout) if r.returncode == 0 else {"error": r.stderr, "selected": {}}


def selection(ws: Path) -> None:
    proj, _ = setup(ws)
    write(proj, "src/shared/ui/Button.tsx", "export default 2;\n")
    sel = picked(proj)
    check("a changed shared component picks the test of the page that imports it (graph + route rule), only it",
          list(sel["selected"]) == ["tests/e2e/members.spec.ts"] and not sel["all"], json.dumps(sel)[:500])
    git(proj, "checkout", "-q", "--", ".")
    write(proj, "src/shared/ui/Text.tsx", "export default 3;\n")
    sel = picked(proj)
    check("a component used by three pages picks exactly their three tests, '/' matched only as the home URL",
          sorted(sel["selected"]) == ["tests/e2e/home.spec.ts", "tests/e2e/settings.spec.ts",
                                      "tests/e2e/staff.spec.ts"], json.dumps(sel)[:600])
    git(proj, "checkout", "-q", "--", ".")
    write(proj, "docs/readme.md", "more notes\n")
    sel = picked(proj)
    check("an ignored change picks nothing (and is not 'all')", sel["selected"] == {} and not sel["all"])
    git(proj, "checkout", "-q", "--", ".")
    write(proj, "src/lib/new_thing.ts", "export const y = 1;\n")
    sel = picked(proj)
    check("a changed file nothing accounts for picks every test (an unknown change never selects less)",
          sel["all"] and len(sel["selected"]) == len(SPECS) and sel["unmapped"] == ["src/lib/new_thing.ts"])
    (proj / "src/lib/new_thing.ts").unlink()
    write(proj, "src/lib/mail.ts", "export default 5;\n")
    sel = picked(proj)
    check("a changed file that is in the graph but whose importers reach no test, route or widen path picks every "
          "test (being in the graph is not being accounted for)",
          sel["all"] and sel["unmapped"] == ["src/lib/mail.ts"], json.dumps(sel)[:500])
    git(proj, "checkout", "-q", "--", ".")
    write(proj, "src/app/profile/page.tsx", "export default 6;\n")
    sel = picked(proj)
    check("a route rule finds a URL kept in a helper the test imports (support globs)",
          list(sel["selected"]) == ["tests/e2e/profile.spec.ts"] and not sel["all"], json.dumps(sel)[:500])
    (proj / "src/app/profile/page.tsx").unlink()
    write(proj, "tests/e2e/support/urls.ts", "export const PROFILE = `${BASE}/profile/`;\n")
    sel = picked(proj)
    check("a changed helper picks the tests that import it (graph), and nothing else",
          list(sel["selected"]) == ["tests/e2e/profile.spec.ts"] and not sel["all"], json.dumps(sel)[:500])
    git(proj, "checkout", "-q", "--", ".")
    base_cfg = json.loads((proj / ".aeom" / "impact.json").read_text())
    adapter(proj, graph=dict(base_cfg["graph"], exclude=["messages/*"]), rules=base_cfg["rules"] + [
        {"id": "message-text", "kind": "diff_tokens", "files": "messages/*.json",
         "token_regex": "\":\\s*\"([^\"]+)\"", "min_length": 4}])
    write(proj, "messages/en.json", '{\n  "save": "Save all",\n  "title": "Settings"\n}\n')
    sel = picked(proj)
    check("a catalogue left out of the graph is linked by its changed texts only, not through every importer",
          list(sel["selected"]) == ["tests/e2e/settings.spec.ts"] and not sel["all"], json.dumps(sel)[:500])
    git(proj, "checkout", "-q", "--", ".")
    adapter(proj)

    # the gate: narrowed below done, everything at done
    write(proj, "src/shared/ui/Button.tsx", "export default 4;\n")
    rep = gate(proj, "full")
    args = json.loads((proj / "e2e_args.json").read_text())
    e2e = next((c for c in rep["checks"] if c["name"] == "e2e"), {})
    check("a 'select: impact' check runs only the picked tests and is marked narrowed (not evidence)",
          args == ["tests/e2e/members.spec.ts"] and e2e.get("narrowed") and rep.get("narrowed"),
          json.dumps(rep)[:700])
    git(proj, "checkout", "-q", "--", ".")
    write(proj, "docs/readme.md", "x\n")
    rep = gate(proj, "full")
    e2e = next((c for c in rep["checks"] if c["name"] == "e2e"), {})
    check("when no test can be affected the check passes without running, still narrowed",
          e2e.get("pass") and e2e.get("narrowed") and "no test" in e2e.get("tail", ""), json.dumps(e2e))
    git(proj, "checkout", "-q", "--", ".")


def ci_loop(ws: Path) -> None:
    proj, _ = setup(ws)
    a = proj / ".aeom"
    base = git(proj, "rev-parse", "HEAD")
    ci_result(proj, base, "success", [])
    r = impact(proj, "ci-check", "--sha", base)
    st = json.loads((a / "impact" / "ci_state.json").read_text())
    check("a green CI run is recorded as the base for the next comparison", r.returncode == 0
          and st.get("last_green") == base, r.stdout + r.stderr)

    rep = gate(proj, "full")
    e2e = next((c for c in rep["checks"] if c["name"] == "e2e"), {})
    check("on a clean, pushed HEAD the CI result stands in for the check (complete, not narrowed)",
          e2e.get("from_ci") and e2e.get("pass") and not rep.get("narrowed") and not (proj / "e2e_args.json").exists(),
          json.dumps(rep)[:700])

    # a change CI catches but selection does not: the message text the settings test asserts on
    write(proj, "messages/en.json", '{\n  "save": "Save all",\n  "title": "Settings"\n}\n')
    sha = commit(proj, "shorter save label")
    git(proj, "push", "-q")
    ci_result(proj, sha, "failure", ["tests/e2e/settings.spec.ts"])
    r = impact(proj, "ci-check", "--sha", sha, "--json")
    out = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
    check("a test that failed in CI but was not picked is recorded as a miss",
          r.returncode == 1 and [m["spec"] for m in out.get("misses", [])] == ["tests/e2e/settings.spec.ts"],
          r.stdout + r.stderr)
    rep = gate(proj, "fast")
    check("an open miss turns even the fast stage red", rep["result"] == "red"
          and any("impact miss M-001" in p for p in rep["problems"]), json.dumps(rep["problems"]))
    r = impact(proj, "ci-check", "--sha", sha)
    check("checking the same CI run again does not open the miss twice",
          len({e["id"] for e in t_jsonl(a / "impact" / "misses.jsonl")}) == 1)

    r = impact(proj, "triage", "--id", "M-001", "--cause", "missing_link", "--evidence", "", "--actor", "agent")
    check("triage needs evidence", r.returncode != 0)
    r = impact(proj, "triage", "--id", "M-001", "--cause", "missing_link", "--actor", "agent", "--evidence",
               "settings.spec asserts the button text 'Save changes' that messages/en.json defines; no edge models "
               "a message text read by a test")
    rep = gate(proj, "fast")
    check("a triaged missing_link miss keeps the gate red until verify-fix accepts a fix",
          r.returncode == 0 and rep["result"] == "red" and any("fix not verified" in p for p in rep["problems"]),
          r.stdout + json.dumps(rep["problems"]))

    good = {"id": "message-text", "kind": "diff_tokens", "why": "a test asserts on a text its page reads from "
            "the message catalogue", "files": "messages/*.json", "token_regex": "\":\\s*\"([^\"]+)\"",
            "min_length": 4}
    cfg = json.loads((a / "impact.json").read_text())

    widened = dict(cfg, widen=[{"paths": ["messages/*"], "specs": ["tests/e2e/*.spec.ts"], "why": "shrug"}])
    (a / "impact.json").write_text(json.dumps(widened))
    r = impact(proj, "verify-fix", "--id", "M-001")
    check("a fix that widens (every test on a messages change) is rejected", r.returncode == 1
          and "'widen' changed" in r.stdout, r.stdout + r.stderr)

    named = dict(cfg, rules=cfg["rules"] + [{"id": "msg", "kind": "name_match", "files": "messages/*.json",
                                             "capture": "messages/(.*)\\.json", "spec_regex": "settings"}])
    (a / "impact.json").write_text(json.dumps(named))
    r = impact(proj, "verify-fix", "--id", "M-001")
    check("a fix that names the missed test is rejected", r.returncode == 1 and "names the failed test" in r.stdout,
          r.stdout + r.stderr)

    broad = dict(cfg, rules=cfg["rules"] + [dict(good, id="any-char", token_regex="(.)", min_length=1)])
    (a / "impact.json").write_text(json.dumps(broad))
    r = impact(proj, "verify-fix", "--id", "M-001")
    check("a fix that picks most tests whenever it fires is rejected by the guards", r.returncode == 1
          and "too broad" in r.stdout, r.stdout + r.stderr)

    fixed = dict(cfg, rules=cfg["rules"] + [good])
    (a / "impact.json").write_text(json.dumps(fixed))
    r = impact(proj, "verify-fix", "--id", "M-001", "--json")
    rep_fix = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
    cases = json.loads((a / "impact" / "replays.json").read_text())["cases"] if (a / "impact" / "replays.json").exists() else []
    check("the correct link (a changed message text found in a test) is accepted and becomes a replay case",
          r.returncode == 0 and rep_fix.get("miss_replay", {}).get("reasons") == ["message-text"]
          and [c["spec"] for c in cases] == ["tests/e2e/settings.spec.ts"], r.stdout + r.stderr)
    rep = gate(proj, "fast")
    check("with the miss closed the gate is green again", rep["result"] == "green", json.dumps(rep["problems"]))

    # a later fix that breaks an earlier replay case is rejected
    (a / "impact.json").write_text(json.dumps(dict(fixed, rules=cfg["rules"] + [dict(good, min_length=40)])))
    write(proj, "src/app/billing/page.tsx", "export default 1;\n")
    sha2 = commit(proj, "billing page")
    git(proj, "push", "-q")
    ci_result(proj, sha2, "failure", ["tests/e2e/billing.spec.ts", "tests/e2e/help.spec.ts"])
    r = impact(proj, "ci-check", "--sha", sha2, "--json")
    out = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
    check("a failure the selection picked is 'caught', one it did not is a miss",
          out.get("caught") == ["tests/e2e/billing.spec.ts"] and [m["spec"] for m in out.get("misses", [])]
          == ["tests/e2e/help.spec.ts"], r.stdout + r.stderr)
    impact(proj, "triage", "--id", "M-002", "--cause", "missing_link", "--evidence", "unclear", "--actor", "agent")
    (a / "impact.json").write_text(json.dumps(dict(fixed, rules=cfg["rules"] + [
        dict(good, min_length=40), {"id": "hash-url", "kind": "content_ref", "files": "src/app/*page.tsx",
                                    "transforms": [["^src/app/billing/page\\.tsx$", "#top"]]}])))
    r = impact(proj, "verify-fix", "--id", "M-002")
    check("a fix that stops an earlier replay case from being picked is rejected", r.returncode == 1
          and "replay case M-001" in r.stdout, r.stdout + r.stderr)

    r = impact(proj, "triage", "--id", "M-002", "--cause", "spec_interference", "--evidence", "x",
               "--actor", "agent")
    check("spec_interference needs the commit that fixed the tests", r.returncode != 0)
    r = impact(proj, "triage", "--id", "M-002", "--cause", "flaky", "--actor", "agent",
               "--evidence", "help.spec failed on the base commit too (run ci://base)")
    check("a flaky miss closes without touching the adapter and is logged as flaky", r.returncode == 0
          and "help.spec.ts" in (a / "evidence" / "flaky_log.jsonl").read_text(), r.stdout + r.stderr)
    (a / "impact.json").write_text(json.dumps(fixed))

    # a CI run with no test report (a workflow that never ran) is a problem on its own
    sha3 = git(proj, "rev-parse", "HEAD")
    ci_result(proj, sha3, "failure", None, report=False)
    r = impact(proj, "ci-check", "--sha", sha3)
    rep = gate(proj, "fast")
    check("a CI run that ran no tests turns the gate red", r.returncode == 1 and rep["result"] == "red"
          and any("CI ran no tests" in p for p in rep["problems"]), r.stdout + json.dumps(rep["problems"]))
    ci_result(proj, sha3, "success", [])
    impact(proj, "ci-check", "--sha", sha3)
    rep = gate(proj, "fast")
    check("a later CI run with tests clears it", rep["result"] == "green", json.dumps(rep["problems"]))

    rep = gate(proj, "done")
    e2e = next((c for c in rep["checks"] if c["name"] == "e2e"), {})
    check("stage done takes the e2e result from CI, never a narrowed local run", e2e.get("from_ci")
          and not e2e.get("narrowed"), json.dumps(e2e))

    # with no --sha: a pushed HEAD is read as itself; local commits CI never saw fall back to the upstream
    r = impact(proj, "ci-check", "--json")
    out = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
    check("ci-check with no --sha reads a pushed HEAD as itself, with no note",
          out.get("sha") == sha3 and out.get("state") == "done" and "note" not in out, r.stdout + r.stderr)
    write(proj, "src/app/help/page.tsx", "export default 2;\n")
    local = commit(proj, "local only, not pushed")
    r = impact(proj, "ci-check", "--json")
    out = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
    check("ci-check with no --sha after a local commit reads the last pushed commit and says why",
          r.returncode == 0 and out.get("sha") == sha3 and local[:12] in out.get("note", "")
          and "not pushed" in out.get("note", ""), r.stdout + r.stderr)
    git(proj, "checkout", "-q", "-b", "side")
    write(proj, "src/app/help/page.tsx", "export default 3;\n")
    side = commit(proj, "side branch, no upstream")
    git(proj, "push", "-q", "origin", "side:side")             # explicit refspec: no upstream is set
    write(proj, "src/app/help/page.tsx", "export default 4;\n")
    local2 = commit(proj, "local after an explicit-refspec push")
    r = impact(proj, "ci-check", "--json")
    out = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
    check("with no upstream (pushed by explicit refspec) ci-check reads the newest pushed commit HEAD contains",
          r.returncode == 2 and out.get("sha") == side and local2[:12] in out.get("note", "")
          and "origin/side" in out.get("note", ""), r.stdout + r.stderr)

    # output through a pipe is UTF-8 even outside Python's UTF-8 mode (Windows: cp1252 turned '—' into U+FFFD)
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
    p = subprocess.run([PY, "-X", "utf8=0", str(S / "impact.py"), "ci-check", "--project", str(proj),
                        "--sha", "HEAD"],
                       capture_output=True, env=env)
    try:
        text, ok = p.stdout.decode("utf-8"), True
    except UnicodeDecodeError:
        text, ok = repr(p.stdout[:200]), False
    check("harness output to a pipe is UTF-8 outside UTF-8 mode (the em dash survives)",
          ok and "—" in text, text + p.stderr.decode("utf-8", "replace"))


def commit_guard(ws: Path) -> None:
    proj, _ = setup(ws)
    for i in range(6):                                   # ordinary history: billing page edits
        write(proj, "src/app/billing/page.tsx", f"export default {i};\n")
        commit(proj, f"billing {i}")
    write(proj, "src/app/billing/page.tsx", "export default 99;\n")
    write(proj, "messages/en.json", '{\n  "save": "Save all",\n  "title": "Settings"\n}\n')
    sha = commit(proj, "billing and label")
    ci_result(proj, sha, "failure", ["tests/e2e/settings.spec.ts"])
    impact(proj, "ci-check", "--sha", sha)
    impact(proj, "triage", "--id", "M-001", "--cause", "missing_link", "--evidence", "label text", "--actor", "agent")
    cfg = json.loads((proj / ".aeom" / "impact.json").read_text())
    always = {"id": "any-source", "kind": "name_match", "files": "src/*", "capture": "^(src)/", "spec_regex": "e2e/se"}
    (proj / ".aeom" / "impact.json").write_text(json.dumps(dict(cfg, rules=cfg["rules"] + [always])))
    r = impact(proj, "verify-fix", "--id", "M-001")
    check("a narrow-looking rule that fires on every commit is rejected by the commit-share guard",
          r.returncode == 1 and "does not tell changes apart" in r.stdout, r.stdout + r.stderr)
    check("a name_match rule without a capture placeholder is rejected", "must use a capture" in r.stdout,
          r.stdout)

    # review 2026-12-06: a regex that spells the missed test's name, and a graph that makes every test import
    # every source file, are both widening in disguise
    hidden = {"id": "msg", "kind": "name_match", "files": "messages/*.json", "capture": "messages/(.*)\\.json",
              "spec_regex": "sett.ngs|{1}"}
    (proj / ".aeom" / "impact.json").write_text(json.dumps(dict(cfg, rules=cfg["rules"] + [hidden])))
    r = impact(proj, "verify-fix", "--id", "M-001")
    check("a rule whose regex spells the missed test's name (sett.ngs) is rejected as naming the test",
          r.returncode == 1 and "names the failed test" in r.stdout, r.stdout + r.stderr)
    srcs = sorted(str(x.relative_to(proj)).replace("\\", "/") for x in (proj / "src").rglob("*.tsx"))
    wide = [[f"tests/e2e/{n}.spec.ts", s] for n in SPECS for s in srcs + ["messages/en.json"]]
    write(proj, "graph_wide.py", "import json\nprint(json.dumps({'edges': " + json.dumps(EDGES + wide) + "}))\n")
    (proj / ".aeom" / "impact.json").write_text(json.dumps(dict(cfg, graph=dict(cfg["graph"],
                                                                                 cmd=f'"{PY}" graph_wide.py'))))
    r = impact(proj, "verify-fix", "--id", "M-001")
    check("a graph change that makes every test import every source file is rejected by the share guards",
          r.returncode == 1 and "rule graph picks" in r.stdout, r.stdout + r.stderr)
    (proj / ".aeom" / "impact.json").write_text(json.dumps(cfg))


def local_base(ws: Path) -> None:
    """Review 2026-12-06: local selection after a push. The base was the upstream, which right after a push is HEAD
    itself: nothing was picked while CI had not finished, and the full gate went green without running e2e."""
    proj, _ = setup(ws)
    sha = git(proj, "rev-parse", "HEAD")
    ci_result(proj, sha, "failure", ["tests/e2e/help.spec.ts"])
    impact(proj, "ci-check", "--sha", sha)
    sel = json.loads(impact(proj, "select", "--json", "--no-record").stdout or "{}")
    check("with no change since the last CI run, local selection re-runs the tests CI failed there",
          list(sel.get("selected", {})) == ["tests/e2e/help.spec.ts"]
          and sel["selected"]["tests/e2e/help.spec.ts"][0]["rule"] == "ci_failed", json.dumps(sel)[:500])
    write(proj, "src/shared/ui/Button.tsx", "export default 7;\n")
    commit(proj, "button")
    git(proj, "push", "-q")
    sel = json.loads(impact(proj, "select", "--json", "--no-record").stdout or "{}")
    check("after a push, local selection still covers the commits CI has not reported on",
          sorted(sel.get("selected", {})) == ["tests/e2e/help.spec.ts", "tests/e2e/members.spec.ts"],
          json.dumps(sel)[:500])
    rep = gate(proj, "full")
    args = json.loads((proj / "e2e_args.json").read_text()) if (proj / "e2e_args.json").exists() else None
    check("the full gate on a pushed tree with CI pending runs the picked tests (it used to pick none)",
          sorted(args or []) == ["tests/e2e/help.spec.ts", "tests/e2e/members.spec.ts"], json.dumps(rep)[:600])

    # gate evidence is bound to the tree: it must work in a git project whose .gitignore holds .aeom/
    sys.path.insert(0, str(S))
    import aeom_lib  # noqa: E402
    t1 = aeom_lib.content_tree(proj)
    write(proj, "src/shared/ui/Button.tsx", "export default 8;\n")
    t2 = aeom_lib.content_tree(proj)
    commit(proj, "button 8")
    t3 = aeom_lib.content_tree(proj)
    check("the tree identity works with .aeom/ ignored: an edit changes it, committing the same code does not",
          bool(t1) and bool(t2) and t1 != t2 and t2 == t3, f"{t1} {t2} {t3}")

    # a file a rule reads, through which the rule picks nothing, is not accounted for
    write(proj, "src/app/nourl/page.tsx", "export default 1;\n")
    sel = picked(proj)
    check("a changed route whose URL no test names picks every test (a rule that picks nothing accounts for "
          "nothing)", sel["all"] and sel["unmapped"] == ["src/app/nourl/page.tsx"], json.dumps(sel)[:500])
    (proj / "src/app/nourl/page.tsx").unlink()


def first_ci_run(ws: Path) -> None:
    """GymKhata 2026-12-06: the first CI run on a pushed feature branch, with no green run yet. The range used to
    be upstream..sha, which is empty right after a push, so every CI failure was recorded as a miss."""
    proj, _ = setup(ws)
    a = proj / ".aeom"
    git(proj, "checkout", "-q", "-b", "feature")
    write(proj, "src/app/billing/page.tsx", "export default 7;\n")
    commit(proj, "billing change")
    write(proj, "docs/readme.md", "more notes\n")
    sha = commit(proj, "docs")
    git(proj, "push", "-q", "-u", "origin", "feature")
    ci_result(proj, sha, "failure", ["tests/e2e/billing.spec.ts"])
    r = impact(proj, "ci-check", "--sha", sha, "--json")
    out = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
    check("the first CI run on a pushed branch compares from where it left main, not from itself: a failure "
          "the selection picks is caught, not a miss",
          r.returncode == 3 and out.get("caught") == ["tests/e2e/billing.spec.ts"] and not out.get("misses")
          and "left origin/main" in out.get("base", ""), r.stdout + r.stderr)

    # an unrelated failure is still a miss, and it records the base as a commit, not a ref that moves
    ci_result(proj, sha, "failure", ["tests/e2e/billing.spec.ts", "tests/e2e/help.spec.ts"])
    r = impact(proj, "ci-check", "--sha", sha, "--json")
    rec = next((e for e in t_jsonl(a / "impact" / "misses.jsonl") if e.get("event") == "open"), {})
    main_sha = git(proj, "rev-parse", "origin/main")
    check("a real miss is still recorded, with its base as a commit id", r.returncode == 1
          and rec.get("spec") == "tests/e2e/help.spec.ts" and rec.get("base") == main_sha, json.dumps(rec))
    impact(proj, "triage", "--id", rec.get("id", "M-001"), "--cause", "flaky", "--evidence", "x", "--actor", "agent")

    # a miss an older harness recorded over an empty range is re-checked and closed as not_a_miss
    sys.path.insert(0, str(S))
    import aeom_lib  # noqa: E402
    snap_cfg = json.loads((a / "impact.json").read_text())
    snap_name = aeom_lib.canonical_hash(snap_cfg)[:16] + ".json"
    (a / "impact" / "adapters").mkdir(parents=True, exist_ok=True)
    (a / "impact" / "adapters" / snap_name).write_text(json.dumps(snap_cfg))
    bad = dict(snap_cfg, widen=[{"paths": ["src/*"], "specs": ["tests/e2e/*.spec.ts"], "why": "x"}])
    (a / "impact" / "adapters" / "0000000000000000.json").write_text(json.dumps(bad))
    with (a / "impact" / "misses.jsonl").open("a") as f:
        f.write(json.dumps({"id": "M-009", "event": "open", "at": "2026-12-06T00:00:00+00:00", "sha": sha,
                            "base": "origin/feature", "spec": "tests/e2e/billing.spec.ts", "run": "ci://x",
                            "changed": [], "adapter": snap_name}) + "\n")
        f.write(json.dumps({"id": "M-010", "event": "open", "at": "2026-12-06T00:00:00+00:00", "sha": sha,
                            "base": "origin/feature", "spec": "tests/e2e/help.spec.ts", "run": "ci://x",
                            "changed": [], "adapter": snap_name}) + "\n")
        f.write(json.dumps({"id": "M-011", "event": "open", "at": "2026-12-06T00:00:00+00:00", "sha": sha,
                            "base": sha, "base_why": "re-run of the last green CI commit: nothing changed",
                            "spec": "tests/e2e/billing.spec.ts", "run": "ci://x", "changed": [],
                            "adapter": snap_name}) + "\n")
        f.write(json.dumps({"id": "M-012", "event": "open", "at": "2026-12-06T00:00:00+00:00", "sha": sha,
                            "base": "origin/feature", "spec": "tests/e2e/help.spec.ts", "run": "ci://x",
                            "changed": [], "adapter": "0000000000000000.json"}) + "\n")
    rep = gate(proj, "fast")
    check("before the re-check the empty-range misses turn the gate red", rep["result"] == "red", json.dumps(rep))
    r = impact(proj, "ci-check", "--sha", sha, "--json")
    out = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
    closed = {e["id"]: e for e in t_jsonl(a / "impact" / "misses.jsonl") if e.get("event") == "closed"}
    check("ci-check closes an empty-range miss whose test the range picks, as not_a_miss with evidence",
          [x["id"] for x in out.get("rechecked", [])] == ["M-009"] and closed.get("M-009", {}).get("cause")
          == "not_a_miss" and "billing" in closed.get("M-009", {}).get("evidence", ""), r.stdout + r.stderr)
    rep = gate(proj, "fast")
    check("a miss recorded by ci_base over an empty range (a re-run) is never auto-closed", "M-011" not in closed,
          json.dumps(sorted(closed)))
    check("a miss whose adapter snapshot was edited (here: widened) is never auto-closed", "M-012" not in closed,
          json.dumps(sorted(closed)))
    check("an empty-range miss the range does not pick stays open (a real miss)", "M-010" not in closed
          and rep["result"] == "red" and any("M-010" in p for p in rep["problems"])
          and not any("M-009" in p for p in rep["problems"]), json.dumps(rep["problems"]))

    # nothing earlier to compare with: CI failures count as caught, never as misses
    lone = ws / "lone"
    lone.mkdir()
    shutil.copytree(proj / ".aeom", lone / ".aeom")
    for x in (lone / ".aeom" / "impact").glob("*.json*"):
        x.unlink()
    for rel in ("graph.py", "ci_status.py", "record_args.py", ".gitignore"):
        shutil.copy(proj / rel, lone / rel)
    shutil.copytree(proj / "tests", lone / "tests")
    shutil.copytree(proj / "src", lone / "src")
    git(lone, "init", "-q", "-b", "main")
    lsha = commit(lone, "only commit")
    ci_result(lone, lsha, "failure", ["tests/e2e/help.spec.ts"])
    r = impact(lone, "ci-check", "--sha", lsha, "--json")
    out = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
    check("with no earlier commit to compare with, a CI failure is 'uncompared' (not caught, not a miss) and "
          "ci-check exits non-zero", r.returncode == 3 and out.get("uncompared") == ["tests/e2e/help.spec.ts"]
          and not out.get("caught") and not out.get("misses") and "no earlier commit" in out.get("base", ""),
          r.stdout + r.stderr)

    # a failing re-run of the last green commit compares nothing: a miss to triage (usually flaky), not caught
    ci_result(lone, lsha, "success", [])
    impact(lone, "ci-check", "--sha", lsha)
    ci_result(lone, lsha, "failure", ["tests/e2e/help.spec.ts"])
    r = impact(lone, "ci-check", "--sha", lsha, "--json")
    out = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
    check("a failing re-run of the last green commit is a miss to triage",
          r.returncode == 1 and [m["spec"] for m in out.get("misses", [])] == ["tests/e2e/help.spec.ts"],
          r.stdout + r.stderr)

    # --sha is resolved: a short sha and HEAD name the same commit (one miss, not two)
    write(lone, "src/app/help/page.tsx", "export default 5;\n")
    s2 = commit(lone, "second")
    ci_result(lone, s2, "failure", ["tests/e2e/notes.spec.ts"])
    impact(lone, "ci-check", "--sha", s2[:8])
    impact(lone, "ci-check", "--sha", "HEAD")
    opened = [e for e in t_jsonl(lone / ".aeom" / "impact" / "misses.jsonl") if e.get("event") == "open"
              and e.get("spec") == "tests/e2e/notes.spec.ts"]
    st = json.loads((lone / ".aeom" / "impact" / "ci_state.json").read_text())
    check("--sha is resolved to the full commit id: one miss for one commit, state holds ids",
          len(opened) == 1 and opened[0]["sha"] == s2 and st.get("last_checked") == s2, json.dumps(opened))


def suffix_names(ws: Path) -> None:
    """GymKhata 2026-12-12: CI's report names a test by its file name only ("settings.spec.ts"). That name also ended
    "hours-settings.spec.ts", so it never resolved to a test path, was never in the selection, and every failure of it
    was recorded as a miss although the selection had picked tests/e2e/settings.spec.ts."""
    proj, _ = setup(ws)
    a = proj / ".aeom"
    write(proj, "tests/e2e/hours-settings.spec.ts", "test('hours', async ({ page }) => { await page.goto('/hours'); });\n")
    commit(proj, "a second test whose name ends in settings.spec.ts")
    git(proj, "push", "-q", "origin", "main")
    main_sha = git(proj, "rev-parse", "HEAD")
    git(proj, "checkout", "-q", "-b", "feature")
    write(proj, "src/app/settings/page.tsx", "export default 9;\n")
    sha = commit(proj, "settings change")
    git(proj, "push", "-q", "-u", "origin", "feature")
    ci_result(proj, sha, "failure", ["tests/e2e/settings.spec.ts"])
    r = impact(proj, "ci-check", "--sha", sha, "--json")
    out = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
    check("a report name is matched at a folder boundary: settings.spec.ts is tests/e2e/settings.spec.ts, not also "
          "hours-settings.spec.ts, so the failure the selection picked is caught, not a miss",
          out.get("caught") == ["tests/e2e/settings.spec.ts"] and not out.get("misses"), r.stdout + r.stderr)

    # misses an older harness recorded under the bare name are re-checked and closed as not_a_miss
    sys.path.insert(0, str(S))
    import aeom_lib  # noqa: E402
    snap_cfg = json.loads((a / "impact.json").read_text())
    snap_name = aeom_lib.canonical_hash(snap_cfg)[:16] + ".json"
    (a / "impact" / "adapters").mkdir(parents=True, exist_ok=True)
    (a / "impact" / "adapters" / snap_name).write_text(json.dumps(snap_cfg))
    with (a / "impact" / "misses.jsonl").open("a") as f:
        for mid, spec in (("M-021", "settings.spec.ts"), ("M-022", "help.spec.ts")):
            f.write(json.dumps({"id": mid, "event": "open", "at": "2026-12-12T00:00:00+00:00", "sha": sha,
                                "base": main_sha, "base_why": "left origin/main", "spec": spec, "run": "ci://x",
                                "changed": ["src/app/settings/page.tsx"], "adapter": snap_name}) + "\n")
    rep = gate(proj, "fast")
    check("before the re-check the bare-name misses turn the gate red", rep["result"] == "red", json.dumps(rep))
    r = impact(proj, "ci-check", "--sha", sha, "--json")
    out = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
    closed = {e["id"]: e for e in t_jsonl(a / "impact" / "misses.jsonl") if e.get("event") == "closed"}
    check("ci-check closes a bare-name miss whose resolved test the selection picked, as not_a_miss with evidence",
          "M-021" in [x["id"] for x in out.get("rechecked", [])]
          and closed.get("M-021", {}).get("cause") == "not_a_miss"
          and "tests/e2e/settings.spec.ts" in closed.get("M-021", {}).get("evidence", ""), r.stdout + r.stderr)
    check("the re-check says why it closed: the unresolved name, not an empty range",
          any("unresolved name" in x.get("why", "") for x in out.get("rechecked", []) if x["id"] == "M-021"),
          json.dumps(out.get("rechecked")))
    rep = gate(proj, "fast")
    check("a bare-name miss the selection did not pick stays open (a real miss)", "M-022" not in closed
          and rep["result"] == "red" and any("M-022" in p for p in rep["problems"])
          and not any("M-021" in p for p in rep["problems"]), json.dumps(rep["problems"]))


def gh_download_failure(ws: Path) -> None:
    """gh_ci: a completed run whose artifact cannot be downloaded is 'missing' (try again), never 'broken' ("ran no tests");
    a downloaded artifact without the report is still 'broken'. GymKhata 2026-12-07: a 30 MB download failed and every
    gate went red as "CI ran no tests" on a run that had passed 249 tests."""
    import importlib
    sys.path.insert(0, str(S))
    impact = importlib.import_module("impact")
    real = impact.subprocess.run
    ci = {"artifact": "reports", "report": "playwright.json"}

    def fake(download_ok: bool):
        def run(args, *a, **k):
            if args[:3] == ["gh", "run", "list"]:
                return subprocess.CompletedProcess(args, 0, json.dumps(
                    [{"databaseId": 7, "status": "completed", "conclusion": "success", "url": "u", "event": "push"}]), "")
            if args[:3] == ["gh", "run", "download"]:
                return subprocess.CompletedProcess(args, 0 if download_ok else 1, "", "" if download_ok else "error connecting")
            return real(args, *a, **k)
        return run
    try:
        impact.subprocess.run = fake(False)
        r = impact.gh_ci(ws, ci, "abc")
        check("gh_ci: a failed artifact download is missing, not broken", r["state"] == "missing" and "download" in r["why"], str(r))
        impact.subprocess.run = fake(True)
        r = impact.gh_ci(ws, ci, "abc")
        check("gh_ci: a downloaded artifact with no report is still broken", r["state"] == "broken", str(r))
    finally:
        impact.subprocess.run = real


def readiness_binding(ws: Path) -> None:
    """2026-12-07: readiness warns about an e2e check that runs the whole suite locally although CI runs it."""
    proj, _ = setup(ws)

    def binding() -> list[dict]:
        r = run(str(S / "build_session.py"), "readiness", "--project", str(proj), "--json")
        res = json.loads(r.stdout).get("results", []) if r.stdout.strip().startswith("{") else []
        return [x for x in res if x["msg"].startswith("impact binding")]

    b = binding()
    check("readiness: a bound e2e check (select impact, ci, {specs}) is OK, no warning",
          [x["level"] for x in b] == ["OK"] and "full/e2e" in b[0]["msg"], json.dumps(b))
    unbound = {"name": "e2e", "cmd": f'"{PY}" record_args.py', "covers": ["tests/e2e/**"], "cache": False}
    set_cfg(proj, checks={"fast": [{"name": "typecheck", "cmd": f'"{PY}" -c "print(0)"'}], "full": [unbound]})
    b = binding()
    check("readiness: with impact.json#ci, an e2e check (covers the specs) lacking ci, select and {specs} is a WARN "
          "naming the fix", len(b) == 1 and b[0]["level"] == "WARN" and '"ci": true' in b[0]["msg"]
          and '"select": "impact"' in b[0]["msg"] and "{specs}" in b[0]["msg"], json.dumps(b))
    r = run(str(S / "build_session.py"), "readiness", "--project", str(proj), "--json")
    check("readiness: the binding warning never fails readiness by itself",
          not any(x["level"] == "FAIL" and x["msg"].startswith("impact binding")
                  for x in json.loads(r.stdout).get("results", [])), r.stdout[-400:])
    set_cfg(proj, checks={"fast": [{"name": "typecheck", "cmd": f'"{PY}" -c "print(0)"'}],
                          "full": [dict(unbound, cmd=f'"{PY}" record_args.py {{specs}}', select="impact")]})
    b = binding()
    check("readiness: only the missing part is named (ci)", len(b) == 1 and '"ci": true' in b[0]["msg"]
          and '"select"' not in b[0]["msg"], json.dumps(b))
    cfg = json.loads((proj / ".aeom" / "impact.json").read_text())
    cfg.pop("ci")
    (proj / ".aeom" / "impact.json").write_text(json.dumps(cfg))
    check("readiness: without impact.json#ci there is nothing to bind (no warning)", binding() == [])


def parallel_judging(ws: Path) -> None:
    """2026-12-07 (implement.md §2d): the evaluator judges commit A while review fixes land; its verdicts name A, and
    `acceptance.py recheck --since A` lists only the verdicts the fixes can reach."""
    proj, _ = setup(ws)
    P = ["--project", str(proj)]
    item = lambda i, cap, cat, vb, **kv: {"id": i, "capability": cap, "category": cat, "title": f"item {i} shows",
                                         "when": "WHEN it runs", "then": "THE SYSTEM SHALL show it",
                                         "steps": ["open it"], "verify_by": vb, "priority": "must", **kv}
    suite = {"suite_version": "1.0.0", "project": "demo", "acc_artifact": "ACC-demo-001", "status": {}, "items": [
        item("AC-001", "CAP-001", "functional", "evaluator_browser", requires_live=True),
        item("AC-002", "CAP-001", "error_state", "evaluator_browser"),
        item("AC-003", "CAP-002", "functional", "e2e_test", check="tests/e2e/settings.spec.ts"),
        item("AC-004", "CAP-001", "functional", "e2e_test", check="tests/e2e/members.spec.ts"),
        item("AC-005", "CAP-002", "empty_state", "evaluator_browser")]}
    frozen_acc(proj, suite)
    a = git(proj, "rev-parse", "HEAD")
    ev = proj / ".aeom" / "evidence" / "eval.md"
    ev.parent.mkdir(parents=True, exist_ok=True)
    ev.write_text(f"Evaluated commit {a[:7]}\n")
    mark = lambda i, *x: run(str(S / "acceptance.py"), "mark", *P, "--item", i, "--evidence", str(ev),
                             "--actor", "evaluator", *x)
    r = [mark(i, "--pass", "--commit", a) for i in ("AC-001", "AC-002", "AC-003", "AC-004")]
    r.append(mark("AC-005", "--fail", "--commit", a))
    check("mark --commit HEAD records verdicts as before", all(x.returncode == 0 for x in r),
          " | ".join(x.stdout + x.stderr for x in r)[-600:])

    write(proj, "src/shared/ui/Button.tsx", "export default 9;\n")     # a review fix: reaches members only
    b = commit(proj, "review fix")
    rc = run(str(S / "acceptance.py"), "recheck", *P, "--since", a, "--json")
    out = json.loads(rc.stdout) if rc.stdout.strip().startswith("{") else {}
    todo = sorted(x["id"] for x in out.get("items", []) if x["recheck"])
    check("recheck: a fix that reaches one test lists its item, its capability's evaluator items and the FAIL, "
          "and keeps the rest (AC-003, its CAP-002 sibling not reached)",
          rc.returncode == 1 and todo == ["AC-001", "AC-002", "AC-004", "AC-005"], json.dumps(out)[:900])
    why = {x["id"]: x["why"] for x in out.get("items", [])}
    check("recheck: each row says why (selection rule, FAIL at the judged commit)",
          "members.spec.ts" in why.get("AC-004", "") and "FAIL" in why.get("AC-005", ""), json.dumps(why))

    ev.write_text("Evaluated, commit not written\n")
    r = mark("AC-003", "--pass", "--commit", a)
    check("mark --commit: a PASS whose evidence report does not name the judged commit is refused",
          r.returncode != 0 and "does not name the commit" in (r.stdout + r.stderr), (r.stdout + r.stderr)[-300:])
    ev.write_text(f"Evaluated commit {a[:7]}\n")
    r = mark("AC-003", "--pass", "--commit", a)
    st = json.loads((proj / ".aeom" / "acceptance" / "acceptance.json").read_text())["status"]["AC-003"]
    check("mark --commit <older commit>: the verdict is recorded against the judged commit, not HEAD",
          r.returncode == 0 and st["commit"] == a and st["commit"] != b and "recheck" in r.stdout,
          r.stdout + r.stderr + json.dumps(st))
    stale = json.loads(run(str(S / "acceptance.py"), "stale", *P, "--json").stdout or "{}")
    check("the guarantee holds: a verdict on the judged commit is stale once its files changed (done gate)",
          "AC-003" in [x["id"] for x in stale.get("stale", [])], json.dumps(stale)[:500])
    git(proj, "checkout", "-q", "-b", "elsewhere", a)
    write(proj, "src/shared/ui/Text.tsx", "export default 8;\n")
    other = commit(proj, "a commit HEAD of main does not hold")
    git(proj, "checkout", "-q", "main")
    r = mark("AC-003", "--pass", "--commit", other)
    check("mark --commit refuses a commit outside HEAD's history", r.returncode != 0
          and "history" in (r.stdout + r.stderr), (r.stdout + r.stderr)[-300:])

    write(proj, "src/lib/new_thing.ts", "export const y = 1;\n")      # nothing accounts for it: everything
    rc = run(str(S / "acceptance.py"), "recheck", *P, "--since", a, "--json")
    out = json.loads(rc.stdout) if rc.stdout.strip().startswith("{") else {}
    check("recheck: a change selection cannot account for lists every verdict judged at that commit",
          sorted(x["id"] for x in out.get("items", []) if x["recheck"]) == ["AC-001", "AC-002", "AC-003", "AC-004",
                                                                           "AC-005"], json.dumps(out)[:900])


def t_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


def main() -> int:
    if not GIT:
        print("git is required")
        return 1
    for fn in (selection, ci_loop, commit_guard, first_ci_run, suffix_names, local_base, gh_download_failure,
               readiness_binding, parallel_judging):
        ws = Path(tempfile.mkdtemp(prefix="aeom-012-"))
        try:
            fn(ws)
        except Exception as e:  # noqa: BLE001
            import traceback
            check(f"{fn.__name__} ran to the end", False, f"{e}\n{traceback.format_exc()}")
        finally:
            shutil.rmtree(ws, ignore_errors=True)
    failed = [n for n, ok, _ in t.RESULTS if not ok]
    print(f"\n{len(t.RESULTS) - len(failed)}/{len(t.RESULTS)} checks behaved as specified")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
