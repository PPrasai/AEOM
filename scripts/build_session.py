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
    python build_session.py pause     --project <dir> --for <ESC-/DIS-/artifact id> --actor <who>
    python build_session.py resume    --project <dir> --actor <who> [--skip-init]
    python build_session.py delegate  --project <dir> --sprint <id> --actor <who> [--hours 6]
    python build_session.py collect   --project <dir> --sprint <id> --actor <who>
    python build_session.py toolchain-proof --project <dir>     # run init, smoke and every check on the scaffold

readiness (the precondition gate for /start-implementation, and the last step of
/start-project) requires:
  * live PO, architecture spec, specification and >=1 contract, all frozen or later;
  * a frozen acceptance suite that validates (acceptance.py);
  * a schema-valid .aeom/build.json;
  * external_deps.json whose fixtures are real captures (check_fixtures.py).
It also warns (never fails) about a binding gap: with .aeom/impact.json#ci configured (AIP-aeom-core-012), a check of
the full stage that runs e2e specs (its `covers` match impact.json#specs, or its cmd holds {specs}) without
`"ci": true`, `"select": "impact"` and {specs} in its cmd runs the whole e2e suite locally at every full gate and
toolchain proof (PetCare 2026-12-06: 3457 s). Readiness, not retrofit, is the home: impact.json is often added after a
retrofit, and readiness runs at every session start.

AIP-aeom-core-011, for a project pinned to aeom_rules >= 11, readiness also requires:
  * a valid scope matrix with the owner's current sign-off (scope_matrix.py);
  * a green toolchain proof made with the current build.json: `toolchain-proof` runs build.json#init, #smoke and
    the whole full stage on the scaffold, so a command that cannot run is found in planning, not in slice 0;
  * a cold read of every slice with no open question, made against the current plan (cold_read.py);
  * every e2e acceptance item's spec file present and under a locked path.

pause / resume: a planning step inside a build (a contract change the owner decided mid-slice). `pause` needs an
id the change answers (an escalation, a Discovery, or an artifact in the ledger) and lifts the locks and the Stop
gate, because the session is no longer active; the build is not ended, so it is not counted as a new session.
`resume` refuses while any artifact is mid-change (change_requested, revise, review or approved): planning finishes
with a freeze first. It re-runs init and smoke (the schema may have moved), and the paused time is left out of the
session's hours.

delegate / collect: a background implementer is working in the main tree. While a sprint is delegated, the Stop
gate does not block the orchestrator's turn (the tree is red mid-edit on purpose); it says which sprint it waits
for. The delegation expires after --hours (default 6) and the gate blocks again. `end` refuses while a sprint is
delegated: collect it first.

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

    if cfg is not None:
        res += impact_binding(proj, cfg)

    import check_baseline_coverage
    for r in check_baseline_coverage.coverage(proj):
        if r["level"] == "FAIL":
            fail(f"ui baseline: {r['msg']}")
        elif r["level"] == "OK":
            ok(f"ui baseline: {r['msg']}")
    for r in check_baseline_coverage.backend_coverage(proj):
        (fail if r["level"] == "FAIL" else ok)(f"backend baseline: {r['msg']}")

    import check_fixtures
    for r in check_fixtures.validate(proj, require_schemas=False):
        if r["level"] == "FAIL":
            fail(f"fixtures: {r['msg']}")
        elif r["level"] == "OK":
            ok(f"fixtures: {r['msg']}")

    if lib.rules_level(proj) >= lib.RULES_011:
        res += readiness_011(proj, cfg, ctx if (ctx and not afails) else None)
    return res


def impact_binding(proj: Path, cfg: dict) -> list[dict]:
    """WARN for a full-stage e2e check that would run the whole suite locally although CI runs it (AIP-012)."""
    import fnmatch
    import impact
    try:
        icfg = impact.load_cfg(proj)
    except SystemExit:
        return [{"level": "WARN", "msg": "impact binding: .aeom/impact.json does not validate (impact.py status)"}]
    if not icfg or not icfg.get("ci"):
        return []
    import build_gate
    spec_globs = icfg.get("specs") or []
    specs = impact.all_specs(proj, icfg)
    res, bound = [], []
    for group in build_gate.STAGE_GROUPS["full"]:
        for c in (cfg.get("checks") or {}).get(group) or []:
            covers = c.get("covers") or []
            runs_e2e = "{specs}" in c["cmd"] or any(
                fnmatch.fnmatch(f, g) for g in covers for f in [*specs, *spec_globs])
            if not runs_e2e:
                continue
            missing = [m for m, ok in (('"ci": true', c.get("ci") is True),
                                       ('"select": "impact"', c.get("select") == "impact"),
                                       ("{specs} in its cmd", "{specs}" in c["cmd"])) if not ok]
            if missing:
                res.append({"level": "WARN", "msg": (
                    f"impact binding: {group}/{c['name']} runs e2e specs but lacks {', '.join(missing)}. "
                    f"impact.json#ci is configured, so CI runs the whole suite on every push; without these the "
                    f"full gate and toolchain-proof run it all locally too (PetCare 2026-12-06: 3457 s). Fix: add "
                    f"them to the check in build.json (playbooks/implement.md §2b, AIP-aeom-core-012)")})
            else:
                bound.append(f"{group}/{c['name']}")
    if bound and not res:
        res.append({"level": "OK", "msg": f"impact binding: {', '.join(bound)} select by impact and take CI's result"})
    return res


def latest_toolchain_proof(proj: Path) -> dict | None:
    for f in reversed(sorted((proj / ".aeom" / "evidence").glob("toolchain-proof-*.json"))):
        try:
            return {**lib.load_json(f), "_file": f.name}
        except ValueError:
            continue
    return None


def readiness_011(proj: Path, cfg: dict | None, acc_ctx: dict | None) -> list[dict]:
    """The planning gates of AIP-aeom-core-011 (projects pinned to aeom_rules >= 11)."""
    import fnmatch
    import cold_read
    import scope_matrix
    res = [r for r in scope_matrix.check(proj) if r["level"] in {"FAIL", "OK"}]
    if cfg is not None:
        proof = latest_toolchain_proof(proj)
        if proof is None:
            res.append({"level": "FAIL", "msg": "toolchain: no proof that the build.json commands run — "
                                                "`build_session.py toolchain-proof --project <dir>`"})
        elif proof.get("build_json_hash") != lib.canonical_hash(cfg):
            res.append({"level": "FAIL", "msg": f"toolchain: build.json changed after the last proof "
                                                f"({proof['_file']}) — run toolchain-proof again"})
        elif proof.get("result") != "green":
            res.append({"level": "FAIL", "msg": f"toolchain: the last proof is red ({proof['_file']}): "
                                                f"{proof.get('failed')}"})
        else:
            res.append({"level": "OK", "msg": f"toolchain: init, smoke and {proof.get('checks_run', 0)} checks ran "
                                              f"green on the scaffold ({proof['_file']})"})
    res += cold_read.check(proj)
    if acc_ctx and cfg is not None:
        locked = cfg.get("locked_paths") or []
        missing, unlocked = [], []
        for it in acc_ctx["suite"]["items"]:
            if it["verify_by"] != "e2e_test":
                continue
            path = (it.get("check") or "").split("::", 1)[0].strip()
            if not (proj / cfg.get("project_root", ".") / path).is_file() and not (proj / path).is_file():
                missing.append(f"{it['id']} ({path})")
            elif not any(fnmatch.fnmatch(path, g) or fnmatch.fnmatch(path, g.rstrip("/*") + "/*") for g in locked):
                unlocked.append(f"{it['id']} ({path})")
        if missing:
            res.append({"level": "FAIL", "msg": f"acceptance specs not written: {missing[:8]}"
                                                f"{' …' if len(missing) > 8 else ''} — e2e items are locked specs "
                                                f"written during planning"})
        if unlocked:
            res.append({"level": "FAIL", "msg": f"acceptance specs outside build.json#locked_paths: {unlocked[:8]}"})
        if not missing and not unlocked:
            res.append({"level": "OK", "msg": "acceptance specs: every e2e item's spec exists under a locked path"})
    return res


def cmd_toolchain_proof(proj: Path) -> int:
    """Run the plan before calling it ready: init, smoke and the whole full stage on the scaffold."""
    cfg = lib.load_build_config(proj)
    if cfg is None:
        lib.die("no .aeom/build.json to prove")
    errs = lib.validate_against("build_config.schema.json", cfg)
    if errs or "TODO" in json.dumps(cfg):
        lib.die("build.json is not bound yet (schema errors or TODO commands): " + "; ".join(errs[:5]))
    root = proj / cfg.get("project_root", ".")
    if not root.exists():
        lib.die(f"project_root {root} does not exist — create the scaffold first (playbooks/produce.md)")
    for r in impact_binding(proj, cfg):
        if r["level"] == "WARN":
            print(f"WARN: {r['msg']}")
    t = cfg.get("timeouts_s") or {}
    steps = []
    for name, tmo in (("init", t.get("init", 300)), ("smoke", t.get("smoke", 600))):
        code, out = _sh(cfg[name], root, tmo)
        steps.append({"name": name, "cmd": cfg[name], "exit": code, "pass": code == 0,
                      "tail": "\n".join(out.splitlines()[-25:])})
        print(f"{'PASS' if code == 0 else 'FAIL'}  {name}  ({cfg[name]}; exit {code})")
    import build_gate
    rep = build_gate.run_gate(proj, "full", save=False, reuse=False, keep_going=True, source="toolchain-proof")
    for c in rep["checks"]:
        print(f"{'PASS' if c['pass'] else 'FAIL'}  {c['group']}/{c['name']}  (exit {c['exit']}, {c['duration_s']}s)")
    for p in rep["problems"]:
        print(f"PROBLEM  {p}")
    failed = [s["name"] for s in steps if not s["pass"]] + rep["failed_checks"] + rep["problems"]
    proof = {"project": proj.name, "at": lib.utc_now(), "build_json_hash": lib.canonical_hash(cfg),
             "steps": steps, "checks": rep["checks"], "checks_run": len(rep["checks"]), "failed": failed,
             "result": "green" if not failed else "red"}
    path = lib.evidence_dir(proj) / f"toolchain-proof-{lib.stamp()}.json"
    path.write_text(json.dumps(proof, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\ntoolchain proof: {proof['result'].upper()}  ({path.relative_to(proj)})")
    for c in rep["checks"]:
        if not c["pass"]:
            print(f"\n--- {c['group']}/{c['name']} output (tail) ---\n{c['tail']}")
    for s in steps:
        if not s["pass"]:
            print(f"\n--- {s['name']} output (tail) ---\n{s['tail']}")
    return 0 if not failed else 1


def _sh(cmd: str, cwd: Path, timeout: int) -> tuple[int, str]:
    try:
        p = subprocess.run(lib.shell_cmd(cmd), shell=True, cwd=str(cwd), capture_output=True, text=True,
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
    for r in res:
        if r["level"] == "WARN":
            print(f"WARN: {r['msg']}")
    prev = lib.load_json(session_path(proj)) if session_path(proj).exists() else {}
    sess = {"active": True, "started": lib.utc_now(), "actor": actor, "model": model,
            "stop_blocks": 0, "session_count": int(prev.get("session_count", 0)) + 1}
    session_path(proj).write_text(json.dumps(sess, indent=2), encoding="utf-8")
    # A new build forgets the last one's owner: the hook binds the session that ran this command right after it
    # (PostToolUse). An owner left from an older session must not make the session driving the build a bystander.
    (proj / ".aeom" / "build_owner.json").unlink(missing_ok=True)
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

    import defects
    opened = defects.open_defects(proj)
    if opened:
        print("\n== open defects")
        for d in opened:
            print(f"   {d['id']} [{d['severity']}] {d.get('capability') or '-'} {d['title']}")
        if any(d["severity"] == "blocker" for d in opened):
            print("FIRST TASK: an open BLOCKER stops the build. Resolve it with the owner before anything else.")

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


MID_CHANGE = {"change_requested", "revise", "review", "approved"}


def _load(proj: Path) -> dict:
    sp = session_path(proj)
    return lib.load_json(sp) if sp.exists() else {}


def _save(proj: Path, sess: dict) -> None:
    session_path(proj).write_text(json.dumps(sess, indent=2), encoding="utf-8")


def _progress(proj: Path, title: str, body: str) -> None:
    prog = proj / ".aeom" / "progress.md"
    head = "" if prog.exists() else "# Build progress log\n\nAppended by build_session.py end. Newest last.\n"
    with prog.open("a", encoding="utf-8") as f:
        f.write(f"{head}\n## {lib.utc_now()} — {title}\n\n{body.strip()}\n")


def _known_id(proj: Path, ref: str) -> bool:
    if any(e.get("id") == ref for e in lib.read_jsonl(proj / ".aeom" / "escalations.jsonl")):
        return True
    ids = {e.get("artifact_id") for e in lib.project_ledger(proj)["entries"]}
    return ref in ids or any(ref in (i or "") for i in ids)


def cmd_pause(proj: Path, ref: str, actor: str) -> int:
    sess = _load(proj)
    if not sess.get("active"):
        lib.die("no active build session to pause")
    if sess.get("delegated"):
        lib.die(f"sprint {sess['delegated']['sprint']} is delegated: collect it before a planning pause")
    if not _known_id(proj, ref):
        lib.die(f"--for {ref}: name the escalation, Discovery or artifact this planning step answers")
    sess.update(active=False, paused={"for": ref, "at": lib.utc_now(), "actor": actor})
    _save(proj, sess)
    _progress(proj, f"session #{sess.get('session_count', '?')} paused for planning ({actor})",
              f"Planning step for {ref}. Locks and the Stop gate are lifted until `build_session.py resume`.")
    print(f"OK: build session #{sess.get('session_count')} paused for {ref}. Locks are lifted; finish the planning "
          f"step with a freeze, then `build_session.py resume`.")
    return 0


def cmd_resume(proj: Path, actor: str, skip_init: bool) -> int:
    import datetime
    sess = _load(proj)
    if not sess.get("paused"):
        lib.die("the build session is not paused")
    states = lib.latest_states(lib.project_ledger(proj)["entries"])
    mid = sorted(a for a, st in states.items() if st in MID_CHANGE)
    if mid:
        lib.die(f"still mid-change: {', '.join(mid)}. Planning finishes with a freeze before the build resumes.")
    p = sess.pop("paused")
    secs = (datetime.datetime.fromisoformat(lib.utc_now()) - datetime.datetime.fromisoformat(p["at"])).total_seconds()
    sess["paused_s"] = round(float(sess.get("paused_s", 0)) + secs)
    sess.setdefault("pauses", []).append({**p, "resumed": lib.utc_now(), "by": actor})
    sess["active"] = True
    _save(proj, sess)
    (proj / ".aeom" / "build_owner.json").unlink(missing_ok=True)
    _progress(proj, f"session #{sess.get('session_count', '?')} resumed ({actor})",
              f"Planning step for {p['for']} done ({round(secs / 60)} min); the build continues.")
    print(f"OK: build session #{sess.get('session_count')} active again after the pause for {p['for']}")
    if not skip_init:
        cfg = lib.load_build_config(proj)
        root = proj / cfg.get("project_root", ".")
        code, out = _sh(cfg["init"], root, 300)
        print(f"\n== init ({cfg['init']}): exit {code}\n" + "\n".join(out.splitlines()[-20:]))
        code, out = _sh(cfg["smoke"], root, 600)
        print(f"\n== smoke ({cfg['smoke']}): exit {code}\n" + "\n".join(out.splitlines()[-30:]))
        if code != 0:
            print("\nFIRST TASK: the tree is broken after the planning step. Fix the smoke failure first.")
    return 0


def cmd_delegate(proj: Path, sprint: str, actor: str, hours: float) -> int:
    sess = _load(proj)
    if not sess.get("active"):
        lib.die("no active build session")
    if sess.get("delegated"):
        lib.die(f"sprint {sess['delegated']['sprint']} is already delegated: collect it first")
    sess["delegated"] = {"sprint": sprint, "at": lib.utc_now(), "actor": actor, "hours": hours}
    _save(proj, sess)
    print(f"OK: sprint {sprint} delegated for up to {hours} h. The Stop gate waits for it; "
          f"`build_session.py collect --sprint {sprint}` when the implementer returns.")
    return 0


def cmd_collect(proj: Path, sprint: str, actor: str) -> int:
    sess = _load(proj)
    d = sess.get("delegated")
    if not d or d.get("sprint") != sprint:
        lib.die(f"sprint {sprint} is not delegated")
    sess.pop("delegated")
    sess.setdefault("delegations", []).append({**d, "collected": lib.utc_now(), "by": actor})
    _save(proj, sess)
    print(f"OK: sprint {sprint} collected. The Stop gate applies again: the tree must be green to finish a turn.")
    return 0


def cmd_end(proj: Path, note: str, red_ack: str | None) -> int:
    sp = session_path(proj)
    sess = lib.load_json(sp) if sp.exists() else {}
    if sess.get("delegated"):
        lib.die(f"sprint {sess['delegated']['sprint']} is delegated: `build_session.py collect` it before ending")
    if sess.get("paused"):
        lib.die(f"the session is paused for {sess['paused']['for']}: `build_session.py resume` before ending")
    # Ending a session is not a way around the Stop gate: run it, and require an explicit
    # acknowledgement (a Discovery id or escalation note) to end on red.
    cfg = lib.load_build_config(proj) or {}
    import build_gate
    rep = build_gate.run_gate(proj, cfg.get("stop_stage", "fast"), save=True, source="session-end")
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
    try:                                        # AIP-011: build hours per accepted item need the session lengths
        import datetime
        hours = round(((datetime.datetime.fromisoformat(sess["ended"])
                        - datetime.datetime.fromisoformat(sess["started"])).total_seconds()
                       - float(sess.get("paused_s", 0))) / 3600, 2)
        lib.append_jsonl(lib.evidence_dir(proj) / "sessions.jsonl", {
            "session": sess.get("session_count"), "started": sess["started"], "ended": sess["ended"],
            "hours": hours, "actor": sess.get("actor"), "model": sess.get("model"), "gate": rep["result"]})
    except Exception:  # noqa: BLE001
        pass
    prog = proj / ".aeom" / "progress.md"
    head = "" if prog.exists() else "# Build progress log\n\nAppended by build_session.py end. Newest last.\n"
    with prog.open("a", encoding="utf-8") as f:
        f.write(f"{head}\n## {sess['ended']} — session #{sess.get('session_count', '?')} "
                f"({sess.get('actor', '?')})\n\n{note.strip()}\n")
    print(f"OK: session closed; progress note appended to {prog.relative_to(proj)}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["readiness", "start", "end", "status", "toolchain-proof", "pause", "resume",
                                        "delegate", "collect"])
    ap.add_argument("--for", dest="for_id", help="pause: the escalation, Discovery or artifact the step answers")
    ap.add_argument("--sprint", help="delegate, collect: the sprint the background implementer works on")
    ap.add_argument("--hours", type=float, default=6.0, help="delegate: when the Stop gate blocks again")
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
    if a.command == "toolchain-proof":
        return cmd_toolchain_proof(proj)
    if a.command == "start":
        return cmd_start(proj, a.actor, a.model, a.skip_init)
    if a.command == "pause":
        if not a.for_id:
            lib.die("pause needs --for <ESC-/DIS-/artifact id>")
        return cmd_pause(proj, a.for_id, a.actor)
    if a.command == "resume":
        return cmd_resume(proj, a.actor, a.skip_init)
    if a.command in ("delegate", "collect"):
        if not a.sprint:
            lib.die(f"{a.command} needs --sprint <id>")
        return (cmd_delegate(proj, a.sprint, a.actor, a.hours) if a.command == "delegate"
                else cmd_collect(proj, a.sprint, a.actor))
    if a.command == "end":
        if not a.note:
            lib.die("end needs --note: what was done, what is next, anything broken")
        return cmd_end(proj, a.note, a.red_ack)
    sp = session_path(proj)
    print(sp.read_text(encoding="utf-8") if sp.exists() else "no build session recorded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
