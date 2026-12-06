#!/usr/bin/env python3
"""stability — run each e2e spec a change adds or edits several times, on a slowed CPU, before the PR.

    python stability.py --project <dir> [--base origin/main] [--specs a.spec.ts b.spec.ts]
                        [--repeat 5] [--throttle 4] [--wait-max 3600] -- <e2e command prefix …>

A test that measured before the app settled (a running animation, a value the screen showed before the save
reached the store) can pass every local run and fail on CI's slower machines: PetCare DEF-013 passed 8/8 locally.
Repeating it on a fast PC is not enough. This run repeats each spec (`--repeat-each N --retries 0`, Playwright) and
sets AEOM_CPU_THROTTLE=<n> for the test process: the project's e2e fixture reads it and slows the browser's CPU
(Chromium: CDP Emulation.setCPUThrottlingRate; recipe knowledge/recipes/ui-checks-playwright.md#settled). A project
whose fixture ignores the variable still gets the repeats; the run says so.

Specs: --specs, else the spec files added or modified since the merge base with --base (default origin/main, then
origin/master), matched by .aeom/impact.json#specs when present, else *.spec.* and *.e2e.*. The command prefix is
taken after `--`, else build.json#stability.cmd. The run holds the machine-wide heavy lock (heavy.py) and saves
.aeom/evidence/stability-<stamp>.json. Exit: the test command's exit code (0 = stable), 0 with nothing to run.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib  # noqa: E402
import heavy  # noqa: E402

DEFAULT_SPECS = ["**/*.spec.ts", "**/*.spec.tsx", "**/*.spec.js", "**/*.spec.mjs", "**/*.e2e.ts", "**/*.e2e.js"]


def spec_globs(proj: Path) -> list[str]:
    try:
        g = lib.load_json(proj / ".aeom" / "impact.json").get("specs")
        if g:
            return [g] if isinstance(g, str) else list(g)
    except Exception:  # noqa: BLE001
        pass
    return DEFAULT_SPECS


def _match(path: str, globs: list[str]) -> bool:
    return any(fnmatch.fnmatch(path, g) or fnmatch.fnmatch(path, g.replace("**/", "")) for g in globs)


def changed_specs(proj: Path, base: str | None) -> tuple[list[str], str]:
    root = (lib.git(proj, "rev-parse", "--show-toplevel") or str(proj)).strip()
    bases = [base] if base else ["origin/main", "origin/master"]
    mb = next((m.strip() for b in bases if (m := lib.git(proj, "merge-base", "HEAD", b))), None)
    if not mb:
        lib.die(f"no merge base with {' or '.join(bases)}: pass --base or --specs")
    out = lib.git(Path(root), "diff", "--name-only", "--diff-filter=AM", f"{mb}...HEAD") or ""
    rel = Path(root).resolve()
    globs = spec_globs(proj)
    specs = []
    for f in out.split():
        try:                                    # paths relative to the project, as the e2e runner takes them
            p = str((rel / f).resolve().relative_to(proj.resolve())).replace("\\", "/")
        except ValueError:
            continue
        if _match(p, globs) and (proj / p).exists():
            specs.append(p)
    return sorted(set(specs)), mb


def main() -> int:
    argv = sys.argv[1:]
    cmd_prefix: list[str] = []
    if "--" in argv:
        i = argv.index("--")
        argv, cmd_prefix = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--base")
    ap.add_argument("--specs", nargs="*")
    ap.add_argument("--repeat", type=int, default=5)
    ap.add_argument("--throttle", type=int, default=4, help="CPU slowdown factor the fixture applies (1 = none)")
    ap.add_argument("--wait-max", type=float, default=3600)
    a = ap.parse_args(argv)
    proj = Path(a.project).resolve()
    if not (proj / ".aeom" / "project.json").exists():
        lib.die(f"{proj} is not an AEOM project")
    if not cmd_prefix:
        cmd = ((lib.load_build_config(proj) or {}).get("stability") or {}).get("cmd")
        if not cmd:
            lib.die("give the e2e command prefix after `--` (e.g. -- pnpm exec playwright test), or set "
                    "build.json#stability.cmd")
        cmd_prefix = [cmd]
    base = None
    if a.specs:
        specs = a.specs
    else:
        specs, base = changed_specs(proj, a.base)
    if not specs:
        print("OK: no e2e spec added or changed: nothing to repeat")
        return 0
    command = " ".join(cmd_prefix + [f'"{s}"' for s in specs] + [f"--repeat-each={a.repeat}", "--retries=0"])
    env = {**os.environ, "AEOM_CPU_THROTTLE": str(a.throttle)}
    print(f"stability: {len(specs)} spec(s) x {a.repeat}, CPU throttle {a.throttle}x\n  {command}")
    with heavy.heavy_lock("stability", str(proj), a.wait_max):
        p = subprocess.run(lib.shell_cmd(command), shell=True, cwd=str(proj), env=env, capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
    out = (p.stdout or "") + (p.stderr or "")
    print(out[-4000:])
    sha = (lib.git(proj, "rev-parse", "HEAD") or "").strip()
    rec = {"ts": lib.utc_now(), "commit": sha, "base": base, "specs": specs, "repeat": a.repeat,
           "throttle": a.throttle, "command": command, "exit": p.returncode,
           "throttle_seen": "AEOM_CPU_THROTTLE" in out or "cpu throttle" in out.lower(), "tail": out[-4000:]}
    ev = lib.evidence_dir(proj)
    path = ev / f"stability-{lib.stamp()}.json"
    path.write_text(json.dumps(rec, indent=2), encoding="utf-8")
    if not rec["throttle_seen"] and a.throttle > 1:
        print("NOTE: the run did not report a CPU throttle. Add the fixture from ui-checks-playwright.md#settled so "
              "AEOM_CPU_THROTTLE slows the browser; until then this run only repeats.")
    print(f"{'STABLE' if p.returncode == 0 else 'UNSTABLE'}: evidence {path.relative_to(proj)}")
    return p.returncode


if __name__ == "__main__":
    sys.exit(main())
