#!/usr/bin/env python3
"""Self-test for the probation fixes of 2026-12-06 (GymKhata and PetCare builds on PRs #5-#7).

    python aeom/tests/test_probation.py

Covers: Git Bash on Windows (shell_cmd), read-only shell commands the hook took for writes, the owner name on an
escalation answer and its correction, defects.py help, timing-race fixes (sleep/retry/timeout refused), evidence
files a document names, build_session pause/resume and delegate/collect, and the Stop gate while a sprint is
delegated. Run it with the other three self-tests after any change to aeom/scripts/ or aeom/hooks/.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

if os.name == "nt" and not sys.flags.utf8_mode:
    sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.argv]))
os.environ["PYTHONUTF8"] = "1"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_build_loop as t  # noqa: E402

AEOM, S, PY = t.AEOM, t.S, t.PY
check, hook, denied = t.check, t.hook, t.denied


def run(script: str, *args: str) -> subprocess.CompletedProcess:
    return t.run(str(S / script), *args)
sys.path.insert(0, str(S))
sys.path.insert(0, str(AEOM / "hooks"))
import aeom_lib as lib  # noqa: E402
import aeom_hook  # noqa: E402


def git(cwd: Path, *args: str) -> str:
    p = subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@t.invalid",
                        "-c", "commit.gpgsign=false", *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.stdout.strip()


def shell_and_hook() -> None:
    cmd = "bash scripts/dev-up.sh && pnpm x | bash -c 'echo'"
    out = lib.shell_cmd(cmd)
    if os.name == "nt" and lib.windows_bash():
        check("shell_cmd: every leading bash points at Git Bash, never WSL",
              out.count('"') == 4 and "system32" not in out.lower() and "pnpm x" in out, out)
        r = subprocess.run(lib.shell_cmd('bash -c "uname -s"'), shell=True, capture_output=True, text=True)
        check("shell_cmd: cmd.exe runs Git Bash (MINGW/MSYS)", r.returncode == 0 and
              any(k in r.stdout for k in ("MINGW", "MSYS")), r.stdout + r.stderr)
    else:
        check("shell_cmd: unchanged off Windows", out == cmd, out)
    check("shell_cmd: a word that only contains bash is left alone", lib.shell_cmd("pnpm bashful") == "pnpm bashful")

    def writes(c: str) -> bool:
        return bool(aeom_hook.WRITE_OPS.search(aeom_hook.HARMLESS_REDIRECTS.sub(" ", c)))
    reads = ["python -c \"import json;d=json.load(open('.aeom/impact/ci_state.json',encoding='utf-8'));"
             "print(json.dumps(d,indent=1))\"",
             "python -c \"import json;L=json.load(open('.aeom/ledger.json'));print(len(L['entries'])>3)\"",
             "grep -l x *.md 2>/dev/null | xargs -r grep -H \"^state:\" .aeom/a.md",
             "node -e \"const f=(x)=>x\" .aeom/ledger.json",
             "Get-Content .aeom/ledger.json 2>$null | Select-Object -First 3"]
    wr = ["echo x > .aeom/ledger.json", "echo x >> .aeom/impact/ci_state.json",
          "python -c \"open('.aeom/ledger.json','w').write('x')\"",
          "python -c \"import json;json.dump({},open('.aeom/ledger.json','w'))\"",
          "sed -i 's/state: draft/state: frozen/' .aeom/X.md", "Set-Content .aeom/ledger.json x",
          "python -c \"open('ledger.json', mode='a')\"",
          "python -c \"from pathlib import Path;Path('.aeom/ledger.json').write_text('x')\""]
    check("hook: read-only one-liners are not taken for writes", not any(writes(c) for c in reads),
          str([c for c in reads if writes(c)]))
    check("hook: real writes are still caught", all(writes(c) for c in wr), str([c for c in wr if not writes(c)]))
    with tempfile.TemporaryDirectory() as td:
        proj = t.make_project(Path(td))
        (proj / ".aeom" / "build_session.json").write_text(json.dumps({"active": True, "session_count": 1}))
        r = hook("pre", {"tool_name": "Bash", "cwd": str(proj), "tool_input": {"command": reads[0]}})
        check("hook (live launcher): reading ci_state.json with json.dumps is allowed", not denied(r), str(r))
        r = hook("pre", {"tool_name": "Bash", "cwd": str(proj), "tool_input": {"command": reads[2]}})
        check("hook (live launcher): grep '^state:' with 2>/dev/null is allowed", not denied(r), str(r))
        r = hook("pre", {"tool_name": "Bash", "cwd": str(proj), "tool_input": {"command": wr[0]}})
        check("hook (live launcher): echo > ledger.json is still denied", denied(r), str(r))


def escalations_and_defects(ws: Path) -> None:
    proj = t.make_project(ws)
    f = ["findings.py"]
    run(*f, "escalate", "--project", str(proj), "--decision-type", "scope_change", "--question", "q?",
        "--why", "A self-test question; the plan says nothing either way here.", "--actor", "harness")
    rows = lib.read_jsonl(proj / ".aeom" / "escalations.jsonl")
    if not rows:     # the decision-type list may differ: take the first owner row
        dt = json.loads((AEOM / "harness" / "governance_rules.json").read_text(encoding="utf-8"))
        first = next(r["id"] for r in dt["decision_rights"]["rows"] if r["decides"] != "agents")
        run(*f, "escalate", "--project", str(proj), "--decision-type", first, "--question", "q?",
            "--why", "A self-test question; the plan says nothing either way here.", "--actor", "h")
    r = run(*f, "answer", "--project", str(proj), "--id", "ESC-001", "--outcome", "approved_unchanged",
            "--owner", "Pratik Prasai", "--said", "I accept")
    check("findings answer: a name other than project.json#owner is refused", r.returncode != 0 and
          "tester" in (r.stdout + r.stderr), r.stdout + r.stderr)
    r = run(*f, "answer", "--project", str(proj), "--id", "ESC-001", "--outcome", "approved_unchanged",
            "--said", "I accept")
    last = lib.read_jsonl(proj / ".aeom" / "escalations.jsonl")[-1]
    check("findings answer: --owner defaults to project.json#owner", r.returncode == 0 and last.get("owner") == "tester",
          r.stdout + r.stderr + str(last))
    # an old answer with a wrong name, as written before this fix
    lib.append_jsonl(proj / ".aeom" / "escalations.jsonl", {"event": "raise", "id": "ESC-002", "ts": "x",
                                                              "decision_type": "d", "question": "q", "actor": "h"})
    lib.append_jsonl(proj / ".aeom" / "escalations.jsonl", {"event": "answer", "id": "ESC-002", "ts": "x",
                                                              "outcome": "approved_unchanged", "owner": "Wrong",
                                                              "said": "ok"})
    r = run(*f, "correct", "--project", str(proj), "--id", "ESC-002", "--owner", "Other", "--reason", "r",
            "--actor", "h")
    check("findings correct: only to the owner of record", r.returncode != 0, r.stdout + r.stderr)
    r = run(*f, "correct", "--project", str(proj), "--id", "ESC-002", "--owner", "tester", "--reason",
            "the owner's name is tester", "--actor", "harness")
    sys.path.insert(0, str(S))
    import findings
    e = next(x for x in findings.escalations(proj) if x["id"] == "ESC-002")
    log = lib.read_jsonl(proj / ".aeom" / "escalations.jsonl")
    check("findings correct: appends a correction, keeps the answer, reports the corrected owner",
          r.returncode == 0 and e["by"] == "tester" and e["outcome"] == "approved_unchanged"
          and any(x.get("event") == "answer" and x.get("owner") == "Wrong" for x in log), r.stdout + str(e))

    h = run("defects.py", "add", "--help").stdout
    check("defects --help marks the required options", "add: REQUIRED" in h and "--actor" in h.split("required per")[-1], h[-400:])

    # timing races
    repo = ws / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / "a.spec.ts").write_text("test('x', async ({ page }) => {\n  await page.click('#go');\n});\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "base")
    (repo / "a.spec.ts").write_text("test('x', async ({ page }) => {\n  await page.click('#go');\n"
                                    "  await page.waitForTimeout(500);\n});\n")
    git(repo, "commit", "-qam", "sleep")
    sleep_sha = git(repo, "rev-parse", "HEAD")
    p, _ = lib.timing_fix_problems(repo, sleep_sha)
    check("timing fix: waitForTimeout is refused", any("waitForTimeout" in x for x in p), str(p))
    (repo / "playwright.config.ts").write_text("export default { retries: 2, timeout: 60000 };\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "retries")
    p, _ = lib.timing_fix_problems(repo, git(repo, "rev-parse", "HEAD"))
    check("timing fix: retries are refused", any("retries" in x for x in p), str(p))
    (repo / "playwright.config.ts").write_text("export default { retries: 0, timeout: 90000 };\n")
    git(repo, "commit", "-qam", "longer")
    p, _ = lib.timing_fix_problems(repo, git(repo, "rev-parse", "HEAD"))
    check("timing fix: a raised timeout is refused", any("raised" in x for x in p), str(p))
    (repo / "a.spec.ts").write_text("test('x', async ({ page }) => {\n  await page.click('#go');\n"
                                    "  await page.evaluate(() => Promise.all(document.getAnimations()"
                                    ".map((a) => a.finished)));\n});\n")
    git(repo, "commit", "-qam", "settled")
    good = git(repo, "rev-parse", "HEAD")
    p, n = lib.timing_fix_problems(repo, good)
    check("timing fix: waiting on the animations is accepted, with no note", not p and not n, str(p) + str(n))

    ev = proj / ".aeom" / "evidence"
    ev.mkdir(parents=True, exist_ok=True)
    (ev / "race.md").write_text("CI run failed: a.spec.ts")
    run("defects.py", "add", "--project", str(proj), "--severity", "minor", "--title", "race", "--clause", "QA-1",
        "--repro", "CI", "--evidence", ".aeom/evidence/race.md", "--actor", "h", "--kind", "test_race")
    did = lib.read_jsonl(proj / ".aeom" / "defects.jsonl")[-1]["id"]
    r = run("defects.py", "resolve", "--project", str(proj), "--id", did, "--evidence", ".aeom/evidence/race.md",
            "--actor", "h")
    check("defects resolve: a test_race needs --fix-commit", r.returncode != 0 and "fix-commit" in r.stdout + r.stderr,
          r.stdout + r.stderr)
    # the project is not a git repository: the lint runs in the repo the commit lives in (cwd = repo)
    git(proj, "init", "-q")
    (proj / "t.spec.ts").write_text("await page.waitForTimeout(200);\n")
    git(proj, "add", "t.spec.ts")
    git(proj, "commit", "-qm", "sleep")
    r = run("defects.py", "resolve", "--project", str(proj), "--id", did, "--evidence", ".aeom/evidence/race.md",
            "--actor", "h", "--fix-commit", git(proj, "rev-parse", "HEAD"))
    check("defects resolve: a sleep is not a fix for a test_race", r.returncode != 0 and
          "waitForTimeout" in r.stdout + r.stderr, r.stdout + r.stderr)

    # evidence a document names
    doc = proj / ".aeom" / "SPEC-x.md"
    (ev / "shot-390.png").write_bytes(b"png")
    doc.write_text("Evidence: `shot-390.png`, `shot-1280.png`, the pattern `shot-*.png`, "
                   "https://example.invalid/pic.png and .aeom/evidence/run.json\n")
    refs = lib.evidence_refs(doc.read_text())
    check("evidence refs: files only (no URL, no wildcard)", refs == ["shot-390.png", "shot-1280.png",
                                                                       ".aeom/evidence/run.json"], str(refs))
    r = run("acceptance.py", "evidence-check", "--project", str(proj), "--file", str(doc))
    check("acceptance evidence-check lists what nobody captured", r.returncode == 1 and "shot-1280.png" in r.stdout
          and "shot-390.png" not in r.stdout.split("missing")[-1], r.stdout + r.stderr)

    # PR #8 review (PetCare): brace lists name files; a section checks one PR of a spec
    refs = lib.evidence_refs("`.aeom/evidence/pr1-{news,strip}-{390,1280}.png`, `x-{a,*}.png`")
    check("evidence refs: a brace list names every combination, a wildcard alternative is skipped",
          refs == [".aeom/evidence/pr1-news-390.png", ".aeom/evidence/pr1-news-1280.png",
                   ".aeom/evidence/pr1-strip-390.png", ".aeom/evidence/pr1-strip-1280.png", "x-a.png"], str(refs))
    for n in ("pr1-news-390.png", "pr1-news-1280.png", "pr1-strip-390.png"):
        (ev / n).write_bytes(b"png")
    spec = proj / ".aeom" / "SPEC-y.md"
    spec.write_text("# Spec\n## 5.9.9 PR 1\nShots: `.aeom/evidence/pr1-{news,strip}-{390,1280}.png`\n"
                    "## 5.9.10 PR 3\nLater: `.aeom/evidence/pr3-theme-move.txt`\n")
    r = run("acceptance.py", "evidence-check", "--project", str(proj), "--file", str(spec), "--section", "5.9.9")
    check("evidence-check --section: only that PR's evidence, and the one brace-named file missing",
          r.returncode == 1 and "pr1-strip-1280.png" in r.stdout and "pr3-theme-move" not in r.stdout
          and "4 evidence file(s) named, 1 missing" in r.stdout, r.stdout + r.stderr)


def stability_picks(ws: Path) -> None:
    proj = t.make_project(ws)
    git(proj, "init", "-q")
    e2e = proj / "e2e"
    (e2e / "support").mkdir(parents=True)
    (e2e / "support" / "app.ts").write_text("export const waitSynced = async () => {};\n")
    (e2e / "support" / "test.ts").write_text("import { waitSynced } from './app';\nexport { waitSynced };\n")
    (e2e / "a.spec.ts").write_text("import { waitSynced } from './support/test';\n")
    (e2e / "b.spec.ts").write_text("import { waitSynced } from './support/app.js';\n")
    (e2e / "c.spec.ts").write_text("import { x } from './other';\n")
    (e2e / "other.ts").write_text("export const x = 1;\n")
    git(proj, "add", "-A")
    git(proj, "commit", "-qm", "base")
    base = git(proj, "rev-parse", "HEAD")
    (e2e / "support" / "app.ts").write_text("export const waitSynced = async () => { /* read the outbox */ };\n")
    git(proj, "commit", "-qam", "helper only (PetCare 57d0300)")
    r = run("stability.py", "--project", str(proj), "--base", base, "--repeat", "2", "--", "echo")
    check("stability: a helper-only change repeats the specs that import it, directly or through another file",
          r.returncode == 0 and "e2e/a.spec.ts" in r.stdout and "e2e/b.spec.ts" in r.stdout
          and "c.spec.ts" not in r.stdout and "Chromium only" in r.stdout, r.stdout + r.stderr)
    for i in range(16):
        (e2e / f"m{i}.spec.ts").write_text("import { waitSynced } from './support/app';\n")
    git(proj, "add", "-A")
    git(proj, "commit", "-qm", "more")
    (e2e / "support" / "app.ts").write_text("export const waitSynced = async () => { /* v3 */ };\n")
    git(proj, "commit", "-qam", "helper again")
    r = run("stability.py", "--project", str(proj), "--base", base, "--", "echo")
    check("stability: above --max-specs it asks for --specs or --all", r.returncode == 2 and "--all" in r.stdout,
          r.stdout + r.stderr)


def sessions(ws: Path) -> None:
    proj = t.make_project(ws)
    sp = proj / ".aeom" / "build_session.json"
    sp.write_text(json.dumps({"active": True, "started": lib.utc_now(), "actor": "h", "stop_blocks": 0,
                              "session_count": 3}))
    locked = {"tool_name": "Write", "cwd": str(proj),
              "tool_input": {"file_path": str(proj / "e2e" / "acceptance" / "x.spec.ts"), "content": "x"}}
    check("baseline: a locked path is denied while the session is active", denied(hook("pre", locked)))
    r = run("build_session.py", "pause", "--project", str(proj), "--for", "ESC-999", "--actor", "h")
    check("pause: needs an id the step answers", r.returncode != 0, r.stdout + r.stderr)
    r = run("build_session.py", "pause", "--project", str(proj), "--for", "CON-demo-001", "--actor", "h")
    s = json.loads(sp.read_text())
    check("pause: the session is inactive (no locks, no Stop gate) but not ended", r.returncode == 0 and
          not s["active"] and s["paused"]["for"] == "CON-demo-001" and "ended" not in s, r.stdout + r.stderr)
    r = hook("pre", {"tool_name": "Write", "cwd": str(proj),
                     "tool_input": {"file_path": str(proj / "e2e" / "acceptance" / "x.spec.ts"), "content": "x"}})
    check("pause: a locked path can be edited for the planning step", not denied(r), str(r))
    led = json.loads((proj / ".aeom" / "ledger.json").read_text())
    led["entries"].append({"seq": 99, "timestamp": "2026-12-06T00:00:00+00:00", "artifact_id": "CON-demo-001",
                           "artifact_version": "0.2.0", "from_state": "frozen", "to_state": "revise",
                           "trigger": "fixture", "authority": "t", "actor": "t", "evidence_links": []})
    (proj / ".aeom" / "ledger.json").write_text(json.dumps(led))
    r = run("build_session.py", "resume", "--project", str(proj), "--actor", "h", "--skip-init")
    check("resume: refused while an artifact is mid-change", r.returncode != 0 and "CON-demo-001" in r.stdout + r.stderr,
          r.stdout + r.stderr)
    led["entries"].append({**led["entries"][-1], "seq": 100, "from_state": "approved", "to_state": "frozen"})
    (proj / ".aeom" / "ledger.json").write_text(json.dumps(led))
    r = run("build_session.py", "resume", "--project", str(proj), "--actor", "h", "--skip-init")
    s = json.loads(sp.read_text())
    check("resume: active again, same session number, pause recorded", r.returncode == 0 and s["active"]
          and s["session_count"] == 3 and s["pauses"] and "paused_s" in s, r.stdout + r.stderr)

    (proj / "BROKEN").write_text("x")                       # the full gate (stop_stage) is red
    r = run("build_session.py", "delegate", "--project", str(proj), "--sprint", "3.4", "--actor", "h")
    check("delegate: recorded", r.returncode == 0, r.stdout + r.stderr)
    r = hook("stop", {"cwd": str(proj)})
    check("Stop: deferred while the sprint is delegated", r.get("decision") != "block" and
          "deferred" in str(r.get("systemMessage", "")), str(r))
    r = run("build_session.py", "end", "--project", str(proj), "--note", "n")
    check("end: refused while a sprint is delegated", r.returncode != 0 and "collect" in r.stdout + r.stderr,
          r.stdout + r.stderr)
    r = run("build_session.py", "collect", "--project", str(proj), "--sprint", "3.4", "--actor", "h")
    r2 = hook("stop", {"cwd": str(proj)})
    check("Stop: blocks again once collected", r.returncode == 0 and r2.get("decision") == "block", str(r2))
    s = json.loads(sp.read_text())
    s["delegated"] = {"sprint": "3.5", "at": "2026-01-01T00:00:00+00:00", "actor": "h", "hours": 6}
    sp.write_text(json.dumps(s))
    r = hook("stop", {"cwd": str(proj)})
    check("Stop: an expired delegation blocks", r.get("decision") == "block", str(r))


def main() -> int:
    shell_and_hook()
    with tempfile.TemporaryDirectory() as td:
        escalations_and_defects(Path(td))
    with tempfile.TemporaryDirectory() as td:
        sessions(Path(td))
    with tempfile.TemporaryDirectory() as td:
        stability_picks(Path(td))
    failed = [n for n, ok, _ in t.RESULTS if not ok]
    print(f"\n{len(t.RESULTS) - len(failed)}/{len(t.RESULTS)} checks behaved as specified")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
