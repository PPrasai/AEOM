#!/usr/bin/env python3
"""Self-test for AIP-aeom-core-011: gate runner, planning gates, QA defects, Knowledge Manager, change intake.

    python aeom/tests/test_aip011.py

Builds throwaway workspaces and exercises every new rule through the real scripts and the real hook
launcher. Exit 0 iff every check behaves as specified. Run it with tests/test_build_loop.py after any
change to aeom/scripts/ or aeom/hooks/.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

if os.name == "nt" and not sys.flags.utf8_mode:
    sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.argv]))
os.environ["PYTHONUTF8"] = "1"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_build_loop as t  # noqa: E402  (helpers: run, hook, art, make_project, good_suite, denied)

AEOM, S, PY = t.AEOM, t.S, t.PY
check, run, hook, art, denied = t.check, t.run, t.hook, t.art, t.denied
GIT = shutil.which("git")


def git(cwd: Path, *args: str) -> str:
    p = subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@t.invalid",
                        "-c", "commit.gpgsign=false", *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.stdout.strip()


def py(code: str) -> str:
    return f'"{PY}" -c "{code}"'


def set_cfg(proj: Path, **kv) -> dict:
    p = proj / ".aeom" / "build.json"
    cfg = json.loads(p.read_text())
    for k, v in kv.items():
        if v is None:
            cfg.pop(k, None)
        else:
            cfg[k] = v
    p.write_text(json.dumps(cfg, indent=2))
    return cfg


def gate(proj: Path, stage: str, *extra: str) -> dict:
    r = run(str(S / "build_gate.py"), "--project", str(proj), "--stage", stage, "--json", *extra)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"result": "error", "raw": r.stdout + r.stderr, "checks": [], "problems": [], "skipped": []}


def names(rep: dict, key: str = "checks") -> list[str]:
    return [c["name"] for c in rep.get(key, [])]


def frozen_acc(proj: Path, suite: dict) -> None:
    """A frozen, sealed acceptance suite written the way the transitions would leave it."""
    sys.path.insert(0, str(S))
    import acceptance
    d = proj / ".aeom" / "acceptance"
    d.mkdir(parents=True, exist_ok=True)
    (d / "acceptance.json").write_text(json.dumps(suite, indent=2))
    (d / "ACC-demo-001.md").write_text(art("ACC-demo-001", "acceptance_suite", "frozen", ["PO-demo-001"],
                                           extra=f'suite_file: acceptance.json\nsuite_hash: "{acceptance.suite_hash(suite)}"\n'),
                                       encoding="utf-8")
    led = proj / ".aeom" / "ledger.json"
    L = json.loads(led.read_text())
    if not any(e["artifact_id"] == "ACC-demo-001" for e in L["entries"]):
        L["entries"].append({"seq": len(L["entries"]) + 1, "timestamp": "2026-11-24T00:00:00+00:00",
                             "artifact_id": "ACC-demo-001", "artifact_version": "0.1.0", "from_state": None,
                             "to_state": "frozen", "trigger": "fixture", "authority": "test", "actor": "tester",
                             "evidence_links": []})
        led.write_text(json.dumps(L, indent=2))


def gate_runner(ws: Path) -> None:
    proj = t.make_project(ws)
    a = proj / ".aeom"
    marker = proj / "full_ran.txt"
    set_cfg(proj, stop_stage=None, checks={
        "fast": [{"name": "typecheck", "cmd": py("print(0)")}],
        "contract": [{"name": "replay", "cmd": f'"{PY}" full_check.py'}],
        "full": [{"name": "unit", "cmd": py("open('full_ran.txt','a').write('x')")}]})
    (proj / "BROKEN").write_text("x")
    rep = gate(proj, "full")
    check("the cheap contract group runs before full, and a red group stops the run",
          rep["result"] == "red" and names(rep) == ["typecheck", "replay"] and names(rep, "skipped") == ["unit"]
          and not marker.exists(), json.dumps(rep)[:600])
    rep = gate(proj, "full", "--keep-going")
    check("--keep-going runs every group", names(rep) == ["typecheck", "replay", "unit"] and marker.exists())
    (proj / "BROKEN").unlink()
    rep = gate(proj, "full", "--only-failed")
    part = sorted(p.name for p in (a / "evidence").glob("gate-partial-full-*.json"))
    check("--only-failed re-runs what the last complete run left red or skipped, as a partial report",
          rep.get("partial") is True and names(rep) == ["replay"] and rep["result"] == "green" and len(part) == 1,
          json.dumps(rep)[:400])
    r = run(str(S / "check_transition.py"), "--artifact", str(a / "SPEC-demo-001.md"), "--trigger",
            "implementation_complete", "--actor", "harness", "--evidence", f".aeom/evidence/{part[0]}", "--dry-run")
    check("a partial gate report is not transition evidence", r.returncode != 0 and "GREEN" in r.stderr, r.stderr)
    rep = gate(proj, "fast", "--checks", "typecheck", "--no-save", "--source", "post-edit")
    tl = [json.loads(x) for x in (a / "evidence" / "check_timings.jsonl").read_text().splitlines()]
    check("every executed check is timed, unsaved runs included, with who ran it",
          rep.get("partial") is True and any(x.get("source") == "post-edit" and x["name"] == "typecheck" for x in tl))

    # reuse needs a tree identity: git
    if GIT:
        marker.unlink()
        (proj / ".gitignore").write_text(".aeom/\nfull_ran.txt\ncount.txt\n")
        (proj / "styles").mkdir()
        (proj / "styles" / "a.css").write_text("a{}")
        set_cfg(proj, checks={
            "fast": [{"name": "typecheck", "cmd": py("print(0)")},
                     {"name": "palette", "cmd": py("print(0)"), "inputs": ["styles/**"]}],
            "full": [{"name": "unit", "cmd": py("open('full_ran.txt','a').write('x')")}],
            "live": [{"name": "live", "cmd": py("print(1)")}]})
        git(proj, "init", "-q")
        git(proj, "add", "-A")
        git(proj, "commit", "-q", "-m", "init")
        r1 = gate(proj, "full")
        r2 = gate(proj, "full")
        check("a check green on the same tree is reused, not run again",
              r1["result"] == "green" and r2["result"] == "green" and all(c.get("reused") for c in r2["checks"])
              and marker.read_text() == "x", json.dumps(r2)[:500])
        (proj / "src" / "x.ts").write_text("export const x = 1;\n")
        r3 = gate(proj, "full")
        by = {c["name"]: c for c in r3["checks"]}
        check("a changed tree re-runs the checks, except one whose declared inputs are unchanged",
              not by["typecheck"].get("reused") and not by["unit"].get("reused") and by["palette"].get("reused") is True,
              json.dumps(r3)[:500])
        r4 = gate(proj, "full", "--no-reuse")
        check("--no-reuse runs everything", not any(c.get("reused") for c in r4["checks"]))
        r5 = gate(proj, "done")
        check("the done stage never reuses a result", not any(c.get("reused") for c in r5["checks"])
              and "live" in names(r5), json.dumps(r5)[:300])

        # lanes: off by default; on, a lane verifies a commit in its own worktree and feeds the cache
        r = run(str(S / "lane.py"), "run", "--project", str(proj))
        check("lanes are off unless build.json enables them", r.returncode != 0 and "lanes are off" in r.stderr, r.stderr)
        set_cfg(proj, lanes={"enabled": True, "init": py("print('lane up')")})
        git(proj, "add", "-A")
        git(proj, "commit", "-q", "-m", "second")
        r = run(str(S / "lane.py"), "run", "--project", str(proj))
        lanes = sorted((a / "evidence").glob("lane-*.json"))
        lane = json.loads(lanes[-1].read_text()) if lanes else {}
        check("a lane runs the full stage on a commit in its own worktree and removes it",
              r.returncode == 0 and lane.get("result") == "green" and lane.get("lane_sha")
              and not any((a / "lanes").glob("*/src")), r.stdout + r.stderr)
        r6 = gate(proj, "full")
        check("the lane's green results are reused by the next gate on that commit",
              all(c.get("reused") for c in r6["checks"]), json.dumps(r6)[:400])
        r7 = gate(proj, "capability", "--capability", "CAP-001", "--lane-evidence", f".aeom/evidence/{lanes[-1].name}")
        check("a capability can close on a green lane report for a commit in its history",
              r7.get("lane", {}).get("sha") == lane.get("lane_sha") and all(c.get("from_lane") for c in r7["checks"]),
              json.dumps(r7)[:400])
    else:
        print("SKIP  reuse and lane checks (git not found)")

    # parallel
    slow = py("import time; time.sleep(1.5)")
    set_cfg(proj, lanes=None, checks={"fast": [{"name": "a", "cmd": slow, "parallel": True, "cache": False},
                                               {"name": "b", "cmd": slow, "parallel": True, "cache": False},
                                               {"name": "c", "cmd": py("print(0)"), "cache": False}],
                                      "full": [{"name": "unit", "cmd": py("print(0)"), "cache": False}]})
    t0 = time.time()
    rep = gate(proj, "fast")
    took = time.time() - t0
    check("checks marked parallel run side by side, and the report keeps the declared order",
          rep["result"] == "green" and names(rep) == ["a", "b", "c"] and rep["duration_s"] >= 3.0 and took < 2.9,
          f"{took:.1f}s {json.dumps(rep)[:300]}")

    # retry -> flaky
    flaky = py("import os,sys; n=int(open('count.txt').read()) if os.path.exists('count.txt') else 0; "
               "open('count.txt','w').write(str(n+1)); sys.exit(0 if n else 1)")
    set_cfg(proj, checks={"fast": [{"name": "typecheck", "cmd": py("print(0)"), "cache": False}],
                          "full": [{"name": "e2e", "cmd": flaky, "retry": 1, "cache": False}]})
    rep = gate(proj, "full")
    fl = (a / "evidence" / "flaky_log.jsonl")
    check("a check that passes only on a re-run is green but recorded as flaky",
          rep["result"] == "green" and rep["checks"][-1].get("flaky") is True and fl.exists()
          and any("FLAKY" in w for w in rep["warnings"]), json.dumps(rep)[:400])
    (proj / "count.txt").unlink()
    rep = gate(proj, "done")
    e2e = [c for c in rep["checks"] if c["name"] == "e2e"]
    check("the done stage allows no retry", e2e and e2e[0]["pass"] is False and not e2e[0].get("flaky"),
          json.dumps(rep)[:300])

    # capability narrowing
    set_cfg(proj, checks={"fast": [{"name": "typecheck", "cmd": py("print(0)"), "cache": False}],
                          "full": [{"name": "e2e", "cmd": py("print('whole')"), "cache": False,
                                    "capability_cmd": py("print('only {capability}')")}]})
    rep = gate(proj, "capability", "--capability", "CAP-001")
    e2e = [c for c in rep["checks"] if c["name"] == "e2e"][0]
    check("capability_cmd narrows a check to the capability and marks the report",
          "CAP-001" in e2e["cmd"] and e2e.get("narrowed") and rep.get("narrowed") is True, json.dumps(rep)[:300])
    rep = gate(proj, "full")
    check("the full stage runs the whole command", "whole" in rep["checks"][-1]["cmd"] and not rep.get("narrowed"))

    # defects
    ev = a / "evidence" / "repro.md"
    ev.write_text("steps")
    D = ["--project", str(proj)]
    r = run(str(S / "defects.py"), "add", *D, "--severity", "major", "--title", "Export misses a column",
            "--clause", "AC-003", "--repro", "export", "--evidence", str(ev), "--actor", "qa", "--capability", "CAP-002")
    g_full, g_cap1 = gate(proj, "full"), gate(proj, "capability", "--capability", "CAP-001")
    g_cap2 = gate(proj, "capability", "--capability", "CAP-002")
    check("an open major defect blocks its own capability's gate only",
          r.returncode == 0 and g_full["result"] == "green"
          and not any("MAJOR" in p for p in g_cap1["problems"]) and any("MAJOR" in p for p in g_cap2["problems"]),
          json.dumps(g_cap2["problems"]))
    run(str(S / "defects.py"), "add", *D, "--severity", "blocker", "--title", "Tenant A sees tenant B",
        "--clause", "CON-demo-001#I-01", "--repro", "sign in as B", "--evidence", str(ev), "--actor", "qa",
        "--found-by", "owner")
    g = gate(proj, "fast")
    check("an open blocker makes every stage red", g["result"] == "red" and any("BLOCKER" in p for p in g["problems"]))
    r = run(str(S / "defects.py"), "resolve", *D, "--id", "DEF-002", "--evidence", str(ev), "--actor", "impl")
    r2 = run(str(S / "defects.py"), "resolve", *D, "--id", "DEF-002", "--evidence", str(ev), "--actor", "impl",
             "--owner-ack", "ok, verified")
    check("a blocker is resolved only with the owner's acknowledgement",
          r.returncode != 0 and r2.returncode == 0 and gate(proj, "fast")["result"] == "green", r.stderr + r2.stderr)

    # hook: protected files, commit bypass, post-edit subset, stop default
    ev_w = lambda p: {"hook_event_name": "PreToolUse", "tool_name": "Write", "cwd": str(proj),  # noqa: E731
                      "tool_input": {"file_path": str(p), "content": "{}"}}
    check("harness-written logs and evidence cannot be hand-authored",
          all(denied(hook("pre", ev_w(p))) for p in [a / "defects.jsonl", a / "findings.jsonl", a / "scope_signoff.json",
                                                    a / "evidence" / "cold-read-all-x.json",
                                                    a / "evidence" / "toolchain-proof-x.json",
                                                    a / "evidence" / "check_timings.jsonl"]))
    bash = lambda c: {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": str(proj),  # noqa: E731
                      "tool_input": {"command": c}}
    quiet = denied(hook("pre", bash('git commit -n -m "x"')))
    (a / "build_session.json").write_text(json.dumps({"active": True, "stop_blocks": 0}))
    check("during a build session `git commit --no-verify` is denied, a normal commit is not",
          not quiet and denied(hook("pre", bash('git commit -n -m "x"')))
          and denied(hook("pre", bash('git add . && git commit --no-verify -m "x"')))
          and not denied(hook("pre", bash('git commit -m "does -n matter"'))))
    set_cfg(proj, post_edit_checks=["good"], fast_check_globs=["src/**"],
            checks={"fast": [{"name": "good", "cmd": py("print(0)"), "cache": False},
                             {"name": "slowlint", "cmd": py("import sys; sys.exit(1)"), "cache": False}],
                    "full": [{"name": "unit", "cmd": py("import sys; sys.exit(1)"), "cache": False}]})
    pe = {"hook_event_name": "PostToolUse", "tool_name": "Write", "cwd": str(proj),
          "tool_input": {"file_path": str(proj / "src" / "x.ts"), "content": "x"}}
    (proj / "src" / "x.ts").write_text("x")
    r_sub = hook("post", pe)
    set_cfg(proj, post_edit_checks="fast")
    r_all = hook("post", pe)
    check("post_edit_checks as a list runs only the named fast checks",
          r_sub.get("decision") != "block" and r_all.get("decision") == "block", f"{r_sub} {r_all}")
    set_cfg(proj, checks={"fast": [{"name": "good", "cmd": py("print(0)"), "cache": False}],
                          "full": [{"name": "unit", "cmd": py("import sys; sys.exit(1)"), "cache": False}]})
    r = hook("stop", {"hook_event_name": "Stop", "cwd": str(proj)})
    check("the Stop gate defaults to the fast stage", r.get("decision") != "block", str(r)[:300])
    (a / "build_session.json").write_text(json.dumps({"active": False}))

    # findings, escalations, metrics
    (a / "IMPLEMENTATION_FINDINGS.md").write_text("# log\n\n### IF-001 · a\n\n### IF-002 · b\n")
    F = ["--project", str(proj)]
    r = run(str(S / "findings.py"), "add", *F, "--slice", "1", "--where", "SPEC A.6", "--finding",
            "transaction handle unbound", "--decision", "context carries tx", "--root-cause", "plan_ambiguity",
            "--actor", "impl")
    r_irr = run(str(S / "findings.py"), "add", *F, "--slice", "1", "--where", "CON", "--finding", "drop a column",
                "--decision", "dropped", "--root-cause", "spec_error", "--actor", "impl", "--irreversible")
    fwd = run(str(S / "findings.py"), "forward", *F, "--slice", "1")
    check("findings continue a legacy log's numbering, refuse irreversible decisions and list classes to apply forward",
          "IF-003" in r.stdout and r_irr.returncode != 0 and "plan_ambiguity (1)" in fwd.stdout, r.stdout + fwd.stdout)
    e1 = run(str(S / "findings.py"), "escalate", *F, "--decision-type", "user_facing_scope", "--question",
             "cut export?", "--actor", "impl")
    e2 = run(str(S / "findings.py"), "answer", *F, "--id", "ESC-001", "--outcome", "approved_unchanged",
             "--owner", "tester", "--said", "yes cut it")
    m = json.loads(run(str(S / "report_metrics.py"), "--workspace", str(ws), "--json").stdout)[0]
    check("metrics count findings, escalations, gate time and defects",
          e1.returncode == 0 and e2.returncode == 0 and m["findings"]["total"] == 3
          and m["escalations"]["approved_unchanged_share"] == 1.0 and m["gate_minutes"] is not None
          and m["defects"]["blocker"] == 1 and m["flaky_runs"] >= 1, json.dumps(m)[:900] + e1.stderr + e2.stderr)


RULES_PO = """## 2. Target Users
owner, member

