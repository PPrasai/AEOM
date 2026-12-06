#!/usr/bin/env python3
"""defects — the QA defect log: severity, reproduction, the spec clause violated (AIP-aeom-core-011).

    python defects.py add     --project <dir> --severity blocker|major|minor --title "<one line>"
                              --clause "<artifact §/id violated>" --repro "<steps>" --evidence <file>
                              --actor <who> [--capability CAP-001] [--item AC-001]
                              [--found-by qa|evaluator|reviewer|implementer|owner|production]
                              [--change-class defect|gap]
    python defects.py resolve --project <dir> --id DEF-001 --evidence <file> --actor <who>
                              [--owner-ack "<the owner's words>"]      # required for a blocker
    python defects.py list    --project <dir> [--all] [--json]

Severity and what the gate does with an open defect (build_gate.py):
    blocker  data leak, security hole, payment error, data loss. Every stage is red: the build stops and the
             owner is told. Resolving it needs the owner's acknowledgement.
    major    a spec requirement fails. The capability's gate (and the done gate) is red until it is fixed.
    minor    cosmetic or edge case within spec. Logged; fixed when convenient.

The log is .aeom/defects.jsonl, append-only and written only by this script (the hooks deny hand edits).
A defect found by the owner or in production escaped the build loop: record the lesson as a knowledge
proposal (knowledge.py propose) and add the acceptance item class that would have caught it.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib

SEVERITIES = ["blocker", "major", "minor"]
FOUND_BY = ["qa", "evaluator", "reviewer", "implementer", "owner", "production"]


def log_path(proj: Path) -> Path:
    return proj / ".aeom" / "defects.jsonl"


def all_defects(proj: Path) -> list[dict]:
    out: dict[str, dict] = {}
    for e in lib.read_jsonl(log_path(proj)):
        if e.get("event") == "open":
            out[e["id"]] = {**{k: v for k, v in e.items() if k != "event"}, "open": True}
        elif e.get("event") == "resolve" and e.get("id") in out:
            out[e["id"]].update(open=False, resolved=e.get("ts"), resolved_by=e.get("actor"),
                                resolution_evidence=e.get("evidence"), owner_ack=e.get("owner_ack"))
    return list(out.values())


def open_defects(proj: Path) -> list[dict]:
    return [d for d in all_defects(proj) if d["open"]]


def _evidence(proj: Path, ev: str) -> str:
    p = Path(ev)
    if not p.is_absolute():
        p = proj / ev
    if not p.exists():
        lib.die(f"evidence file not found: {p} — a defect without evidence is an opinion")
    try:
        return str(p.resolve().relative_to(proj.resolve())).replace("\\", "/")
    except ValueError:
        return str(p)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["add", "resolve", "list"])
    ap.add_argument("--project", required=True)
    ap.add_argument("--severity", choices=SEVERITIES)
    ap.add_argument("--title")
    ap.add_argument("--clause", help="the spec clause violated: artifact id and section, item or invariant id")
    ap.add_argument("--repro", help="reproduction steps")
    ap.add_argument("--evidence")
    ap.add_argument("--actor")
    ap.add_argument("--capability")
    ap.add_argument("--item")
    ap.add_argument("--found-by", default="qa", choices=FOUND_BY)
    ap.add_argument("--change-class", default="defect", choices=["defect", "gap"])
    ap.add_argument("--id")
    ap.add_argument("--owner-ack")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--json", dest="as_json", action="store_true")
    a = ap.parse_args()
    proj = Path(a.project).resolve()
    if not (proj / ".aeom" / "project.json").exists():
        lib.die(f"{proj} is not an AEOM project")

    if a.command == "add":
        if not (a.severity and a.title and a.clause and a.repro and a.evidence and a.actor):
            lib.die("add needs --severity, --title, --clause, --repro, --evidence and --actor")
        ev = _evidence(proj, a.evidence)
        with lib.file_lock(log_path(proj)):         # parallel implementers: one id per defect
            did = f"DEF-{len(all_defects(proj)) + 1:03d}"
            lib.append_jsonl(log_path(proj), {
                "event": "open", "id": did, "ts": lib.utc_now(), "severity": a.severity, "title": a.title,
                "clause": a.clause, "repro": a.repro, "evidence": ev, "actor": a.actor,
                "capability": a.capability, "item": a.item, "found_by": a.found_by, "change_class": a.change_class})
        print(f"OK: {did} opened ({a.severity}): {a.title}")
        if a.severity == "blocker":
            print("BLOCKER: every gate stage is red until it is resolved. Stop the build and tell the owner now.")
        if a.found_by in {"owner", "production"}:
            print("ESCAPED: this defect got past the build loop. Propose the lesson (knowledge.py propose) and add "
                  "the acceptance item class that would have caught it.")
        return 0

    if a.command == "resolve":
        if not (a.id and a.evidence and a.actor):
            lib.die("resolve needs --id, --evidence and --actor")
        d = next((x for x in all_defects(proj) if x["id"] == a.id), None)
        if d is None:
            lib.die(f"unknown defect {a.id}")
        if not d["open"]:
            lib.die(f"{a.id} is already resolved")
        if d["severity"] == "blocker" and not (a.owner_ack or "").strip():
            lib.die("a blocker is resolved only with the owner's acknowledgement: --owner-ack \"<their words>\"")
        lib.append_jsonl(log_path(proj), {"event": "resolve", "id": a.id, "ts": lib.utc_now(), "actor": a.actor,
                                          "evidence": _evidence(proj, a.evidence), "owner_ack": a.owner_ack})
        print(f"OK: {a.id} resolved")
        return 0

    rows = all_defects(proj) if a.all else open_defects(proj)
    if a.as_json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
    else:
        for d in rows:
            print(f"  {'OPEN ' if d['open'] else 'done '} {d['id']} [{d['severity']}] "
                  f"{d.get('capability') or '-'} {d['title']}  (violates {d['clause']})")
        print(f"RESULT: {len([d for d in rows if d['open']])} open defect(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
