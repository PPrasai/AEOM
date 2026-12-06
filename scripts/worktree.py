#!/usr/bin/env python3
"""Sprint worktrees for parallel implementers (build.json#parallel_sprints; 2026-12-06 trial).

Each implementer works in its own git worktree on its own branch, so one implementer's half-done work never turns
another's checks red, and the orchestrator merges finished sprints into the build branch.

    python worktree.py open  --project <dir> --sprint <id> [--owns "glob,glob"] [--base <ref>]
    python worktree.py env   --project <dir> --sprint <id> [--shell bash|powershell]
    python worktree.py list  --project <dir>
    python worktree.py close --project <dir> --sprint <id> [--discard]

open
  - needs build.json#parallel_sprints, and a free slot (build.json#worktrees.max, default 2);
  - refuses files another open sprint owns (--owns, globs relative to the project);
  - creates branch sprint/<id> from --base (default HEAD) and its worktree in build.json#worktrees.dir
    (default <workspace>/.aeom-worktrees/<project>/<id>, outside every project, so no tool of the main tree sees
    it);
  - writes .aeom-worktree.json at the worktree root: the project, the sprint, the slot, the files it owns, its
    environment. The hooks read it: in a worktree they apply the project's rules (locked paths, owned files,
    post-edit checks run in the worktree), although a worktree has no .aeom/ of its own;
  - runs build.json#worktrees.init in the worktree with the slot's environment (build.json#worktrees.env, where
    "{slot}" is 1, 2, …: separate ports and test databases per slot).
close
  - refuses a worktree with uncommitted changes, or a branch the build branch has not merged, unless --discard;
  - runs build.json#worktrees.teardown, removes the worktree, and deletes a merged branch.
The registry .aeom/worktrees.json is written only by this script.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib  # noqa: E402

WORKSPACE = Path(__file__).resolve().parent.parent.parent
SPRINT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,40}$")


def registry_path(proj: Path) -> Path:
    return proj / ".aeom" / "worktrees.json"


def registry(proj: Path) -> dict:
    p = registry_path(proj)
    return lib.load_json(p) if p.exists() else {"open": {}}


def wcfg(cfg: dict) -> dict:
    return cfg.get("worktrees") or {}


def literal(glob: str) -> str:
    return re.split(r"[*?\[]", glob.replace("\\", "/"))[0]


def overlaps(a: list[str], b: list[str]) -> list[tuple[str, str]]:
    """Pairs of globs that can name the same file: one's literal prefix starts the other's."""
    out = []
    for x in a:
        for y in b:
            lx, ly = literal(x), literal(y)
            if lx.startswith(ly) or ly.startswith(lx):
                out.append((x, y))
    return out


def slot_env(cfg: dict, slot: int) -> dict[str, str]:
    return {k: str(v).replace("{slot}", str(slot)) for k, v in (wcfg(cfg).get("env") or {}).items()}


def sh(cmd: str, cwd: Path, env: dict | None = None, timeout: int = 1800) -> tuple[int, str]:
    try:
        p = subprocess.run(lib.shell_cmd(cmd), shell=True, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, env={**os.environ, **(env or {})})
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout}s"


def wt_dir(proj: Path, cfg: dict, sprint: str) -> Path:
    d = wcfg(cfg).get("dir")
    base = (proj / d).resolve() if d else WORKSPACE / ".aeom-worktrees" / proj.name
    return base / sprint


def cmd_open(proj: Path, cfg: dict, sprint: str, owns: list[str], base: str) -> int:
    if not cfg.get("parallel_sprints"):
        lib.die("parallel sprints are off: build.json#parallel_sprints is false (the owner turns it on)")
    if not SPRINT_RE.match(sprint):
        lib.die(f"--sprint {sprint!r}: use letters, digits, '.', '_' or '-'")
    with lib.file_lock(registry_path(proj)):
        reg = registry(proj)
        if sprint in reg["open"]:
            lib.die(f"sprint {sprint} already has a worktree: {reg['open'][sprint]['path']}")
        mx = int(wcfg(cfg).get("max", 2))
        used = {w["slot"] for w in reg["open"].values()}
        free = [s for s in range(1, mx + 1) if s not in used]
        if not free:
            lib.die(f"all {mx} worktree slots are in use ({', '.join(reg['open'])}): close one first")
        for other, w in reg["open"].items():
            clash = overlaps(owns, w.get("owns", []))
            if clash:
                lib.die(f"sprint {other} owns {clash[0][1]}, which overlaps {clash[0][0]}: give each file one owner")
        sha = lib.git(proj, "rev-parse", "--verify", f"{base}^{{commit}}")
        if not sha:
            lib.die(f"--base {base} is not a commit")
        sha = sha.strip()
        path = wt_dir(proj, cfg, sprint)
        if path.exists():
            lib.die(f"{path} exists: remove it, or close the sprint that left it")
        path.parent.mkdir(parents=True, exist_ok=True)
        branch = f"sprint/{sprint}"
        r = subprocess.run(["git", "-C", str(proj), "worktree", "add", "-q", "-b", branch, str(path), sha],
                           capture_output=True, text=True)
        if r.returncode != 0:
            lib.die(f"git worktree add failed: {r.stderr.strip()}")
        slot = free[0]
        env = slot_env(cfg, slot)
        marker = {"project": str(proj), "sprint": sprint, "slot": slot, "owns": owns, "env": env,
                  "branch": branch, "base": sha, "opened": lib.utc_now()}
        (path / lib.WORKTREE_MARKER).write_text(json.dumps(marker, indent=2) + "\n", encoding="utf-8")
        common = lib.git(proj, "rev-parse", "--git-common-dir")
        if common:
            cdir = Path(common.strip())
            if not cdir.is_absolute():
                cdir = proj / cdir
            ex = cdir / "info" / "exclude"
            ex.parent.mkdir(parents=True, exist_ok=True)
            have = ex.read_text(encoding="utf-8") if ex.exists() else ""
            if lib.WORKTREE_MARKER not in have.split():
                ex.write_text(have + ("" if have.endswith("\n") or not have else "\n") + lib.WORKTREE_MARKER + "\n",
                              encoding="utf-8")
        reg["open"][sprint] = {"path": str(path), "slot": slot, "owns": owns, "branch": branch, "base": sha,
                               "opened": marker["opened"]}
        lib.write_json_atomic(registry_path(proj), reg)
    print(f"OK: sprint {sprint} -> {path} (branch {branch}, slot {slot}, from {sha[:12]})")
    init = wcfg(cfg).get("init")
    if init:
        code, out = sh(init, path / cfg.get("project_root", "."), env)
        print(f"== init ({init}): exit {code}\n" + "\n".join(out.strip().splitlines()[-15:]))
        if code != 0:
            print("FIRST TASK: the worktree's init failed; fix it before the sprint starts")
    print("environment for every command in this worktree:")
    print(render_env(env, "bash"))
    return 0


def render_env(env: dict, shell: str) -> str:
    if not env:
        return "  (none: build.json#worktrees.env is empty)"
    if shell == "powershell":
        return "\n".join(f"$env:{k} = '{v}'" for k, v in env.items())
    import shlex
    return "export " + " ".join(f"{k}={shlex.quote(v)}" for k, v in env.items())


def cmd_close(proj: Path, cfg: dict, sprint: str, discard: bool) -> int:
    with lib.file_lock(registry_path(proj)):
        reg = registry(proj)
        w = reg["open"].get(sprint)
        if not w:
            lib.die(f"no open worktree for sprint {sprint}")
        path = Path(w["path"])
        if path.exists() and not discard:
            st = lib.git(path, "status", "--porcelain")
            dirty = [ln for ln in (st or "").splitlines() if ln.strip() and lib.WORKTREE_MARKER not in ln]
            if dirty:
                lib.die(f"{path} has uncommitted changes ({len(dirty)} files): commit them, or --discard")
            tip = lib.git(proj, "rev-parse", w["branch"])
            merged = tip and subprocess.run(["git", "-C", str(proj), "merge-base", "--is-ancestor", tip.strip(),
                                             "HEAD"], capture_output=True).returncode == 0
            if not merged:
                lib.die(f"{w['branch']} is not merged into the build branch (HEAD of {proj.name}): merge it, "
                        f"or --discard")
        td = wcfg(cfg).get("teardown")
        if td and path.exists():
            code, out = sh(td, path / cfg.get("project_root", "."), slot_env(cfg, w["slot"]), 600)
            print(f"== teardown: exit {code}")
        r = subprocess.run(["git", "-C", str(proj), "worktree", "remove", "--force", str(path)],
                           capture_output=True, text=True)
        if r.returncode != 0 and path.exists():
            lib.die(f"git worktree remove failed: {r.stderr.strip()}")
        subprocess.run(["git", "-C", str(proj), "worktree", "prune"], capture_output=True)
        subprocess.run(["git", "-C", str(proj), "branch", "-D" if discard else "-d", w["branch"]],
                       capture_output=True)
        del reg["open"][sprint]
        lib.write_json_atomic(registry_path(proj), reg)
    print(f"OK: sprint {sprint} closed{' (discarded)' if discard else ''}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["open", "env", "list", "close"])
    ap.add_argument("--project", required=True)
    ap.add_argument("--sprint")
    ap.add_argument("--owns", default="")
    ap.add_argument("--base", default="HEAD")
    ap.add_argument("--shell", choices=["bash", "powershell"], default="bash")
    ap.add_argument("--discard", action="store_true")
    a = ap.parse_args()
    proj = Path(a.project).resolve()
    cfg = lib.load_build_config(proj)
    if cfg is None:
        lib.die(f"{proj} has no .aeom/build.json")
    if a.command in {"open", "env", "close"} and not a.sprint:
        lib.die(f"{a.command} needs --sprint")
    if a.command == "open":
        return cmd_open(proj, cfg, a.sprint, [g.strip() for g in a.owns.split(",") if g.strip()], a.base)
    if a.command == "close":
        return cmd_close(proj, cfg, a.sprint, a.discard)
    reg = registry(proj)
    if a.command == "env":
        w = reg["open"].get(a.sprint) or lib.die(f"no open worktree for sprint {a.sprint}")
        print(render_env(slot_env(cfg, w["slot"]), a.shell))
        return 0
    if not reg["open"]:
        print("no open sprint worktrees")
    for s, w in reg["open"].items():
        ahead = lib.git(proj, "rev-list", "--count", f"{w['base']}..{w['branch']}")
        print(f"{s}: slot {w['slot']}, {w['branch']} (+{(ahead or '?').strip()} commits), owns {w['owns'] or '-'}, "
              f"{w['path']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
