#!/usr/bin/env python3
"""Self-test for the AIP-aeom-core-006/007/008 build loop.

Builds a throwaway workspace with a synthetic project, then exercises every new
rule end to end through the real scripts and the real hook launcher:

    python aeom/tests/test_build_loop.py            # offline checks
    AEOM_TEST_NETWORK=1 python aeom/tests/test_build_loop.py   # + one real capture

Exit 0 iff every check behaves as specified. Prints one line per check; the
output is the [E1] evidence recorded in the AIPs' validation sections.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Windows: run this test and every child script in UTF-8 mode (the default cp1252 cannot
# round-trip the artifacts' §/—/✓ characters).
if os.name == "nt" and not sys.flags.utf8_mode:
    sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.argv]))
os.environ["PYTHONUTF8"] = "1"

AEOM = Path(__file__).resolve().parent.parent
S = AEOM / "scripts"
PY = sys.executable
RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}{'  — ' + detail if detail and not ok else ''}")


def run(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([PY, *args], cwd=str(cwd) if cwd else None, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


SH = shutil.which("sh")  # Git Bash's sh on Windows; None if Git for Windows isn't installed


def hook(mode: str, event: dict) -> dict:
    # Through the real launcher when sh exists (as Claude Code runs it); otherwise call the
    # hook script directly so the rule checks still run.
    argv = [SH, str(AEOM / "hooks" / "run.sh"), mode] if SH else [PY, str(AEOM / "hooks" / "aeom_hook.py"), mode]
    p = subprocess.run(argv, input=json.dumps(event),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return json.loads(p.stdout) if p.stdout.strip() else {}


def gate_path(stdout: str) -> Path | None:
    for line in stdout.splitlines():
        if line.startswith("evidence: "):
            return Path(line[len("evidence: "):].strip())
    return None


def denied(r: dict) -> bool:
    return r.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"


def art(aid: str, atype: str, state: str, deps=(), body: str = "", extra: str = "") -> str:
    return (f'---\nartifact_id: "{aid}"\nartifact_type: {atype}\nproject: "demo"\nversion: 0.1.0\n'
            f'state: {state}\nrisk_tier: medium\ndepends_on: {json.dumps(list(deps))}\nsupersedes: null\n'
            f'owners: ["tester"]\n{extra}---\n\n# {aid}\n\n{body}\n')


PO_BODY = """## 4. Core Capabilities
| ID | Capability |
|---|---|
| CAP-001 | Browse records |
| CAP-002 | Export records |

