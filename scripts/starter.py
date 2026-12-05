#!/usr/bin/env python3
"""starter — keep a green walking skeleton per stack, so the next project does not pay for the toolchain again
(AIP-aeom-core-011).

    python starter.py snapshot --project <dir> --ref <commit> --name <stack-name> [--note "<what it is>"]
    python starter.py list
    python starter.py apply    --name <stack-name> --to <dir>

`snapshot` copies the product tree of one commit (the commit at which slice 0 went green) into
aeom/knowledge/starters/<name>/tree/, with a manifest naming the source project, the commit and its build.json.
A snapshot is `raw`: it still carries the source product's names and domain. Prune it to the toolchain, the gate
scripts and the empty layers before the first reuse, then set "status": "pruned" in the manifest.
`apply` copies a starter into a new project's root before the toolchain proof (build_session.py toolchain-proof).
Starter trees hold one project's code, so they are local to the workspace and not published (.gitignore).
"""
from __future__ import annotations

import argparse
import io
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["snapshot", "list", "apply"])
    ap.add_argument("--project")
    ap.add_argument("--ref")
    ap.add_argument("--name")
    ap.add_argument("--note", default="")
    ap.add_argument("--to")
    ap.add_argument("--knowledge-dir", default=None)
    a = ap.parse_args()
    home = (Path(a.knowledge_dir) if a.knowledge_dir else lib.aeom_root() / "knowledge") / "starters"

    if a.command == "list":
        for m in sorted(home.glob("*/manifest.json")):
            d = lib.load_json(m)
            print(f"  {d['name']}: {d['status']}, from {d['source_project']} @ {d['commit'][:12]} "
                  f"({d['files']} files) {d.get('note', '')}")
        return 0

    if not a.name or not a.name.replace("-", "").replace("_", "").isalnum():
        lib.die("--name is a short stack name such as ts-next-postgres")
    dest = home / a.name

    if a.command == "snapshot":
        if not (a.project and a.ref):
            lib.die("snapshot needs --project, --ref and --name")
        proj = Path(a.project).resolve()
        if not (proj / ".aeom" / "project.json").exists():
            lib.die(f"{proj} is not an AEOM project")
        if dest.exists():
            lib.die(f"{dest} already exists — pick another name or remove it first")
        sha = lib.git(proj, "rev-parse", a.ref)
        if not sha:
            lib.die(f"unknown commit {a.ref}")
        p = subprocess.run(["git", "-C", str(proj), "archive", "--format=tar", sha.strip(), "."],
                           capture_output=True, timeout=600)
        if p.returncode != 0:
            lib.die(f"git archive failed: {p.stderr.decode(errors='replace')[:300]}")
        tree = dest / "tree"
        tree.mkdir(parents=True)
        n = 0
        with tarfile.open(fileobj=io.BytesIO(p.stdout)) as tf:
            for m in tf.getmembers():
                name = m.name.replace("\\", "/")
                if not m.isfile() or name.startswith("/") or ".." in name.split("/") or "/.aeom/" in "/" + name:
                    continue
                out = tree / name
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(tf.extractfile(m).read())
                n += 1
        lib.write_json_atomic(dest / "manifest.json", {
            "name": a.name, "status": "raw", "source_project": proj.name, "commit": sha.strip(),
            "at": lib.utc_now(), "files": n, "note": a.note, "build_json": lib.load_build_config(proj)})
        print(f"OK: starter '{a.name}' saved ({n} files, raw). Prune it to the toolchain before the first reuse.")
        return 0

    if not a.to:
        lib.die("apply needs --name and --to")
    if not (dest / "manifest.json").exists():
        lib.die(f"no starter named {a.name}")
    to = Path(a.to).resolve()
    to.mkdir(parents=True, exist_ok=True)
    clash = [p.name for p in to.iterdir() if p.name not in {".aeom", ".git", "src"}]
    if (to / "src").exists():
        clash += [f"src/{p.name}" for p in (to / "src").iterdir()]
    if clash:
        lib.die(f"{to} is not empty ({clash[:5]}) — a starter goes into a new project only")
    shutil.copytree(dest / "tree", to, dirs_exist_ok=True)
    d = lib.load_json(dest / "manifest.json")
    print(f"OK: starter '{a.name}' ({d['status']}) copied into {to}. Bind .aeom/build.json "
          f"(the starter's is in its manifest), then run `build_session.py toolchain-proof`.")
    if d["status"] != "pruned":
        print("WARN: this starter is raw: it still carries its source product's names. Prune it first.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
