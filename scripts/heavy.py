#!/usr/bin/env python3
"""One heavy run at a time on this machine (parallel implementers, 2026-12-06).

A heavy run is one that starts servers or browsers or builds images: e2e, a docker build, a full gate. Two at
once have nearly run the PC out of memory (GymKhata and PetCare, 2026-12-05). The lock is workspace-wide, so it
holds across projects and across agents:

    python heavy.py run [--label e2e] [--project <dir>] [--wait-max 3600] -- <command …>
    python heavy.py status

`run` waits for the lock, runs the command, and frees the lock when the command ends, whatever its exit code.
It exits with the command's exit code. A run inside a run (a gate run by `heavy.py run` whose checks take the
lock again) does not wait for itself: the lock is held for the whole process tree (AEOM_HEAVY_HELD).

A lock whose holder process is gone is taken over. build_gate.py takes the same lock around the checks that
build.json#heavy.groups names, and the hook denies a command that matches build.json#heavy.patterns unless it
runs through `heavy.py run` (projects with an active build session).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib  # noqa: E402

WORKSPACE = Path(__file__).resolve().parent.parent.parent
HELD_ENV = "AEOM_HEAVY_HELD"


def lock_path() -> Path:
    d = os.environ.get("AEOM_LOCK_DIR")              # tests point it elsewhere
    return (Path(d) if d else WORKSPACE / ".aeom-locks") / "heavy.json"


def holder() -> dict | None:
    p = lock_path()
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {} if p.exists() else None


class HeavyBusy(Exception):
    """The lock stayed held for longer than the caller would wait."""


class heavy_lock:
    """Context manager: hold the machine's heavy-run lock. Re-entrant within one process tree."""

    def __init__(self, label: str, project: str = "", wait_max_s: float = 3600, quiet: bool = False):
        self.label, self.project, self.wait_max_s, self.quiet = label, project, wait_max_s, quiet
        self.owned = False
        self.waited_s = 0.0

    def __enter__(self):
        if os.environ.get(HELD_ENV):
            return self
        p = lock_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        t0 = last_note = time.time()
        while True:
            try:
                fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, json.dumps({"pid": os.getpid(), "label": self.label, "project": self.project,
                                         "since": lib.utc_now()}).encode("utf-8"))
                os.close(fd)
                break
            except FileExistsError:
                h = holder() or {}
                pid = int(h.get("pid") or 0)
                if not pid:                       # being written right now, or unreadable: look again shortly
                    try:
                        if time.time() - p.stat().st_mtime > 30:
                            p.unlink(missing_ok=True)
                    except OSError:
                        pass
                elif not lib.pid_alive(pid):
                    p.unlink(missing_ok=True)     # its holder is gone
                    continue
                now = time.time()
                if now - t0 > self.wait_max_s:
                    raise HeavyBusy(f"heavy lock: waited {self.wait_max_s:.0f}s for {h.get('label')} "
                                    f"({h.get('project')}, pid {pid}, since {h.get('since')})")
                if not self.quiet and now - last_note >= 60:
                    print(f"heavy lock: waiting for {h.get('label')} ({h.get('project')}, pid {pid}, since "
                          f"{h.get('since')})", file=sys.stderr, flush=True)
                    last_note = now
                time.sleep(2)
        self.owned = True
        self.waited_s = round(time.time() - t0, 1)
        os.environ[HELD_ENV] = str(os.getpid())    # children (a gate, a test runner) inherit it
        return self

    def __exit__(self, *exc):
        if self.owned:
            os.environ.pop(HELD_ENV, None)
            try:
                h = holder() or {}
                if int(h.get("pid") or 0) == os.getpid():
                    lock_path().unlink(missing_ok=True)
            except OSError:
                pass
        return False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["run", "status"])
    ap.add_argument("--label", default="heavy")
    ap.add_argument("--project", default="")
    ap.add_argument("--wait-max", type=float, default=3600)
    argv = sys.argv[1:]
    cut = argv.index("--") if "--" in argv else len(argv)
    a = ap.parse_args(argv[:cut])
    cmd = argv[cut + 1:]
    if a.command == "status":
        h = holder()
        if not h:
            print("heavy lock: free")
        else:
            alive = lib.pid_alive(int(h.get("pid") or 0))
            print(f"heavy lock: held by {h.get('label')} ({h.get('project')}, pid {h.get('pid')}, since "
                  f"{h.get('since')})" + ("" if alive else " — its process is gone; the next run takes it over"))
        return 0
    if not cmd:
        lib.die("run needs a command after --")
    try:
        lk = heavy_lock(a.label, a.project or Path.cwd().name, a.wait_max).__enter__()
    except HeavyBusy as e:
        lib.die(str(e))
    try:
        if lk.waited_s >= 2:
            print(f"heavy lock: waited {lk.waited_s}s", file=sys.stderr, flush=True)
        if len(cmd) == 1:                          # one string: a shell command line
            return subprocess.run(lib.shell_cmd(cmd[0]), shell=True).returncode
        import shutil                              # an argv: run it as given (npx -> npx.cmd on Windows)
        return subprocess.run([shutil.which(cmd[0]) or cmd[0], *cmd[1:]]).returncode
    finally:
        lk.__exit__(None, None, None)


if __name__ == "__main__":
    sys.exit(main())
