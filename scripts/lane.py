#!/usr/bin/env python3
"""lane — verify a commit in the background while the implementer moves on (AIP-aeom-core-011). OFF by default.

    python lane.py run    --project <dir> [--sha <commit>]     # default: HEAD
    python lane.py status --project <dir>

A lane checks out one commit in its own git worktree (.aeom/lanes/<sha>), runs build.json#lanes.init there (its
own database, ports and fakes: the lane never shares the dev database), runs the whole full stage on that
commit, runs build.json#lanes.teardown, and removes the worktree. The result is saved as
.aeom/evidence/lane-<sha>-<UTC>.json, and every green check enters the gate's result cache, so a later
`build_gate.py --stage capability` on the same commit reuses it; after the implementer has moved on,
`build_gate.py --stage capability --capability <CAP> --lane-evidence <file>` closes the capability on the lane's
result. A capability closes only when its lane is green: verification still holds, only the waiting moves.

One lane at a time: a second `run` while one is active is queued (.aeom/lanes/queue.json) and reported; run it
when the first finishes. Lanes are off until build.json#lanes.enabled is true: one trial run should show the
machine carries a lane beside the implementer before they are relied on.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib


def _sh(cmd: str, cwd: Path, env: dict, timeout: int = 1800) -> tuple[int, str]:
    try:
        p = subprocess.run(lib.shell_cmd(cmd), shell=True, cwd=str(cwd), capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace", env={**os.environ, **env})
        return p.returncode, ((p.stdout or "") + (p.stderr or "")).strip()
    except subprocess.TimeoutExpired:
        return 124, f"TIMEOUT after {timeout}s"
    except Exception as e:  # noqa: BLE001
        return 127, str(e)


def cmd_run(proj: Path, sha_arg: str | None) -> int:
    cfg = lib.load_build_config(proj)
    if cfg is None:
        lib.die("no .aeom/build.json")
    lanes = cfg.get("lanes") or {}
    if not lanes.get("enabled"):
        lib.die("lanes are off: set build.json#lanes.enabled to true after one trial run (a governed change)")
    top = lib.git(proj, "rev-parse", "--show-toplevel")
    sha = lib.git(proj, "rev-parse", sha_arg or "HEAD")
    if not top or not sha:
        lib.die("the project is not in a git repository, or the commit is unknown")
    top_p, sha = Path(top.strip()), sha.strip()
    lanes_dir = proj / ".aeom" / "lanes"
    lanes_dir.mkdir(parents=True, exist_ok=True)
    lock, queue = lanes_dir / "LOCK", lanes_dir / "queue.json"
    try:
        fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, json.dumps({"sha": sha, "pid": os.getpid(), "at": lib.utc_now()}).encode())
        os.close(fd)
    except FileExistsError:
        q = lib.load_json(queue) if queue.exists() else []
        if sha not in q:
            q.append(sha)
            lib.write_json_atomic(queue, q)
        print(f"QUEUED: a lane is already running ({lock.read_text(encoding='utf-8')[:120]}). "
              f"{sha[:12]} waits; run it when that lane finishes.")
        return 2
    wt = lanes_dir / sha[:12]
    rep: dict = {}
    try:
        if wt.exists():
            lib.git(top_p, "worktree", "remove", "--force", str(wt))
        if lib.git(top_p, "worktree", "add", "--detach", str(wt), sha, timeout=600) is None:
            lib.die(f"could not create a worktree for {sha[:12]}")
        root = wt / proj.resolve().relative_to(top_p.resolve())
        env = {"AEOM_LANE_DIR": str(root), "AEOM_LANE_SHA": sha}
        init = {"exit": 0, "tail": ""}
        if lanes.get("init"):
            code, out = _sh(lanes["init"], root / cfg.get("project_root", "."), env)
            init = {"exit": code, "tail": "\n".join(out.splitlines()[-30:])}
        import build_gate
        if init["exit"] == 0:
            rep = build_gate.run_gate(proj, "full", save=False, source="lane", root=root, env=env, lane_sha=sha)
        else:
            rep = {"project": proj.name, "stage": "full", "lane_sha": sha, "checks": [], "problems":
                   [f"lane init failed (exit {init['exit']})"], "warnings": [], "result": "red", "init_tail": init["tail"]}
        if lanes.get("teardown"):
            _sh(lanes["teardown"], root / cfg.get("project_root", "."), env, 600)
        path = lib.evidence_dir(proj) / f"lane-{sha[:12]}-{lib.stamp()}.json"
        path.write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"lane {sha[:12]}: {rep['result'].upper()}  ({path.relative_to(proj)})")
        for c in rep.get("checks", []):
            print(f"  {'REUSE' if c.get('reused') else ('PASS' if c['pass'] else 'FAIL')}  {c['group']}/{c['name']}")
        for p in rep.get("problems", []):
            print(f"  PROBLEM  {p}")
        if rep["result"] != "green":
            print("RED: these failures go to the top of the implementer's queue, ahead of any new capability.")
    finally:
        lib.git(top_p, "worktree", "remove", "--force", str(wt))
        try:
            lock.unlink()
        except OSError:
            pass
    q = [x for x in (lib.load_json(queue) if queue.exists() else []) if x != sha]
    lib.write_json_atomic(queue, q)
    if q:
        print(f"NEXT: {len(q)} commit(s) queued; run `lane.py run --project <dir> --sha {q[0][:12]}`")
    return 0 if rep.get("result") == "green" else 1


def cmd_status(proj: Path) -> int:
    lanes_dir = proj / ".aeom" / "lanes"
    lock, queue = lanes_dir / "LOCK", lanes_dir / "queue.json"
    print(f"running: {lock.read_text(encoding='utf-8') if lock.exists() else 'none'}")
    print(f"queued:  {lib.load_json(queue) if queue.exists() else []}")
    for f in sorted((proj / ".aeom" / "evidence").glob("lane-*.json"))[-10:]:
        try:
            r = lib.load_json(f)
            print(f"  {f.name}: {r.get('result')}")
        except ValueError:
            pass
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["run", "status"])
    ap.add_argument("--project", required=True)
    ap.add_argument("--sha")
    a = ap.parse_args()
    proj = Path(a.project).resolve()
    if not (proj / ".aeom" / "project.json").exists():
        lib.die(f"{proj} is not an AEOM project")
    return cmd_run(proj, a.sha) if a.command == "run" else cmd_status(proj)


if __name__ == "__main__":
    sys.exit(main())
