#!/usr/bin/env python3
"""knowledge_vcs — history for a project's .aeom/ folder when the product repo does not track it (AIP-aeom-core-011).

    python knowledge_vcs.py init     --project <dir>     # a local git repository inside .aeom/
    python knowledge_vcs.py snapshot --project <dir> --message "<what changed>"
    python knowledge_vcs.py log      --project <dir> [--n 20]

Why: where .aeom/ is git-ignored, versions were kept by copying files by hand (one architecture spec had 11
saved copies beside the live one). With `project.json#knowledge_vcs = "local"`, .aeom/ is its own repository and
check_transition.py commits after every state change, so history and diffs are free and no .bak files are needed.
`init` refuses when the product repository already tracks .aeom/: that project has its history there.
The repository is local: nothing here adds a remote or pushes.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib

IDENT = ["-c", "user.name=AEOM harness", "-c", "user.email=harness@aeom.invalid", "-c", "commit.gpgsign=false"]
IGNORE = "*.tmp\nlanes/\nnode_modules/\n__pycache__/\n"


def _git(d: Path, *args: str) -> tuple[int, str]:
    try:
        p = subprocess.run(["git", "-C", str(d), *args], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=180)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as e:  # noqa: BLE001
        return 127, str(e)


def snapshot(proj: Path, message: str) -> bool:
    d = proj / ".aeom"
    if not (d / ".git").exists():
        return False
    _git(d, "add", "-A")
    if _git(d, "diff", "--cached", "--quiet")[0] == 0:
        return False
    return _git(d, *IDENT, "commit", "-q", "-m", message)[0] == 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["init", "snapshot", "log"])
    ap.add_argument("--project", required=True)
    ap.add_argument("--message", default="snapshot")
    ap.add_argument("--n", type=int, default=20)
    a = ap.parse_args()
    proj = Path(a.project).resolve()
    d = proj / ".aeom"
    if not (d / "project.json").exists():
        lib.die(f"{proj} is not an AEOM project")
    if a.command == "init":
        if (d / ".git").exists():
            print("OK: .aeom/ already has its own history")
        else:
            tracked = lib.git(proj, "ls-files", "--", ".aeom")
            if tracked and tracked.strip():
                lib.die("the product repository already tracks .aeom/ — its history lives there; not creating a second one")
            code, out = _git(d, "init", "-q")
            if code != 0:
                lib.die(f"git init failed: {out}")
            if not (d / ".gitignore").exists():
                (d / ".gitignore").write_text(IGNORE, encoding="utf-8")
        cfg = lib.project_config(proj)
        if cfg.get("knowledge_vcs") != "local":
            cfg["knowledge_vcs"] = "local"
            lib.write_json_atomic(d / "project.json", cfg)
        made = snapshot(proj, "knowledge history starts here")
        print(f"OK: .aeom/ is under local version control{' (first commit made)' if made else ''}. "
              f"check_transition.py commits after every state change.")
        return 0
    if a.command == "snapshot":
        print("OK: committed" if snapshot(proj, a.message) else "OK: nothing to commit (or .aeom/ has no history)")
        return 0
    code, out = _git(d, "log", "--oneline", f"-{a.n}")
    print(out.strip() if code == 0 else "no history: run `knowledge_vcs.py init`")
    return 0


if __name__ == "__main__":
    sys.exit(main())