## 4. Core Capabilities
| ID | Capability |
|---|---|
| CAP-001 | Browse records |
| CAP-002 | Export records |

## 5. Explicit Non-Goals
No billing.
"""
AS_BODY = """## 5. Quality Attribute Scenarios
| ID | Attribute | Scenario |
|---|---|---|
| QA-01 | Latency | list in 1 s |

## 6. Cross-Cutting
none
"""
CON_BODY = """## 3. Invariants
| ID | Invariant | Enforced by | Deterministic check |
|---|---|---|---|
| I-01 | totals add up | db | property test |

## 4. Evolution
Rule for CAP-002 exports only.
"""


def planning(ws: Path) -> None:
    proj = t.make_project(ws)
    a = proj / ".aeom"
    P = ["--project", str(proj)]
    pj = json.loads((a / "project.json").read_text())
    (a / "PO-demo-001.md").write_text(art("PO-demo-001", "product_overview", "approved", [], RULES_PO), encoding="utf-8")
    (a / "architecture" / "AS-demo-001.md").write_text(art("AS-demo-001", "architecture_spec", "frozen", ["PO-demo-001"], AS_BODY), encoding="utf-8")
    (a / "contracts" / "CON-demo-001.md").write_text(art("CON-demo-001", "contract", "frozen", ["AS-demo-001"], CON_BODY), encoding="utf-8")
    L = json.loads((a / "ledger.json").read_text())
    L["entries"][0]["to_state"] = "approved"
    (a / "ledger.json").write_text(json.dumps(L, indent=2))
    freeze = lambda: run(str(S / "check_transition.py"), "--artifact", str(a / "PO-demo-001.md"), "--trigger",  # noqa: E731
                         "freeze", "--actor", "harness", "--attest", "--dry-run")
    r_old = freeze()
    (a / "project.json").write_text(json.dumps({**pj, "aeom_rules": 11}))
    r_new = freeze()
    check("a Product Overview freeze needs the owner's scope sign-off only under aeom_rules >= 11",
          r_old.returncode == 0 and r_new.returncode != 0 and "scope sign-off" in r_new.stderr, r_old.stderr + r_new.stderr)

    r = run(str(S / "scope_matrix.py"), "init", *P)
    r1 = run(str(S / "scope_matrix.py"), "validate", *P)
    check("a scaffolded scope matrix does not validate until its placeholders are replaced",
          r.returncode == 0 and r1.returncode != 0 and "TODO" in r1.stdout, r1.stdout)
    mp = a / "scope_matrix.json"
    m = {"matrix_version": 1, "project": "demo", "roles": ["owner", "member"], "things": ["record"],
         "events": ["create", "view", "end"],
         "cells": [{"id": "SM-001", "role": "*", "thing": "record", "event": "view", "scope": "in", "capability": "CAP-001"},
                   {"id": "SM-002", "role": "owner", "thing": "record", "event": "create", "scope": "in", "capability": "CAP-002"}]}
    mp.write_text(json.dumps(m))
    r2 = run(str(S / "scope_matrix.py"), "validate", *P)
    m["cells"] += [{"id": "SM-003", "role": "member", "thing": "record", "event": "create", "scope": "out", "reason": "members only read"},
                   {"id": "SM-004", "role": "*", "thing": "record", "event": "end", "scope": "na", "reason": "records are never deleted"}]
    mp.write_text(json.dumps(m))
    r3 = run(str(S / "scope_matrix.py"), "validate", *P)
    check("every role x thing x event must be answered", r2.returncode != 0 and "unanswered" in r2.stdout
          and r3.returncode == 0, r2.stdout + r3.stdout)
    m["cells"].append({"id": "SM-005", "role": "*", "thing": "record", "event": "view", "scope": "out", "reason": "clash on purpose"})
    mp.write_text(json.dumps(m))
    r4 = run(str(S / "scope_matrix.py"), "validate", *P)
    m["cells"].pop()
    mp.write_text(json.dumps(m))
    check("two equally specific cells may not disagree", r4.returncode != 0 and "two ways" in r4.stdout, r4.stdout)
    rc = run(str(S / "scope_matrix.py"), "card", *P)
    card = (a / "SCOPE_CARD.md").read_text(encoding="utf-8") if (a / "SCOPE_CARD.md").exists() else ""
    s_bad = run(str(S / "scope_matrix.py"), "signoff", *P, "--owner", "someone-else", "--said", "fine")
    s_ok = run(str(S / "scope_matrix.py"), "signoff", *P, "--owner", "tester", "--said", "looks right, go")
    check("the scope card renders and only the named owner's words sign it",
          rc.returncode == 0 and "| record | owner | all | — |" in card and "members only read" in card
          and s_bad.returncode != 0 and s_ok.returncode == 0, card + s_bad.stderr + s_ok.stderr)
    r_signed = freeze()
    m["things"].append("invoice")
    m["cells"].append({"id": "SM-006", "role": "*", "thing": "invoice", "event": "*", "scope": "out", "reason": "no billing yet"})
    mp.write_text(json.dumps(m))
    r_void = freeze()
    m["things"].pop()
    m["cells"].pop()
    mp.write_text(json.dumps(m))
    check("a signed scope lets the overview freeze, and any later change to the scope voids the sign-off",
          r_signed.returncode == 0 and r_void.returncode != 0 and "changed after" in r_void.stderr, r_signed.stderr + r_void.stderr)

    # acceptance coverage per cell, invariant and scenario
    (a / "PO-demo-001.md").write_text(art("PO-demo-001", "product_overview", "frozen", [], RULES_PO), encoding="utf-8")
    L["entries"][0]["to_state"] = "frozen"
    (a / "ledger.json").write_text(json.dumps(L, indent=2))
    suite = t.good_suite()
    frozen_acc(proj, suite)
    v = run(str(S / "acceptance.py"), "validate", *P)
    check("under aeom_rules >= 11 an uncovered scope cell, invariant, scenario and a bare browser item each fail",
          v.returncode != 0 and all(x in v.stdout for x in ["in-scope cells with no must item", "contract invariants named by no",
                                                           "quality scenarios named by no", "no `judgement`"]), v.stdout)
    suite["items"][0].update(scope_cells=["SM-001"], qa=["QA-01"], judgement="visual density is a judgement call")
    suite["items"][1].update(judgement="the error wording is judged by a person")
    suite["items"][2].update(scope_cells=["SM-002"], check="tests/acceptance/export.spec.ts")
    cfg = set_cfg(proj, locked_paths=["tests/acceptance/**"], stop_stage=None,
                  checks={"fast": [{"name": "typecheck", "cmd": py("print(0)")}],
                          "property": [{"name": "totals", "cmd": py("print(0)"), "invariants": ["CON-demo-001#I-01"]}],
                          "full": [{"name": "unit", "cmd": py("print(0)")}],
                          "live": [{"name": "live", "cmd": py("print(1)")}]})
    frozen_acc(proj, suite)
    v = run(str(S / "acceptance.py"), "validate", *P)
    check("items and build checks that name the cells, invariants and scenarios satisfy coverage",
          v.returncode == 0 and "scope coverage: 2 in-scope cells" in v.stdout, v.stdout)

    # readiness: toolchain proof, cold read, locked specs
    (a / "external_deps.json").write_text(json.dumps({"services": [], "none_reason": "the demo makes no external call"}))
    rd = run(str(S / "build_session.py"), "readiness", *P)
    check("readiness names each missing planning gate",
          rd.returncode != 0 and all(x in rd.stdout for x in ["toolchain: no proof", "cold read: slice 'all' has none",
                                                             "acceptance specs not written"]), rd.stdout)
    (proj / "tests" / "acceptance").mkdir(parents=True)
    (proj / "tests" / "acceptance" / "export.spec.ts").write_text("test('export', () => {});\n")
    tp = run(str(S / "build_session.py"), "toolchain-proof", *P)
    qf = ws / "questions.json"
    qf.write_text(json.dumps([{"q": "Where does the tx handle come from?", "where": "SPEC §2", "kind": "missing", "status": "open"}]))
    c1 = run(str(S / "cold_read.py"), "record", *P, "--slice", "all", "--questions", str(qf), "--actor", "sonnet")
    rd_open = run(str(S / "build_session.py"), "readiness", *P)
    qf.write_text(json.dumps([{"q": "Where does the tx handle come from?", "where": "SPEC §2", "kind": "missing",
                               "status": "answered", "resolution": "SPEC §5 now binds it to the command context"}]))
    c2 = run(str(S / "cold_read.py"), "record", *P, "--slice", "all", "--questions", str(qf), "--actor", "sonnet")
    rd_ok = run(str(S / "build_session.py"), "readiness", *P)
    check("a green toolchain proof, a closed cold read and locked specs turn readiness green",
          tp.returncode == 0 and c1.returncode == 0 and "1 open question" in rd_open.stdout and c2.returncode == 0
          and rd_ok.returncode == 0 and "implementation-ready" in rd_ok.stdout, tp.stdout + rd_open.stdout + rd_ok.stdout)
    set_cfg(proj, e2e_budgets={"console_errors": 0, "failed_requests": 0})
    rd_cfg = run(str(S / "build_session.py"), "readiness", *P)
    spec = a / "SPEC-demo-001.md"
    spec.write_text(spec.read_text(encoding="utf-8").replace("version: 0.1.0", "version: 0.2.0"), encoding="utf-8")
    rd_plan = run(str(S / "build_session.py"), "readiness", *P)
    check("a build.json or plan change after the proof and the cold read turns readiness red again",
          "build.json changed after the last proof" in rd_cfg.stdout and "the plan changed after slice" in rd_plan.stdout,
          rd_cfg.stdout + rd_plan.stdout)

    # context pack
    cp = run(str(S / "context_pack.py"), "build", *P, "--capability", "CAP-002")
    pack = (a / "packs" / "CAP-002.md").read_text(encoding="utf-8") if (a / "packs" / "CAP-002.md").exists() else ""
    check("a context pack holds the capability's items and only the sections that name its ids",
          cp.returncode == 0 and "AC-003" in pack and "AC-001" not in pack and "Rule for CAP-002 exports only" in pack
          and "QA-01" not in pack, cp.stdout + cp.stderr + pack[:300])

    # init_project pins the rules and scaffolds the matrix; an increment is a legal artifact
    r = run(str(S / "init_project.py"), "fresh", "--route", "overview", "--workspace", str(ws), "--owner", "tester",
            "--traits", "multi-tenant", "--knowledge-vcs", "local")
    fp = ws / "fresh" / ".aeom"
    cfgp = json.loads((fp / "project.json").read_text()) if (fp / "project.json").exists() else {}
    check("init_project pins aeom_rules, scaffolds the scope matrix and records traits and the backend baseline",
          r.returncode == 0 and cfgp.get("aeom_rules") == 11 and (fp / "scope_matrix.json").exists()
          and cfgp.get("traits") == ["multi-tenant"] and isinstance(cfgp.get("backend"), dict)
          and (not GIT or (fp / ".git").exists()), r.stdout + r.stderr)
    bl = run(str(S / "check_baseline_coverage.py"), "--project", str(ws / "fresh"), "--list")
    check("backend baseline lines are listed as proposed until the owner approves them",
          "(proposed, not enforced)" in bl.stdout and "BQ-01" in bl.stdout, bl.stdout)
    inc = a / "INC-demo-001.md"
    inc.write_text(art("INC-demo-001", "increment", "frozen", ["PO-demo-001"],
                       '## 3. Acceptance items\n```acceptance-items\n[{"id": "AC-010", "capability": "CAP-002", '
                       '"category": "functional", "title": "Export has a date column", "when": "WHEN export runs", '
                       '"then": "THE SYSTEM SHALL include the date", "steps": ["export"], "verify_by": "e2e_test", '
                       '"check": "tests/acceptance/export.spec.ts", "priority": "must", "scope_cells": ["SM-002"]}]\n```\n',
                       extra="change_class: new_wish\n"), encoding="utf-8")
    li = run(str(S / "lint_frontmatter.py"), str(inc))
    add_frozen = run(str(S / "acceptance.py"), "add-items", *P, "--from-increment", str(inc))
    acc_md = a / "acceptance" / "ACC-demo-001.md"
    acc_md.write_text(acc_md.read_text(encoding="utf-8").replace("state: frozen", "state: revise"), encoding="utf-8")
    add_open = run(str(S / "acceptance.py"), "add-items", *P, "--from-increment", str(inc))
    n_items = len(json.loads((a / "acceptance" / "acceptance.json").read_text())["items"])
    check("an increment's items fold into the suite only while the suite is open for change",
          li.returncode == 0 and add_frozen.returncode != 0 and add_open.returncode == 0 and n_items == 4,
          li.stdout + add_frozen.stderr + add_open.stdout + add_open.stderr)


def knowledge_and_tools(ws: Path) -> None:
    kd = ws / "knowledge"
    (kd / "gotchas").mkdir(parents=True)
    (kd / "gotchas" / "postgres.md").write_text(
        "# Gotchas\n\n- Lock per key before a delete-then-insert on a unique index (SPK-gymkhata-006).\n"
        "- Qualify public names inside a definer function (CON-gymkhata-001, DIS-petcare-003).\n", encoding="utf-8")
    K = ["--knowledge-dir", str(kd)]
    k = lambda *args: run(str(S / "knowledge.py"), *args, *K)  # noqa: E731
    imp = k("import-gotchas")
    base = json.loads((kd / "entries.json").read_text())
    st = {e["id"]: e["status"] for e in base["entries"]}
    check("import-gotchas makes one entry per line, with status from the number of projects behind it",
          imp.returncode == 0 and st == {"KE-0001": "observed_once", "KE-0002": "confirmed"}
          and k("import-gotchas").stdout.startswith("OK: imported 0"), imp.stdout + str(st))
    p1 = k("propose", "--claim", "Send a marker through a provider before a privacy promise", "--type", "engineering",
           "--evidence", "gymkhata:DIS-gymkhata-002", "--by", "planner", "--phase", "plan", "--domain", "external-apis")
    c1 = k("curate", "--proposal", "KP-0001", "--accept", "--actor", "knowledge-manager")
    pr1 = k("promote", "--entry", "KE-0003", "--owner", "tester", "--said", "make it a rule")
    k("propose", "--claim", "same lesson seen again", "--type", "engineering", "--evidence", "petcare:DIS-petcare-020", "--by", "qa")
    c2 = k("curate", "--proposal", "KP-0002", "--merge-into", "KE-0003", "--actor", "knowledge-manager")
    pr2 = k("promote", "--entry", "KE-0003", "--owner", "tester", "--said", "make it a rule")
    e3 = [e for e in json.loads((kd / "entries.json").read_text())["entries"] if e["id"] == "KE-0003"][0]
    check("an entry from one project cannot become a rule; evidence from a second project and the owner's words can",
          p1.returncode == 0 and "observed_once" in c1.stdout and pr1.returncode != 0 and "one project" in pr1.stderr
          and c2.returncode == 0 and pr2.returncode == 0 and e3["status"] == "rule", c1.stdout + pr1.stderr + pr2.stderr)
    pk = k("pack", "--phase", "plan", "--limit", "5", "--by", "planner")
    pk2 = k("pack", "--phase", "implement", "--domain", "postgres", "--limit", "1")
    usage = [json.loads(x) for x in (kd / "usage.jsonl").read_text().splitlines()]
    check("a pack returns only the entries for the phase, within the limit, and logs the retrieval",
          "KE-0003" in pk.stdout and "KE-0001" not in pk.stdout and pk2.stdout.count("\n- KE-") == 1
          and usage[0]["event"] == "retrieve", pk.stdout + pk2.stdout)
    ct = k("contradict", "--entry", "KE-0001", "--evidence", "demo:DIS-demo-004", "--note", "did not hold with partitioned tables", "--by", "impl")
    k("cite", "--entry", "KE-0002", "--project", "demo", "--phase", "implement", "--by", "impl")
    x1 = k("expire-check", "--today", "2027-08-01")
    x2 = k("expire-check", "--today", "2028-03-01")
    props = k("proposals").stdout
    rep = json.loads(k("report", "--json", "--since", "2020-01-01").stdout)
    check("a contradiction is flagged, and an entry not cited for two re-check cycles is proposed for expiry",
          ct.returncode == 0 and "KE-0001" in rep["contradicted"] and "expire KE-0001" in props
          and "KE-0001" in x2.stdout and "proposed" not in x1.stdout and (kd / "ENTRIES.md").exists(),
          x1.stdout + x2.stdout + props)

    if not GIT:
        print("SKIP  knowledge history and starter checks (git not found)")
        return
    proj = t.make_project(ws)
    a = proj / ".aeom"
    P = ["--project", str(proj)]
    v1 = run(str(S / "knowledge_vcs.py"), "init", *P)
    dis = a / "discoveries" / "DIS-demo-001.md"
    dis.write_text(art("DIS-demo-001", "discovery", "draft", ["PO-demo-001"], "## 2. What\n[E1] fact\n"), encoding="utf-8")
    L = json.loads((a / "ledger.json").read_text())
    L["entries"].append({"seq": len(L["entries"]) + 1, "timestamp": "2026-11-24T00:00:00+00:00", "artifact_id": "DIS-demo-001",
                         "artifact_version": "0.1.0", "from_state": None, "to_state": "draft", "trigger": "create",
                         "authority": "test", "actor": "tester", "evidence_links": []})
    (a / "ledger.json").write_text(json.dumps(L, indent=2))
    tr = run(str(S / "check_transition.py"), "--artifact", str(dis), "--trigger", "submit_for_review", "--actor", "harness", "--attest")
    log = run(str(S / "knowledge_vcs.py"), "log", *P).stdout
    check("with local knowledge history every state transition is a commit in .aeom/",
          v1.returncode == 0 and tr.returncode == 0 and "DIS-demo-001 draft -> review" in log, v1.stdout + tr.stdout + tr.stderr + log)

    (proj / ".gitignore").write_text(".aeom/\n")
    git(proj, "init", "-q")
    git(proj, "add", "-A")
    git(proj, "commit", "-q", "-m", "skeleton")
    s1 = run(str(S / "starter.py"), "snapshot", *P, "--ref", "HEAD", "--name", "py-demo", *K)
    new = ws / "newproj"
    (new / ".aeom").mkdir(parents=True)
    s2 = run(str(S / "starter.py"), "apply", "--name", "py-demo", "--to", str(new), *K)
    s3 = run(str(S / "starter.py"), "apply", "--name", "py-demo", "--to", str(new), *K)
    man = json.loads((kd / "starters" / "py-demo" / "manifest.json").read_text())
    check("a starter snapshots a commit without its .aeom folder and goes only into an empty project",
          s1.returncode == 0 and man["status"] == "raw" and (new / "full_check.py").exists()
          and not (kd / "starters" / "py-demo" / "tree" / ".aeom").exists() and s3.returncode != 0,
          s1.stdout + s1.stderr + s2.stdout + s2.stderr)


def main() -> int:
    for fn in (gate_runner, planning, knowledge_and_tools):
        ws = Path(tempfile.mkdtemp(prefix="aeom-011-"))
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
