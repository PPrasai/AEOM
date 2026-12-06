#!/usr/bin/env python3
"""stability — run each e2e spec a change adds or edits several times, on a slowed CPU, before the PR.

    python stability.py --project <dir> [--base origin/main] [--specs a.spec.ts b.spec.ts]
                        [--repeat 5] [--throttle 4] [--wait-max 3600] [--max-specs 15] [--all]
                        -- <e2e command prefix …>

A test that measured before the app settled (a running animation, a value the screen showed before the save
reached the store) can pass every local run and fail on CI's slower machines: PetCare DEF-013 passed 8/8 locally.
Repeating it on a fast PC is not enough. This run repeats each spec (`--repeat-each N --retries 0`, Playwright) and
sets AEOM_CPU_THROTTLE=<n> for the test process: the project's e2e fixture reads it and slows the browser's CPU
(Chromium: CDP Emulation.setCPUThrottlingRate; recipe knowledge/recipes/ui-checks-playwright.md#settled). A project
whose fixture ignores the variable still gets the repeats; the run says so. WebKit and Firefox have no CPU throttle:
their runs only repeat at full speed.

Specs: --specs, else what the branch can break since the merge base with --base (default origin/main, then
origin/master). With .aeom/impact.json: impact.py's selection (a changed spec, the import graph, the rules; never
its fall-back to every test). Without it: the specs the branch adds or modifies, plus every spec that imports a
changed file, directly or through other files (relative imports). PetCare 57d0300 changed only a shared helper,
e2e/support/app.ts: picking changed spec files alone repeated nothing. Spec names match .aeom/impact.json#specs when
present, else *.spec.* and *.e2e.*. The command prefix is
taken after `--`, else build.json#stability.cmd. The run holds the machine-wide heavy lock (heavy.py) and saves
.aeom/evidence/stability-<stamp>.json. Exit: the test command's exit code (0 = stable), 0 with nothing to run, 2 when
more than --max-specs specs reach the change and neither --specs nor --all says which to repeat.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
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


CODE_EXT = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts")
IMPORT_RE = re.compile(r"""(?:\bfrom\s+|\bimport\s*\(\s*|\brequire\s*\(\s*|\bimport\s+)['"](\.{1,2}/[^'"]+)['"]""")


def merge_base(proj: Path, base: str | None) -> str:
    bases = [base] if base else ["origin/main", "origin/master"]
    mb = next((m.strip() for b in bases if (m := lib.git(proj, "merge-base", "HEAD", b))), None)
    if not mb:
        lib.die(f"no merge base with {' or '.join(bases)}: pass --base or --specs")
    return mb


def changed_files(proj: Path, mb: str) -> list[str]:
    """Files the branch adds or modifies since the merge base, relative to the project."""
    root = Path((lib.git(proj, "rev-parse", "--show-toplevel") or str(proj)).strip()).resolve()
    out = lib.git(root, "diff", "--name-only", "--diff-filter=AM", f"{mb}...HEAD") or ""
    files = []
    for f in out.split():
        try:
            files.append(str((root / f).resolve().relative_to(proj.resolve())).replace("\\", "/"))
        except ValueError:
            continue
    return files


def _resolve(src: Path, spec: str) -> Path | None:
    base = (src.parent / spec).resolve()
    for c in [base, *[Path(str(base) + e) for e in CODE_EXT], *[base / f"index{e}" for e in CODE_EXT]]:
        if c.is_file():
            return c
    if base.suffix == ".js":                     # TypeScript's ESM style: './app.js' names app.ts
        for e in (".ts", ".tsx", ".mts"):
            if base.with_suffix(e).is_file():
                return base.with_suffix(e)
    return None


def importers(proj: Path, specs_all: list[str]) -> dict[str, set[str]]:
    """Reverse import map (relative imports only) over the top-level folders that hold the e2e specs."""
    tops = sorted({s.split("/")[0] for s in specs_all if "/" in s})
    rev: dict[str, set[str]] = {}
    pr = proj.resolve()
    for top in tops:
        for f in (proj / top).rglob("*"):
            if f.suffix not in CODE_EXT or "node_modules" in f.parts or not f.is_file():
                continue
            src = str(f.resolve().relative_to(pr)).replace("\\", "/")
            for m in IMPORT_RE.finditer(f.read_text(encoding="utf-8", errors="replace")):
                t = _resolve(f, m.group(1))
                if t:
                    try:
                        rev.setdefault(str(t.relative_to(pr)).replace("\\", "/"), set()).add(src)
                    except ValueError:
                        pass
    return rev


def all_project_specs(proj: Path) -> list[str]:
    globs = spec_globs(proj)
    out = []
    for f in proj.rglob("*"):
        if "node_modules" in f.parts or ".git" in f.parts or not f.is_file():
            continue
        p = str(f.relative_to(proj)).replace("\\", "/")
        if _match(p, globs):
            out.append(p)
    return sorted(out)


def picked_specs(proj: Path, base: str | None) -> tuple[list[str], str, str]:
    """(specs, merge base, how they were picked). A spec the branch changes, and a spec that reaches a changed
    file (a shared helper, a fixture, a page object): with .aeom/impact.json through impact.py's selection
    (import graph and rules, never its fall-back to every test), else through the specs' relative imports."""
    mb = merge_base(proj, base)
    import impact
    cfg = impact.load_cfg(proj) if (proj / ".aeom" / "impact.json").exists() else None
    if cfg:
        sel = impact.select(proj, cfg, mb, "HEAD")
        specs = [s for s, rs in sel["selected"].items() if any(r["rule"] != "fallback" for r in rs)]
        how = "impact.py selection" + (f" (its fall-back to all {sel['total_specs']} tests is not repeated: "
                                       f"{', '.join(sel['unmapped'][:3])} reaches no test)" if sel["fallback"] else "")
        return sorted(x for x in specs if (proj / x).exists()), mb, how
    changed = changed_files(proj, mb)
    every = all_project_specs(proj)
    rev = importers(proj, every)
    picked = {c for c in changed if c in every}
    todo, seen = list(changed), set(changed)
    while todo:                                  # walk the importers up to the specs
        for imp in rev.get(todo.pop(), ()):
            if imp in every:
                picked.add(imp)
            if imp not in seen:
                seen.add(imp)
                todo.append(imp)
    return sorted(picked), mb, "changed specs and the specs that import a changed file"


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
    ap.add_argument("--max-specs", type=int, default=15, help="above this many picked specs, ask for --specs or --all")
    ap.add_argument("--all", action="store_true", help="repeat every picked spec, however many")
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
        specs, base, how = picked_specs(proj, a.base)
        print(f"specs picked by {how}")
        if len(specs) > a.max_specs and not a.all:
            print(f"STOP: {len(specs)} specs reach the change ({len(specs) * a.repeat} runs on a slowed CPU). A shared "
                  f"helper changed: name the specs that use the changed code with --specs, or run them all with "
                  f"--all.\n  " + "\n  ".join(specs[:40]) + ("\n  …" if len(specs) > 40 else ""))
            return 2
    if not specs:
        print("OK: no e2e spec added, changed or reached by a changed file: nothing to repeat")
        return 0
    command = " ".join(cmd_prefix + [f'"{s}"' for s in specs] + [f"--repeat-each={a.repeat}", "--retries=0"])
    env = {**os.environ, "AEOM_CPU_THROTTLE": str(a.throttle)}
    print(f"stability: {len(specs)} spec(s) x {a.repeat}, CPU throttle {a.throttle}x (Chromium only: WebKit and "
          f"Firefox runs repeat at full speed)\n  {command}")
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