## 5. Explicit Non-Goals
None. CAP-099 is mentioned here only as a non-goal and must not count.
"""


def make_project(ws: Path) -> Path:
    proj = ws / "demo"
    a = proj / ".aeom"
    for d in ["architecture", "contracts", "discoveries", "spikes"]:
        (a / d).mkdir(parents=True)
    (proj / "src").mkdir()
    (a / "project.json").write_text(json.dumps({"project": "demo", "route": "vision",
                                                "profile": "standard", "owner": "tester"}))
    arts = [("PO-demo-001", "product_overview", "frozen", [], PO_BODY, "PO-demo-001.md"),
            ("AS-demo-001", "architecture_spec", "frozen", ["PO-demo-001"], "", "architecture/AS-demo-001.md"),
            ("CON-demo-001", "contract", "frozen", ["AS-demo-001"], "", "contracts/CON-demo-001.md"),
            ("SPEC-demo-001", "specification", "frozen", ["AS-demo-001"], "", "SPEC-demo-001.md")]
    entries = []
    for n, (aid, t, st, deps, body, rel) in enumerate(arts, 1):
        (a / rel).write_text(art(aid, t, st, deps, body), encoding="utf-8")
        entries.append({"seq": n, "timestamp": "2026-11-24T00:00:00+00:00", "artifact_id": aid,
                        "artifact_version": "0.1.0", "from_state": None, "to_state": st,
                        "trigger": "fixture", "authority": "test", "actor": "tester", "evidence_links": []})
    (a / "ledger.json").write_text(json.dumps({"project": "demo", "ledger_version": "1.0.0",
                                               "entries": entries}, indent=2))
    # toolchain: fast always green; full red iff BROKEN exists; live green
    (proj / "full_check.py").write_text("import os,sys\nsys.exit(1 if os.path.exists('BROKEN') else 0)\n")
    (proj / "src" / "schemas.ts").write_text("export const RecordsList = z.object({});\n")
    cfg = {"project_root": ".", "init": f'"{PY}" -c "print(1)"', "smoke": f'"{PY}" -c "print(1)"',
           "checks": {"fast": [{"name": "typecheck", "cmd": f'"{PY}" -c "print(0)"'}],
                      "full": [{"name": "unit", "cmd": f'"{PY}" full_check.py'}],
                      "live": [{"name": "live", "cmd": f'"{PY}" -c "print(\'live ok\')"'}]},
           "locked_paths": ["e2e/acceptance/**", "fixtures/external/**"], "stop_stage": "full",
           "fast_check_globs": ["src/**"]}
    (a / "build.json").write_text(json.dumps(cfg, indent=2))
    return proj


def good_suite() -> dict:
    return {"suite_version": "1.0.0", "project": "demo", "acc_artifact": "ACC-demo-001",
            "items": [
                {"id": "AC-001", "capability": "CAP-001", "category": "functional", "title": "Records list shows",
                 "when": "WHEN user opens records", "then": "THE SYSTEM SHALL list them", "steps": ["open /records"],
                 "verify_by": "evaluator_browser", "priority": "must", "requires_live": True},
                {"id": "AC-002", "capability": "CAP-001", "category": "error_state",
                 "title": "records-api 429 is visible", "when": "WHEN records-api returns 429",
                 "then": "THE SYSTEM SHALL show a retryable error", "steps": ["force 429"],
                 "verify_by": "evaluator_browser", "priority": "must"},
                {"id": "AC-003", "capability": "CAP-002", "category": "functional", "title": "Export downloads CSV",
                 "when": "WHEN user clicks export", "then": "THE SYSTEM SHALL download a CSV",
                 "steps": ["click export"], "verify_by": "e2e_test", "check": "e2e/export.spec.ts",
                 "priority": "must"}],
            "status": {}}


def main() -> int:
    ws = Path(tempfile.mkdtemp(prefix="aeom-bl-"))
    try:
        proj = make_project(ws)
        a = proj / ".aeom"
        P = ["--project", str(proj)]

        # ---------------- acceptance suite (AIP-007)
        r = run(str(S / "acceptance.py"), "init", *P)
        acc_md = a / "acceptance" / "ACC-demo-001.md"
        suite_f = a / "acceptance" / "acceptance.json"
        seeded = json.loads(suite_f.read_text()) if suite_f.exists() else {}
        check("acc.init seeds one item per PO §4 capability (ignores CAP in other sections)",
              r.returncode == 0 and [i["capability"] for i in seeded.get("items", [])] == ["CAP-001", "CAP-002"],
              r.stdout + r.stderr)
        r = run(str(S / "acceptance.py"), "validate", *P)
        check("acc.validate refuses TODO placeholders", r.returncode == 1 and "placeholder" in r.stdout)

        s = good_suite()
        s["items"] = s["items"][:2]
        suite_f.write_text(json.dumps(s))
        r = run(str(S / "acceptance.py"), "validate", *P)
        check("acc.validate refuses an uncovered capability", r.returncode == 1 and "CAP-002" in r.stdout)

        s = good_suite()
        s["items"].append(dict(s["items"][0], id="AC-004", capability="CAP-009"))
        suite_f.write_text(json.dumps(s))
        r = run(str(S / "acceptance.py"), "validate", *P)
        check("acc.validate refuses invented scope (capability not in PO)", r.returncode == 1 and "invented" in r.stdout)

        (a / "external_deps.json").write_text(json.dumps({"services": [{
            "service": "records-api", "base_url": "https://api.example.test", "auth": "none",
            "docs": "https://docs.example.test", "limits": "100/min [E2]",
            "endpoints": [{"id": "records.list", "method": "GET", "path": "/records",
                           "fixture": "fixtures/external/records-api/list.json",
                           "schema": "src/schemas.ts#RecordsList"}]}]}))
        s = good_suite()
        s["items"] = [i for i in s["items"] if i["category"] != "error_state"]
        suite_f.write_text(json.dumps(s))
        r = run(str(S / "acceptance.py"), "validate", *P)
        check("acc.validate refuses external services without error/empty-state items",
              r.returncode == 1 and "silent failure" in r.stdout)
        s = good_suite()
        for i in s["items"]:
            i.pop("requires_live", None)
        suite_f.write_text(json.dumps(s))
        r = run(str(S / "acceptance.py"), "validate", *P)
        check("acc.validate refuses external services without a requires_live item",
              r.returncode == 1 and "requires_live" in r.stdout)

        suite_f.write_text(json.dumps(good_suite(), indent=2))
        r = run(str(S / "acceptance.py"), "validate", *P)
        check("acc.validate passes a complete suite (warns: not sealed)", r.returncode == 0 and "not sealed" in r.stdout,
              r.stdout)
        snaps = [a / "PO-demo-001.v0.0.1.md", a / "zz" / "PO-demo-001.md.bak.md"]
        snaps[1].parent.mkdir()
        for f in snaps:   # old snapshots that share the id and lack CAP-002 (DIS-gymkhata-009 fact 18)
            f.write_text(art("PO-demo-001", "product_overview", "frozen", [], PO_BODY.replace("| CAP-002 | Export records |\n", "")),
                         encoding="utf-8")
        r = run(str(S / "acceptance.py"), "validate", *P)
        check("acc.validate reads the live PO file <id>.md, not a snapshot sharing its id",
              r.returncode == 0 and "CAP-002" not in r.stdout, r.stdout[-400:])
        for f in snaps:
            f.unlink()
        snaps[1].parent.rmdir()
        (proj / "ev.txt").write_text("evidence")
        r = run(str(S / "acceptance.py"), "mark", *P, "--item", "AC-001", "--pass", "--evidence", "ev.txt",
                "--actor", "evaluator")
        check("acc.mark refuses verdicts against an unfrozen suite", r.returncode == 1 and "frozen suite" in r.stderr)

        ct = lambda trig, *extra: run(str(S / "check_transition.py"), "--artifact", str(acc_md), "--trigger", trig,
                                      "--actor", "tester", "--attest", *extra)
        r = ct("submit_for_review")
        check("check_transition refuses review of an unsealed suite", r.returncode == 1 and "not sealed" in r.stderr,
              r.stdout + r.stderr)
        r = run(str(S / "acceptance.py"), "seal", *P)
        check("acc.seal writes suite_hash in draft", r.returncode == 0 and "suite_hash" in acc_md.read_text())
        r1, r2 = ct("submit_for_review"), ct("all_reviews_approve")
        check("ACC draft -> review -> approved", r1.returncode == 0 and r2.returncode == 0, r1.stderr + r2.stderr)
        tampered = good_suite()
        tampered["items"][0]["then"] = "THE SYSTEM SHALL show something"
        suite_f.write_text(json.dumps(tampered, indent=2))
        r = ct("freeze")
        check("check_transition refuses freeze when items changed after seal", r.returncode == 1 and "hash" in r.stderr,
              r.stderr)
        suite_f.write_text(json.dumps(good_suite(), indent=2))
        r = ct("freeze")
        check("ACC freezes once items match the seal", r.returncode == 0, r.stdout + r.stderr)

        r = run(str(S / "acceptance.py"), "mark", *P, "--item", "AC-001", "--pass", "--evidence", "nope.png",
                "--actor", "evaluator")
        check("acc.mark refuses a verdict without an evidence file", r.returncode == 1 and "evidence" in r.stderr)
        for _ in range(3):
            r = run(str(S / "acceptance.py"), "mark", *P, "--item", "AC-002", "--fail", "--evidence", "ev.txt",
                    "--actor", "evaluator")
        check("acc.mark prints ESCALATE on the 3rd failure of one item", "ESCALATE" in r.stdout)

        # ---------------- hooks: PreToolUse (AIP-006)
        ev = lambda tool, path, **ti: {"hook_event_name": "PreToolUse", "tool_name": tool, "cwd": str(proj),
                                       "tool_input": {"file_path": str(path), **ti}}
        check("hook.pre denies editing a ledger", denied(hook("pre", ev("Edit", a / "ledger.json",
                                                                         old_string="x", new_string="y"))))
        check("hook.pre denies editing a frozen artifact", denied(hook("pre", ev(
            "Edit", a / "PO-demo-001.md", old_string="Browse", new_string="Browse all"))))
        (a / "DIS-demo-001.md").write_text(art("DIS-demo-001", "discovery", "draft", ["SPEC-demo-001"]))
        check("hook.pre allows editing a draft artifact's body", not denied(hook("pre", ev(
            "Edit", a / "DIS-demo-001.md", old_string="# DIS-demo-001", new_string="# DIS-demo-001 found"))))
        check("hook.pre denies hand-editing a draft artifact's state line", denied(hook("pre", ev(
            "Edit", a / "DIS-demo-001.md", old_string="state: draft", new_string="state: frozen"))))
        check("hook.pre denies creating an artifact directly in 'frozen'", denied(hook("pre", ev(
            "Write", a / "DIS-demo-002.md", content=art("DIS-demo-002", "discovery", "frozen")))))
        check("hook.pre denies editing acceptance.json of a frozen suite", denied(hook("pre", ev(
            "Edit", suite_f, old_string="must", new_string="should"))))
        check("hook.pre denies hand-writing gate evidence", denied(hook("pre", ev(
            "Write", a / "evidence" / "gate-done-x.json", content="{}"))))
        bash = lambda c: {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": str(proj),
                          "tool_input": {"command": c}}
        check("hook.pre denies `sed -i` on a ledger", denied(hook("pre", bash("sed -i 's/a/b/' .aeom/ledger.json"))))
        check("hook.pre denies a shell redirect rewriting an artifact state",
              denied(hook("pre", bash("echo 'state: frozen' > .aeom/DIS-demo-001.md"))))
        check("hook.pre allows check_transition.py touching the ledger", not denied(hook("pre", bash(
            "python aeom/scripts/check_transition.py --artifact x --trigger y > .aeom/ledger.json.log"))))
        check("hook.pre allows reading a ledger", not denied(hook("pre", bash("cat .aeom/ledger.json"))))
        locked = proj / "e2e" / "acceptance" / "records.spec.ts"
        check("hook.pre allows editing locked paths when no build session is active",
              not denied(hook("pre", ev("Write", locked, content="x"))))

        # ---------------- fixtures (AIP-008)
        fx = proj / "fixtures" / "external" / "records-api" / "list.json"
        fx.parent.mkdir(parents=True)
        fx.write_text(json.dumps({"_capture": {"url": "https://api.example.test/records", "method": "GET",
                                               "captured_at": "2026-11-20T00:00:00+00:00", "http_status": 200,
                                               "source": "reconstructed from DIS notes"}, "body": []}))
        r = run(str(S / "check_fixtures.py"), "validate", *P)
        check("fixtures refuse a reconstructed fixture (DIS-gov-graph-002 replay)",
              r.returncode == 1 and "synthetic/reconstructed" in r.stdout, r.stdout)
        fx.write_text(json.dumps({"_capture": {"url": "https://api.example.test/records", "method": "GET",
                                               "captured_at": "2026-11-20T00:00:00+00:00", "http_status": 200,
                                               "source": "check_fixtures capture"}, "body": [{"id": 1}]}))
        r = run(str(S / "check_fixtures.py"), "validate", *P, "--require-schemas")
        check("fixtures accept a real capture with its runtime schema present", r.returncode == 0, r.stdout)
        (proj / "src" / "schemas.ts").write_text("// moved\n")
        r = run(str(S / "check_fixtures.py"), "validate", *P, "--require-schemas")
        check("fixtures refuse when the runtime schema symbol is missing", r.returncode == 1 and "RecordsList" in r.stdout)
        (proj / "src" / "schemas.ts").write_text("export const RecordsList = z.object({});\n")

        # ---------------- readiness + session
        r = run(str(S / "build_session.py"), "readiness", *P)
        check("readiness is green for a fully bound project", r.returncode == 0 and "implementation-ready" in r.stdout,
              r.stdout + r.stderr)
        r = run(str(S / "build_session.py"), "start", *P, "--actor", "tester")
        check("session start runs init/smoke and names the next capability",
              r.returncode == 0 and "next capability" in r.stdout, r.stdout + r.stderr)
        check("hook.pre denies locked paths during a build session",
              denied(hook("pre", ev("Write", locked, content="x"))))
        check("hook.pre denies editing build.json during a build session", denied(hook("pre", ev(
            "Edit", a / "build.json", old_string="full", new_string="fast"))))
        check("hook.pre denies editing aeom/ during a build session", denied(hook("pre", ev(
            "Edit", AEOM / "AEOM.md", old_string="a", new_string="b"))))
        check("hook.pre allows product code during a build session",
              not denied(hook("pre", ev("Write", proj / "src" / "app.ts", content="export {}"))))
        # review 2026-12-06: the CI loop's state, PowerShell, shell writes to protected files
        psh = lambda c: {"hook_event_name": "PreToolUse", "tool_name": "PowerShell", "cwd": str(proj),
                         "tool_input": {"command": c}}
        check("hook.pre denies editing impact.json during a build session",
              denied(hook("pre", ev("Write", a / "impact.json", content="{}"))))
        check("hook.pre denies hand-writing the CI loop's state (misses, ci_state, replays, adapter snapshots)",
              all(denied(hook("pre", ev("Write", x, content="{}"))) for x in
                  [a / "impact" / "misses.jsonl", a / "impact" / "ci_state.json", a / "impact" / "replays.json",
                   a / "impact" / "adapters" / "0123456789abcdef.json"]))
        check("hook.pre gives PowerShell commands the shell checks: --no-verify and a ledger write are denied",
              denied(hook("pre", psh('git commit --no-verify -m "x"')))
              and denied(hook("pre", psh("Set-Content .aeom/ledger.json '{}'"))))
        check("hook.pre denies shell writes to the CI loop's state, a build binding and a locked path",
              denied(hook("pre", bash("echo '{}' > .aeom/impact/ci_state.json")))
              and denied(hook("pre", bash("sed -i 's/a/b/' .aeom/impact.json")))
              and denied(hook("pre", psh("Set-Content e2e/acceptance/records.spec.ts 'x'"))))
        check("hook.pre still allows reading them, with harmless redirects",
              not denied(hook("pre", bash("cat .aeom/impact/ci_state.json 2>&1")))
              and not denied(hook("pre", bash("cat e2e/acceptance/records.spec.ts > /dev/null"))))

        # ---------------- PostToolUse
        (proj / "src" / "app.ts").write_text("export {}\n")
        r = hook("post", {"hook_event_name": "PostToolUse", "tool_name": "Write", "cwd": str(proj),
                          "tool_input": {"file_path": str(proj / "src" / "app.ts")}})
        check("hook.post is silent when fast checks are green", r == {}, json.dumps(r))
        cfg = json.loads((a / "build.json").read_text())
        cfg["checks"]["fast"] = [{"name": "typecheck", "cmd": f'"{PY}" -c "import sys; print(\'TS2322 bad\'); sys.exit(2)"'}]
        (a / "build.json").write_text(json.dumps(cfg))
        r = hook("post", {"hook_event_name": "PostToolUse", "tool_name": "Write", "cwd": str(proj),
                          "tool_input": {"file_path": str(proj / "src" / "app.ts")}})
        check("hook.post blocks with the failing output after a code edit", r.get("decision") == "block"
              and "TS2322" in r.get("reason", ""), json.dumps(r)[:300])
        cfg["checks"]["fast"] = [{"name": "typecheck", "cmd": f'"{PY}" -c "print(0)"'}]
        (a / "build.json").write_text(json.dumps(cfg))
        (a / "DIS-demo-003.md").write_text(art("DIS-demo-003", "discovery", "draft").replace("risk_tier: medium",
                                                                                             "risk_tier: huge"))
        r = hook("post", {"hook_event_name": "PostToolUse", "tool_name": "Write", "cwd": str(proj),
                          "tool_input": {"file_path": str(a / "DIS-demo-003.md")}})
        check("hook.post blocks on an artifact front-matter lint failure", r.get("decision") == "block")
        (a / "DIS-demo-003.md").unlink()

        # ---------------- Stop
        (proj / "BROKEN").write_text("x")
        stop_ev = {"hook_event_name": "Stop", "cwd": str(proj), "stop_hook_active": False}
        blocks = [hook("stop", stop_ev) for _ in range(4)]
        check("hook.stop blocks a red build 3 times", all(b.get("decision") == "block" for b in blocks[:3]),
              json.dumps(blocks[0])[:200])
        check("hook.stop then allows the stop, writes evidence and announces escalation",
              "decision" not in blocks[3] and "ESCALATED" in blocks[3].get("systemMessage", "")
              and list((a / "evidence").glob("stop-gate-red-*.json")))
        r = run(str(S / "build_session.py"), "end", *P, "--note", "test")
        check("session end refuses a red gate without --red-ack", r.returncode == 1 and "RED" in (r.stdout + r.stderr))
        (proj / "BROKEN").unlink()
        r = hook("stop", stop_ev)
        sess = json.loads((a / "build_session.json").read_text())
        check("hook.stop allows a green build and resets the counter", r == {} and sess["stop_blocks"] == 0, json.dumps(r))
        (proj / "BROKEN").write_text("x")
        r = hook("stop", dict(stop_ev, cwd=str(ws)))
        check("hook.stop finds the active session when the session runs at the workspace root",
              r.get("decision") == "block", json.dumps(r)[:200])
        # AIP-aeom-core-009: the build belongs to the session that drives it; a planner beside it is not gated
        bev = lambda sid, c: {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": str(ws), "session_id": sid,
                              "tool_input": {"command": c}}
        hook("pre", bev("S-build", f'python aeom/scripts/build_session.py status --project "{proj}"'))
        own = json.loads((a / "build_owner.json").read_text()).get("session_id") if (a / "build_owner.json").exists() else None
        hook("pre", bev("S-plan", f'python aeom/scripts/build_session.py readiness --project "{proj}"'))
        own2 = json.loads((a / "build_owner.json").read_text()).get("session_id") if (a / "build_owner.json").exists() else None
        check("AIP-009: build_session status binds the build to its session; readiness from another session does not",
              own == "S-build" and own2 == "S-build", f"{own} {own2}")
        r_plan = hook("stop", dict(stop_ev, cwd=str(ws), session_id="S-plan"))
        r_build = hook("stop", dict(stop_ev, cwd=str(ws), session_id="S-build"))
        check("AIP-009: a red build does not block another session's stop, and still blocks its own",
              r_plan == {} and r_build.get("decision") == "block", f"{r_plan} {json.dumps(r_build)[:200]}")
        check("AIP-009: the rule-6 locks still apply to the other session (aeom/ edit denied)",
              denied(hook("pre", dict(ev("Edit", AEOM / "AEOM.md", old_string="a", new_string="b"), session_id="S-plan"))))
        check("AIP-009: build_owner.json is harness-written (hand edit denied)",
              denied(hook("pre", ev("Write", a / "build_owner.json", content="{}"))))
        start_cmd = f'python aeom/scripts/build_session.py start --project "{proj}" --skip-init'
        run(str(S / "build_session.py"), "start", *P, "--actor", "tester", "--skip-init")
        reset = not (a / "build_owner.json").exists()
        hook("post", {"hook_event_name": "PostToolUse", "tool_name": "PowerShell", "cwd": str(ws),
                      "session_id": "S-ps", "tool_input": {"command": start_cmd}})
        own3 = json.loads((a / "build_owner.json").read_text()).get("session_id") if (a / "build_owner.json").exists() else None
        check("build_session start forgets the old owner; the session that ran it (here from PowerShell) is bound "
              "after the command", reset and own3 == "S-ps", f"{reset} {own3}")
        (proj / "BROKEN").unlink()
        hook("stop", stop_ev)

        # ---------------- gate evidence -> transitions
        spec = a / "SPEC-demo-001.md"
        ct2 = lambda trig, *extra: run(str(S / "check_transition.py"), "--artifact", str(spec), "--trigger", trig,
                                       "--actor", "tester", "--attest", *extra)
        r = ct2("implementation_complete", "--evidence", "src/app.ts")
        check("implementation_complete on a SPEC is refused without green gate evidence",
              r.returncode == 1 and "build_gate" in r.stderr, r.stderr)
        g = run(str(S / "build_gate.py"), *P, "--stage", "full")
        evp = gate_path(g.stdout)
        evp_abs = evp if evp is None or evp.is_absolute() else proj / evp
        app = proj / "src" / "app.ts"
        app_text = app.read_text()
        app.write_text("export const changedAfterTheGate = 1;\n")
        r = ct2("implementation_complete", "--evidence", str(evp) if evp else "x")
        check("implementation_complete refuses a green gate that ran on other code (stale evidence)",
              r.returncode == 1 and "other code" in r.stderr, r.stderr[-400:])
        app.write_text(app_text)
        if evp_abs and evp_abs.exists():
            rep_g = json.loads(evp_abs.read_text())
            (ws / "gate-full-copy.json").write_text(json.dumps(rep_g))
            r = ct2("implementation_complete", "--evidence", str(ws / "gate-full-copy.json"))
            check("implementation_complete refuses a gate report outside the project's .aeom/evidence/",
                  r.returncode == 1 and "not in" in r.stderr, r.stderr[-400:])
            old = {k: v for k, v in rep_g.items() if k not in ("tree", "head")}
            (a / "evidence" / "gate-full-old.json").write_text(json.dumps(old))
            r = ct2("implementation_complete", "--evidence", str(a / "evidence" / "gate-full-old.json"))
            check("implementation_complete refuses a report that records no tree",
                  r.returncode == 1 and "records no tree" in r.stderr, r.stderr[-400:])
            (a / "evidence" / "gate-full-old.json").unlink()
        r = ct2("implementation_complete", "--evidence", str(evp) if evp else "x")
        check("implementation_complete accepted with a green full gate", g.returncode == 0 and r.returncode == 0,
              g.stdout[-400:] + r.stderr)
        g = run(str(S / "build_gate.py"), *P, "--stage", "done")
        check("done gate is RED while acceptance items fail", g.returncode == 1 and "acceptance" in g.stdout)
        for item, live in [("AC-001", True), ("AC-002", False), ("AC-003", False)]:
            run(str(S / "acceptance.py"), "mark", *P, "--item", item, "--pass", "--evidence", "ev.txt",
                "--actor", "evaluator", *(["--live"] if live else []))
        g = run(str(S / "build_gate.py"), *P, "--stage", "done")
        evd = gate_path(g.stdout)
        check("done gate is GREEN once every must item passes (live verified) and fixtures are real",
              g.returncode == 0, g.stdout[-800:])
        r = ct2("verification_passed", "--evidence", str(evp))
        check("verification_passed refuses a full-stage gate (needs done)", r.returncode == 1)
        r = ct2("verification_passed", "--evidence", str(evd) if evd else "x")
        check("verification_passed accepted with green done-gate evidence", r.returncode == 0, r.stderr)
        r = run(str(S / "build_session.py"), "end", *P, "--note", "all green")
        check("session end on green appends progress and deactivates",
              r.returncode == 0 and "Gate full green" in (a / "progress.md").read_text())

        # ---------------- metrics
        r = run(str(S / "report_metrics.py"), "--workspace", str(ws), "--json")
        m = json.loads(r.stdout)[0] if r.returncode == 0 else {}
        check("report_metrics computes build metrics (first-pass rate from the acceptance log)",
              m.get("evaluator_first_pass_rate") == round(2 / 3, 3) and m.get("acceptance_must_passing_share") == 1.0
              and m.get("stop_gate_escalations") == 1, json.dumps({k: m.get(k) for k in
                                                                     ["evaluator_first_pass_rate", "acceptance_must_passing_share", "stop_gate_escalations"]}))

        # ---------------- verdicts tied to commits (DIS-gymkhata-009 P-9)
        G = lambda *x: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                                       "-C", str(proj), *x], capture_output=True, text=True)
        mark = lambda item, *x: run(str(S / "acceptance.py"), "mark", *P, "--item", item, "--pass",
                                    "--evidence", "ev.txt", "--actor", "evaluator", *x)
        stale = lambda: json.loads(run(str(S / "acceptance.py"), "stale", *P, "--json").stdout or "{}")
        done = lambda: run(str(S / "build_gate.py"), *P, "--stage", "done")
        (proj / ".gitignore").write_text(".aeom/\nev.txt\n")
        (a / "acceptance" / "slices.json").write_text(json.dumps({"slices": {"1": ["AC-001", "AC-002"],
                                                                             "2": ["AC-003"]}}))
        (proj / "src" / "a.ts").write_text("export const a = 1;\n")
        G("init", "-q"); G("add", "-A"); G("commit", "-qm", "slice 1")
        g = done()
        check("P-9: done gate is RED for PASS verdicts recorded without a commit",
              g.returncode == 1 and "without a commit" in g.stdout, g.stdout[-600:])
        mark("AC-001", "--live"); mark("AC-002")
        (proj / "src" / "b.ts").write_text("export const b = 1;\n")
        G("add", "-A"); G("commit", "-qm", "slice 2")
        mark("AC-003")
        st = json.loads((a / "acceptance" / "acceptance.json").read_text(encoding="utf-8"))["status"]
        head = G("rev-parse", "HEAD").stdout.strip()
        check("P-9: mark records the commit and the first-PASS commit",
              st["AC-003"].get("commit") == head and st["AC-003"].get("first_pass_commit") == head
              and st["AC-001"].get("first_pass_commit") not in (None, head), json.dumps(st["AC-003"]))
        g = done()
        check("P-9: done gate is GREEN when every PASS is newer than its slice's files", g.returncode == 0,
              g.stdout[-600:])
        (proj / "src" / "b.ts").write_text("export const b = 2;\n")
        G("commit", "-qam", "change slice 2 file")
        s1 = [r["id"] for r in stale().get("stale", [])]
        g = done()
        check("P-9: a later change to slice 2's file makes only AC-003 stale, and done is RED",
              s1 == ["AC-003"] and g.returncode == 1 and "AC-003" in g.stdout, f"{s1} {g.stdout[-400:]}")
        mark("AC-003")
        (proj / "src" / "a.ts").write_text("export const a = 2;\n")
        s2 = [r["id"] for r in stale().get("stale", [])]
        check("P-9: an uncommitted change to slice 1's file makes AC-001 and AC-002 stale, not AC-003",
              s2 == ["AC-001", "AC-002"], str(s2))
        G("commit", "-qam", "fix slice 1")
        mark("AC-001", "--live"); mark("AC-002")
        g = done()
        check("P-9: re-running the stale items turns done GREEN without widening slice 2",
              g.returncode == 0 and stale().get("stale") == [], g.stdout[-600:])

        # ---------------- the P-9 holes Fable's probe found (DIS-gymkhata-009 F-7, P-23)
        SUITE = a / "acceptance" / "acceptance.json"
        def poke(item, **kv):                  # edit a verdict's status the way an old harness left it
            d = json.loads(SUITE.read_text(encoding="utf-8"))
            d["status"][item].update(kv)
            SUITE.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (proj / "src" / "a.ts").write_text("export const a = 3;\n")
        r = mark("AC-001", "--live")
        check("F-7 probe 1: mark --pass is refused while a tracked file has uncommitted changes",
              r.returncode != 0 and "dirty tree" in (r.stdout + r.stderr), (r.stdout + r.stderr)[-300:])
        G("checkout", "--", "src/a.ts")
        (proj / "src" / "feature.ts").write_text("export const f = 1;\n")
        r = mark("AC-001", "--live")
        check("F-7 probe 2: an untracked product file also blocks mark --pass",
              r.returncode != 0 and "src/feature.ts" in (r.stdout + r.stderr), (r.stdout + r.stderr)[-300:])
        (proj / "src" / "feature.ts").unlink()
        poke("AC-002", dirty=True)
        s3 = {r["id"]: r["why"] for r in stale().get("stale", [])}
        check("F-7: a verdict recorded on a dirty tree (before the refusal) counts as stale",
              list(s3) == ["AC-002"] and "dirty" in s3["AC-002"], str(s3))
        poke("AC-002", dirty=False)
        G("mv", "src/b.ts", "src/b2.ts")
        (proj / "src" / "b2.ts").write_text("export const b = 3;\n")
        G("add", "-A"); G("commit", "-qm", "rename and edit slice 2 file")
        s4 = [r["id"] for r in stale().get("stale", [])]
        check("F-7 probe 3: a file renamed and edited after its PASS makes the item stale (--no-renames)",
              s4 == ["AC-003"], str(s4))
        mark("AC-003")
        poke("AC-003", first_pass_commit="0" * 40)
        (proj / "src" / "c.ts").write_text("export const c = 1;\n")
        G("add", "-A"); G("commit", "-qm", "an unrelated file after a squash")
        s5 = [r["id"] for r in stale().get("stale", [])]
        check("F-7 probe 5: a slice whose first-PASS commit is gone (squash, fresh clone) counts any later change",
              s5 == ["AC-003"], str(s5))
        (proj / "e2e").mkdir(exist_ok=True)
        (proj / "e2e" / "export.spec.ts").write_text("// AC-003\n")
        G("add", "-A"); G("commit", "-qm", "the named test")
        mark("AC-003")                         # judged with its named test in place (N-4: the exemption needs that file unchanged)
        (proj / "src" / "c.ts").write_text("export const c = 2;\n")
        G("add", "-A"); G("commit", "-qm", "another change after the verdict")
        cfg = json.loads((a / "build.json").read_text())
        cfg["checks"]["full"].append({"name": "e2e", "cmd": f'"{PY}" -c "print(0)"', "covers": ["e2e/**"]})
        (a / "build.json").write_text(json.dumps(cfg, indent=2))
        g = done()
        rep = gate_path(g.stdout)
        rep = rep if rep is None or rep.is_absolute() else proj / rep
        fr = json.loads(rep.read_text()).get("acceptance", {}).get("fresh") if rep else None
        check("F-7 probe 4 remedy: an item whose named test ran green in this done run is not stale (done GREEN)",
              g.returncode == 0 and fr == ["AC-003"] and [r["id"] for r in stale().get("stale", [])] == ["AC-003"],
              f"{fr} {g.stdout[-500:]}")
        cfg["checks"]["full"][-1]["cmd"] = f'"{PY}" -c "import sys; sys.exit(1)"'
        (a / "build.json").write_text(json.dumps(cfg, indent=2))
        g = done()
        check("F-7: the exemption needs that check to pass in the same run (red check -> AC-003 stale again)",
              g.returncode == 1 and "AC-003" in g.stdout, g.stdout[-500:])
        cfg["checks"]["full"][-1]["cmd"] = f'"{PY}" -c "print(0)"'
        (a / "build.json").write_text(json.dumps(cfg, indent=2))
        (proj / "e2e" / "export.spec.ts").write_text("// AC-003 (weakened: asserts nothing)\n")
        G("add", "-A"); G("commit", "-qm", "weaken the named test")
        g = done()
        check("N-4: a green covering check does not exempt an item whose named test changed since its verdict",
              g.returncode == 1 and "AC-003" in g.stdout, g.stdout[-500:])
        cfg["checks"]["full"].pop()
        (a / "build.json").write_text(json.dumps(cfg, indent=2))
        mark("AC-003")

        # ---------------- installer + retrofit
        r = run(str(S / "install_workspace.py"), "--workspace", str(ws))
        st = json.loads((ws / ".claude" / "settings.json").read_text())
        cmd = st["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        check("install_workspace writes live hook settings", r.returncode == 0 and "aeom/hooks/run.sh" in cmd)
        r2 = run(str(S / "install_workspace.py"), "--workspace", str(ws))
        st2 = json.loads((ws / ".claude" / "settings.json").read_text())
        check("install_workspace is idempotent (no duplicate hook entries)",
              len(st2["hooks"]["PreToolUse"]) == 1 and len(st2["hooks"]["Stop"]) == 1)
        # the installed command must locate the real hook from a project dir, with Windows-style separators
        # A COPY of aeom/hooks, not a symlink: creating symlinks on Windows needs Developer Mode
        # or admin rights (WinError 1314). The hook needs only its own folder for this check.
        shutil.copytree(AEOM / "hooks", ws / "aeom" / "hooks",
                        ignore=shutil.ignore_patterns("__pycache__"))
        if not SH:
            check("installed hook command resolves aeom/hooks (skipped: no `sh` on PATH — install Git "
                  "for Windows; Claude Code runs hooks through it)", True)
        for label, pdir in [("forward slashes", proj.as_posix()),
                            ("backslashes", proj.as_posix().replace("/", "\\"))]:
            if not SH:
                break
            p = subprocess.run([SH, "-c", cmd], input=json.dumps(bash("sed -i x .aeom/ledger.json")),
                               capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(proj),
                               env={**os.environ, "CLAUDE_PROJECT_DIR": pdir})
            out = json.loads(p.stdout) if p.stdout.strip() else {}
            check(f"installed hook command resolves aeom/hooks from a project dir ({label})", denied(out),
                  p.stdout + p.stderr)

        legacy = ws / "legacy"
        (legacy / ".aeom").mkdir(parents=True)
        shutil.copy(a / "project.json", legacy / ".aeom" / "project.json")
        (legacy / ".aeom" / "PO-demo-001.md").write_text(art("PO-demo-001", "product_overview", "frozen", [], PO_BODY))
        (legacy / ".aeom" / "ledger.json").write_text(json.dumps({"project": "demo", "ledger_version": "1.0.0",
                                                                  "entries": []}))
        (legacy / "package.json").write_text(json.dumps({"scripts": {"typecheck": "tsc", "lint": "eslint .",
                                                                     "test": "vitest run", "dev": "vite"}}))
        before = (legacy / ".aeom" / "PO-demo-001.md").read_text()
        r = run(str(S / "retrofit_project.py"), "--project", str(legacy))
        b = json.loads((legacy / ".aeom" / "build.json").read_text()) if (legacy / ".aeom" / "build.json").exists() else {}
        check("retrofit adds build.json with detected commands, ACC draft and manifest; existing artifacts untouched",
              r.returncode == 0 and [c["cmd"] for c in b.get("checks", {}).get("fast", [])] == ["npm run typecheck", "npm run lint"]
              and (legacy / ".aeom" / "acceptance" / "ACC-demo-001.md").exists()
              and (legacy / ".aeom" / "PO-demo-001.md").read_text() == before
              and "remaining before /start-implementation" in r.stdout, r.stdout + r.stderr)

        # ---------------- AIP-aeom-core-010: UI quality baseline
        cbc = str(S / "check_baseline_coverage.py")
        base = json.loads((AEOM / "knowledge" / "baselines" / "ui-quality.json").read_text(encoding="utf-8"))
        md = (AEOM / "knowledge" / "baselines" / "ui-quality.md").read_text(encoding="utf-8")
        check("baseline md lists exactly the json's items",
              all(f"| {it['id']} |" in md for it in base["items"]) and md.count("| UQ-") == len(base["items"]))
        bws = ws / "bws"
        bws.mkdir()
        bp = make_project(bws)
        bpj = bp / ".aeom" / "project.json"
        bas = bp / ".aeom" / "architecture" / "AS-demo-001.md"
        r = run(cbc, "--project", str(bp))
        check("a project with no 'ui' (predates AIP-010) is SKIP, not red", r.returncode == 0 and "SKIP" in r.stdout, r.stdout)
        pj = json.loads(bpj.read_text())
        bpj.write_text(json.dumps({**pj, "ui": False}))
        r = run(cbc, "--project", str(bp))
        check("ui: false is SKIP", r.returncode == 0 and "no user interface" in r.stdout, r.stdout)
        bpj.write_text(json.dumps({**pj, "ui": {"baseline": 1, "traits": []}}))
        r = run(cbc, "--project", str(bp))
        check("ui project with an empty AS §5 fails coverage", r.returncode == 1 and "UQ-01" in r.stdout, r.stdout)
        std_ids = [ln.split()[0] for ln in run(cbc, "--project", str(bp), "--list").stdout.splitlines()]
        check("pwa/offline items need their trait", "UQ-24" not in std_ids and "UQ-25" not in std_ids and "UQ-23" in std_ids,
              str(std_ids))
        rows = "\n".join(f"| QA-{n:02d} | {i} scenario | | | e2e |" for n, i in enumerate(std_ids, 1) if i != "UQ-06")
        def write_as(extra_row: str, state: str = "frozen") -> None:
            bas.write_text(art("AS-demo-001", "architecture_spec", state, ["PO-demo-001"],
                               f"## 5. Quality Attribute Scenarios\n\n| ID | Attribute | Scenario | Target | Verified by |\n|---|---|---|---|---|\n{rows}\n{extra_row}\n\n## 6. Cross-Cutting Concerns\n"),
                           encoding="utf-8")
        write_as("| UQ-06 N/A: internal tool | | | | |")
        r = run(cbc, "--project", str(bp))
        check("UQ-06 (themes) N/A without the owner's decision fails", r.returncode == 1 and "UQ-06" in r.stdout, r.stdout)
        write_as("| UQ-06 N/A: owner decided 2026-12-05, internal tool | | | | |")
        r = run(cbc, "--project", str(bp))
        check("every required item covered (UQ-06 N/A by the owner) passes", r.returncode == 0 and "OK:" in r.stdout, r.stdout)
        bpj.write_text(json.dumps({**pj, "profile": "lightweight", "ui": {"baseline": 1, "traits": ["pwa"]}}))
        lw_ids = [ln.split()[0] for ln in run(cbc, "--project", str(bp), "--list").stdout.splitlines()]
        check("lightweight requires only the lightweight subset; pwa trait adds nothing outside it",
              set(lw_ids) == {it["id"] for it in base["items"] if it["class"] == "required" and it["lightweight"]}, str(lw_ids))
        sys.path.insert(0, str(S))
        import check_baseline_coverage as _cbc
        fake = {"version": 2, "items": [{"id": "UQ-90", "class": "required", "lightweight": True, "since": 2, "rule": "x"},
                                        {"id": "UQ-91", "class": "required", "lightweight": True, "since": 1, "rule": "y"}]}
        check("a pinned baseline version does not pick up later items",
              [i["id"] for i in _cbc.required_items({"profile": "standard"}, {"baseline": 1}, fake)] == ["UQ-91"])
        # the transition guard
        bpj.write_text(json.dumps({**pj, "ui": {"baseline": 1, "traits": []}}))
        bas.write_text(art("AS-demo-001", "architecture_spec", "review", ["PO-demo-001"], "## 5. QA\n\n## 6. X\n"), encoding="utf-8")
        r = run(str(S / "check_transition.py"), "--artifact", str(bas), "--trigger", "all_reviews_approve",
                "--actor", "harness", "--dry-run")
        check("check_transition refuses approving an AS whose §5 misses baseline items",
              r.returncode != 0 and "UI quality baseline not covered" in (r.stdout + r.stderr), r.stdout + r.stderr)
        write_as("| UQ-06 | Themes | light, dark, device | AA | axe per theme |", state="review")
        r = run(str(S / "check_transition.py"), "--artifact", str(bas), "--trigger", "all_reviews_approve",
                "--actor", "harness", "--dry-run")
        check("a covered AS passes the baseline guard", "UI quality baseline not covered" not in (r.stdout + r.stderr),
              r.stdout + r.stderr)
        # init_project records the ui field
        r1 = run(str(S / "init_project.py"), "ui-web", "--route", "vision", "--workspace", str(bws), "--ui-traits", "pwa,offline")
        r2 = run(str(S / "init_project.py"), "ui-none", "--route", "vision", "--workspace", str(bws), "--ui", "none")
        u1 = json.loads((bws / "ui-web" / ".aeom" / "project.json").read_text()).get("ui") if r1.returncode == 0 else None
        u2 = json.loads((bws / "ui-none" / ".aeom" / "project.json").read_text()).get("ui", "missing") if r2.returncode == 0 else None
        check("init_project pins the baseline version and traits, or ui: false",
              u1 == {"baseline": base["version"], "traits": ["offline", "pwa"]} and u2 is False,
              f"{u1} {u2} {r1.stdout}{r1.stderr}{r2.stderr}")

        # ---------------- a timed-out check stops its whole process tree (IF-086)
        sys.path.insert(0, str(S))
        import build_gate as _bg
        import time
        pidf = ws / "child.pid"
        child_py, parent_py = ws / "child.py", ws / "parent.py"
        # The child lets go of the output pipe and outlives its parent, like a test server a runner leaves behind.
        child_py.write_text(f"import os, time\nopen(r'{pidf}', 'w').write(str(os.getpid()))\ntime.sleep(300)\n")
        parent_py.write_text(f"import subprocess, sys, time\nD = subprocess.DEVNULL\n"
                             f"subprocess.Popen([sys.executable, r'{child_py}'], stdin=D, stdout=D, stderr=D)\n"
                             "time.sleep(15)\n")
        code, out, _ = _bg._once(f'"{sys.executable}" "{parent_py}"', ws, 4, None)
        cpid = int(pidf.read_text()) if pidf.exists() else -1
        time.sleep(1)
        if os.name == "nt":
            alive = str(cpid) in subprocess.run(["tasklist", "/FI", f"PID eq {cpid}"], capture_output=True,
                                                text=True).stdout
        else:
            try:
                os.kill(cpid, 0)
                alive = True
            except OSError:
                alive = False
        check("a timed-out check stops the processes it started, not only its shell (IF-086)",
              code == 124 and cpid > 0 and not alive, f"code={code} child={cpid} alive={alive} {out[-200:]}")
        if alive:   # a red run must not leave the test's own child behind
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/PID", str(cpid)], capture_output=True)
            else:
                os.kill(cpid, 9)

        # ---------------- optional real capture
        if os.environ.get("AEOM_TEST_NETWORK") == "1":
            (a / "external_deps.json").write_text(json.dumps({"services": [{
                "service": "github", "base_url": "https://api.github.com", "auth": "none",
                "docs": "https://docs.github.com/rest", "limits": "60/h unauthenticated [E2]",
                "endpoints": [{"id": "gh.zen", "method": "GET", "path": "/zen",
                               "fixture": "fixtures/external/github/zen.json", "schema": "src/schemas.ts"}]}]}))
            r = run(str(S / "check_fixtures.py"), "capture", *P, "--endpoint", "gh.zen")
            r2 = run(str(S / "check_fixtures.py"), "validate", *P)
            check("capture records a real HTTP response that validate accepts",
                  r.returncode == 0 and "HTTP 200" in r.stdout and r2.returncode == 0, r.stdout + r.stderr + r2.stdout)
    finally:
        shutil.rmtree(ws, ignore_errors=True)

    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks behaved as specified")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
