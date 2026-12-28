#!/usr/bin/env python3
"""Read-only session preflight. A matching context never grants write authority."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True


def git(path, *args):
    return subprocess.check_output(["git", "-C", str(path), *args],
                                   stderr=subprocess.DEVNULL, timeout=10).decode().strip()


def context(project, checkout):
    # Bind a linked checkout to an explicitly named project, never a path supplied by a marker.
    def identity(root):
        if Path(git(root, "rev-parse", "--show-toplevel")).resolve() != root:
            raise ValueError
        return Path(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")).resolve()

    if identity(project) != identity(checkout):
        raise ValueError
    session = project / ".aeom" / "build_session.json"
    if session.resolve() != session:
        raise ValueError
    raw = session.read_bytes()
    data = json.loads(raw)
    if not isinstance(data, dict) or type(data.get("active")) is not bool:
        raise ValueError
    count = data.get("session_count")
    if type(count) is not int or count < 1 or not isinstance(data.get("started"), str) or not data["started"]:
        raise ValueError
    pause = data.get("paused")
    if data["active"]:
        if "paused" in data or "ended" in data:
            raise ValueError
        state = "active"
    elif isinstance(pause, dict) and isinstance(pause.get("for"), str) and pause["for"] and "ended" not in data:
        state = "paused"
    elif data.get("ended") and "paused" not in data:
        state = "ended"
    else:
        raise ValueError
    branch = git(checkout, "rev-parse", "--abbrev-ref", "HEAD")
    head = git(checkout, "rev-parse", "--verify", "HEAD")
    digest = hashlib.sha256()
    for part in (str(project), str(checkout), branch, head):
        digest.update(part.encode() + b"\0")
    digest.update(raw)
    owner = session.with_name("build_owner.json")
    if owner.resolve() != owner:
        raise ValueError
    if owner.exists():
        digest.update(owner.read_bytes())
    if session.read_bytes() != raw:
        raise ValueError
    return dict(state=state, session=count, branch=branch, head=head,
                delegated=bool(data.get("delegated")), context=digest.hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path, help="canonical project root")
    parser.add_argument("--checkout", type=Path, help="linked checkout, defaults to project")
    parser.add_argument("--expect", help="fail if the previous context no longer matches")
    args = parser.parse_args()
    try:
        report = context(args.project.resolve(), (args.checkout or args.project).resolve())
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError):
        report = {"state": "unknown"}
    if report["state"] != "active":
        reason, code = "stop: no confirmed active build", 2
    elif args.expect is not None and args.expect != report["context"]:
        reason, code = "stop: context changed", 3
    elif report["delegated"] or report["branch"] == "HEAD":
        reason, code = "stop: verify delegation or detached checkout", 4
    else:
        reason, code = "active: verify independent assignment and path authority", 0
    print(json.dumps(dict(report, guidance=reason)))
    return code


if __name__ == "__main__":
    sys.exit(main())
