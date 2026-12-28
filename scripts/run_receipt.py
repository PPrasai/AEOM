#!/usr/bin/env python3
"""Record a direct command's exit and two Git snapshots. Never grants gate credit."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args],
                                   stderr=subprocess.DEVNULL, timeout=60)


def file_digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1 << 20):
            h.update(block)
    return h.hexdigest()


def snapshot(root, build_file):
    result = {"at": now(), "head": None, "inputs": None, "build": None}
    try:
        top = Path(os.fsdecode(git(root, "rev-parse", "--show-toplevel").strip())).resolve()
        head = git(top, "rev-parse", "--verify", "HEAD").strip().decode("ascii")
        result["head"] = head
        # Hash bytes, not decoded diffs. Keep staged and unstaged changes distinct.
        scope = ("--", ".", ":(exclude).aeom", ":(exclude)**/.aeom/**")
        h = hashlib.sha256()
        for flags in (("--cached", "HEAD"), ()):
            delta = git(top, "diff", "--no-ext-diff", "--no-textconv", "--binary",
                        "--no-renames", *flags, *scope)
            h.update(hashlib.sha256(delta).digest())
        names = git(top, "ls-files", "--others", "--exclude-standard", "-z", *scope)
        for raw in sorted(filter(None, names.split(b"\0"))):
            path = top / os.fsdecode(raw)
            if path.resolve() != path or not path.is_file():
                raise ValueError
            h.update(raw + b"\0" + file_digest(path).encode())
        if git(top, "rev-parse", "--verify", "HEAD").strip().decode("ascii") == head:
            result["inputs"] = h.hexdigest()
    except (OSError, ValueError, subprocess.SubprocessError):
        pass  # No attribution on incomplete input measurement.
    if build_file:
        try:
            if build_file.is_file() and not build_file.is_symlink():
                result["build"] = file_digest(build_file)
        except OSError:
            pass
    return result


def compare(start, end):
    if start["head"] and end["head"] and start["head"] != end["head"]:
        return "revision changed, input continuity unknown"
    if any(not side[k] for side in (start, end) for k in ("head", "inputs")):
        return "source unknown"
    if start["inputs"] != end["inputs"]:
        return "inputs changed, input continuity unknown"
    if start["build"] and end["build"] and start["build"] != end["build"]:
        return "build changed, input continuity unknown"
    if not start["build"] or not end["build"]:
        return "source endpoints match, build unknown"
    return "source and build endpoints match, provenance unverified"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True, help="command working directory")
    parser.add_argument("--build-id-file", type=Path, help="observed build marker relative to project")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="-- executable [arguments]")
    args = parser.parse_args()
    root = args.project.resolve()
    if not root.is_dir() or len(args.command) < 2 or args.command[0] != "--":
        parser.error("supply an existing project and -- executable [arguments]")
    command = args.command[1:]
    marker = root / args.build_id_file if args.build_id_file else None
    dest = root / ".aeom" / "evidence" / "run-receipts"
    if dest.resolve() != dest:
        parser.error("receipt directory must not be redirected")
    dest.mkdir(parents=True, exist_ok=True)
    run = uuid.uuid4().hex
    receipt = {"schema": 1, "run": run, "gate_credit": False,
               "argv_sha256": hashlib.sha256(json.dumps(command).encode()).hexdigest(),
               "build_source": "provided marker" if marker else "none",
               "start": snapshot(root, marker)}
    # Persist an incomplete attempt too. Abrupt termination must not look like a pass.
    with (dest / (run + ".start.json")).open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2)
    t0 = time.monotonic()
    try:
        # Windows starts npx, npm and pnpm only by the full name of their .cmd file; which() finds it.
        rc = subprocess.run([shutil.which(command[0]) or command[0], *command[1:]], cwd=root, shell=False).returncode
        receipt.update(outcome="exited", exit_code=rc)
    except OSError:
        rc = 127
        receipt.update(outcome="launch_failed", exit_code=None)
    except KeyboardInterrupt:
        rc = 130
        receipt.update(outcome="interrupted", exit_code=None)
    receipt["seconds"] = round(time.monotonic() - t0, 3)
    receipt["end"] = snapshot(root, marker)
    receipt["assessment"] = compare(receipt["start"], receipt["end"])
    if dest.resolve() != dest:
        parser.error("receipt directory changed")
    with (dest / (run + ".json")).open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2)
    print(f"receipt {run}: {receipt['assessment']}", file=sys.stderr)
    return 128 - rc if rc < 0 else rc


if __name__ == "__main__":
    sys.exit(main())
