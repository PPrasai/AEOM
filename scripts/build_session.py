#!/usr/bin/env python3
"""build_session — implementation readiness, and the start/end ritual of every build session.

Implements AIP-aeom-core-007 (session routine adapted from Anthropic's long-running
harness: orient from files, start the app, smoke-test before new work, leave a
progress note and a clean tree at the end).

Usage:
    python build_session.py readiness --project <dir> [--json]   # implementation-ready? (exit 0/1)
    python build_session.py start     --project <dir> --actor <who> [--model <name>] [--skip-init]
    python build_session.py end       --project <dir> --note "<what was done / what is next>"
                                      [--red-ack "<DIS id / escalation>"]   # required if the gate is red
    python build_session.py status    --project <dir>

readiness (the precondition gate for /start-implementation, and the last step of
/start-project) requires:
  * live PO, architecture spec, specification and >=1 contract, all frozen or later;
  * a frozen acceptance suite that validates (acceptance.py);
  * a schema-valid .aeom/build.json;
  * external_deps.json whose fixtures are real captures (check_fixtures.py).

start refuses unless readiness is green, then marks the session active (the hooks
enforce locks and the Stop gate only while a session is active), runs build.json#init
and #smoke, and prints the orientation: progress tail, recent commits, acceptance
status and the next capability to build.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib

REQUIRED_TYPES = ["product_overview", "architecture_spec", "specification", "contract"]
DEAD = {"superseded", "rejected"}


def session_path(proj: Path) -> Path:
    return proj / ".aeom" / "build_session.json"


def readiness(proj: Path) -> list[dict]:
    res: list[dict] = []

    def fail(m): res.append({"level": "FAIL", "msg": m})
    def ok(m): res.append({"level": "OK", "msg": m})

    states = lib.latest_states(lib.project_ledger(proj)["entries"])
    for t in REQUIRED_TYPES:
        live = [(p, fm) for p, fm in lib.artifacts_by_type(proj, t) if fm.get("state") not in DEAD]
        if not live:
            fail(f"no live {t} artifact")
            continue
        for p, fm in live:
            st = states.get(fm["artifact_id"], fm.get("state"))
            if st not in lib.SETTLED:
                fail(f"{fm['artifact_id']} ({t}) is '{st}', not frozen+ (Knowledge Before Code)")
        if all(states.get(fm["artifact_id"], fm.get("state")) in lib.SETTLED for _, fm in live):
            ok(f"{t}: {', '.join(fm['artifact_id'] for _, fm in live)} settled")

    paused = [fm["artifact_id"] for _, fm in lib.artifacts_by_type(proj, "discovery")
              if fm.get("implementation_paused") is True
              and states.get(fm["artifact_id"]) not in {"frozen", "rejected", "superseded"}]
    if paused:
        fail(f"blocking discoveries still open: {paused}")

    import acceptance
    ares, ctx = acceptance.validate(proj)
    afails = [r for r in ares if r["level"] == "FAIL"]
    for r in afails:
        fail(f"acceptance: {r['msg']}")
    if ctx and not afails:
        if ctx["acc"]["state"] not in lib.SETTLED:
            fail(f"acceptance suite {ctx['acc']['artifact_id']} is '{ctx['acc']['state']}' — freeze it first")
        else:
            ok(f"acceptance suite {ctx['acc']['artifact_id']} frozen, {len(ctx['suite']['items'])} items")

    cfg = lib.load_build_config(proj)
    if cfg is None:
        fail("no .aeom/build.json (toolchain binding) — produce it with SPECIFICATION §5")
    else:
        errs = lib.validate_against("build_config.schema.json", cfg)
        for e in errs:
            fail(f"build.json: {e}")
        if "TODO" in json.dumps(cfg):
            fail("build.json still contains TODO commands — bind every command before building")
        elif not errs:
            ok("build.json valid")

    import check_baseline_coverage
    for r in check_baseline_coverage.coverage(proj):
        if r["level"] == "FAIL":
            fail(f"ui baseline: {r['msg']}")
        elif r["level"] == "OK":
            ok(f"ui baseline: {r['msg']}")

    import check_fixtures
    for r in check_fixtures.validate(proj, require_schemas=False):
        if r["level"] == "FAIL":
            fail(f"fixtures: {r['msg']}")
        elif r["level"] == "OK":
            ok(f"fixtures: {r['msg']}")
    return res


def _sh(cmd: str, cwd: Path, timeout: int) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, shell=True, cwd=str(cwd), capture_output=True, text=True,
                           timeout=timeout, encoding="utf-8", errors="replace")
        return p.returncode, ((p.stdout or "") + (p.stderr or "")).strip()
    except subprocess.TimeoutExpired:
        return 124, f"TIMEOUT after {timeout}s (init must background long-running servers)"
    except Exception as e:  # noqa: BLE001
        return 127, str(e)


def cmd_start(proj: Path, actor: str, model: str | None, skip_init: bool) -> int:
    res = readiness(proj)
    fails = [r for r in res if r["level"] == "FAIL"]
    if fails:
        for r in fails:
            print(f"FAIL: {r['msg']}")
        lib.die("not implementation-ready — refusing to start a build session")
    prev = lib.load_json(session_path(proj)) if session_path(proj).exists() else {}
    sess = {"active": True, "started": lib.utc_now(), "actor": actor, "model": model,
            "stop_blocks": 0, "session_count": int(prev.get("session_count", 0)) + 1}
    session_path(proj).write_text(json.dumps(sess, indent=2), encoding="utf-8")
    print(f"OK: build session #{sess['session_count']} active for {proj.name} (actor {actor})")

    cfg = lib.load_build_config(proj)
    root = proj / cfg.get("project_root", ".")
    if not skip_init:
        code, out = _sh(cfg["init"], root, 300)
        print(f"\n== init ({cfg['init']}): exit {code}\n" + "\n".join(out.splitlines()[-20:]))
        code, out = _sh(cfg["smoke"], root, 600)
        print(f"\n== smoke ({cfg['smoke']}): exit {code}\n" + "\n".join(out.splitlines()[-30:]))
        if code != 0:
            print("\nFIRST TASK: the tree is broken before any new work. Fix the smoke failure "
                  "(or log a Discovery) before starting a capability.")

    prog = proj / ".aeom" / "progress.md"
    if prog.exists():
        print("\n== progress (tail)\n" + "\n".join(prog.read_text(encoding="utf-8").splitlines()[-30:]))
    code, out = _sh("git log --oneline -10", root, 30)
    if code == 0:
        print("\n== recent commits\n" + out)

    import acceptance
    _, ctx = acceptance.validate(proj)
    if ctx:
        s = acceptance.summarize(ctx["suite"], None, False)
        print(f"\n== acceptance: {s['must_passing']}/{s['must_total']} must items passing")
        order: list[str] = []
        for it in ctx["suite"]["items"]:
            if it["capability"] not in order:
                order.append(it["capability"])
        for cap in order:
            cs = acceptance.summarize(ctx["suite"], cap, False)
            if not cs["green"]:
                print(f"   next capability (first not green, suite order): {cap} "
                      f"({cs['must_passing']}/{cs['must_total']})")
                break
    print("\nRules for this session: one capability at a time; locked paths are read-only; "
          "the Stop gate must be green to finish; missing knowledge -> Discovery. "
          "See aeom/playbooks/implement.md.")
    return 0


def cmd_end(proj: Path, note: str, red_ack: str | None) -> int:
    sp = session_path(proj)
    sess = lib.load_json(sp) if sp.exists() else {}
    # Ending a session is not a way around the Stop gate: run it, and require an explicit
    # acknowledgement (a Discovery id or escalation note) to end on red.
    cfg = lib.load_build_config(proj) or {}
    import build_gate
    rep = build_gate.run_gate(proj, cfg.get("stop_stage", "full"), save=True)
    if rep["result"] != "green":
        print(build_gate.render(rep))
        if not red_ack:
            lib.die("the build gate is RED. Fix it, or end with --red-ack '<DIS id or escalation reason>' "
                    "so the next session and the owner see why the tree was left red.")
        note = (f"**ENDED RED** — gate {rep['stage']} red ({rep.get('evidence_path')}); "
                f"acknowledged: {red_ack}\n\n{note}")
    else:
        note = f"Gate {rep['stage']} green ({rep.get('evidence_path')}).\n\n{note}"
    sess["active"] = False
    sess["ended"] = lib.utc_now()
    sp.write_text(json.dumps(sess, indent=2), encoding="utf-8")
    prog = proj / ".aeom" / "progress.md"
    head = "" if prog.exists() else "# Build progress log\n\nAppended by build_session.py end. Newest last.\n"
    with prog.open("a", encoding="utf-8") as f:
        f.write(f"{head}\n## {sess['ended']} — session #{sess.get('session_count', '?')} "
                f"({sess.get('actor', '?')})\n\n{note.strip()}\n")
    print(f"OK: session closed; progress note appended to {prog.relative_to(proj)}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["readiness", "start", "end", "status"])
    ap.add_argument("--project", required=True)
    ap.add_argument("--actor", default="harness")
    ap.add_argument("--model")
    ap.add_argument("--note")
    ap.add_argument("--skip-init", action="store_true")
    ap.add_argument("--red-ack", help="end a session on a red gate, citing a Discovery id or escalation")
    ap.add_argument("--json", dest="as_json", action="store_true")
    a = ap.parse_args()
    proj = Path(a.project).resolve()
    if not (proj / ".aeom" / "project.json").exists():
        lib.die(f"{proj} is not an AEOM project")
    if a.command == "readiness":
        res = readiness(proj)
        code = lib.report(res, a.as_json)
        if code == 0 and not a.as_json:
            print("This project is implementation-ready.")
        return code
    if a.command == "start":
        return cmd_start(proj, a.actor, a.model, a.skip_init)
    if a.command == "end":
        if not a.note:
            lib.die("end needs --note: what was done, what is next, anything broken")
        return cmd_end(proj, a.note, a.red_ack)
    sp = session_path(proj)
    print(sp.read_text(encoding="utf-8") if sp.exists() else "no build session recorded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
