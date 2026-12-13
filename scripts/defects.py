#!/usr/bin/env python3
"""defects — the QA defect log: severity, reproduction, the spec clause violated (AIP-aeom-core-011).

    python defects.py add     --project <dir> --severity blocker|major|minor --title "<one line>"
                              --clause "<artifact §/id violated>" --repro "<steps>" --evidence <file>
                              --actor <who> [--capability CAP-001] [--item AC-001]
                              [--found-by qa|evaluator|reviewer|implementer|owner|production]
                              [--change-class defect|gap] [--kind product|test_race]
                              [--lesson KP-0001 | --no-lesson "<why planning could not have foreseen it>"]
                              [--knowledge-dir <dir>]
    python defects.py resolve --project <dir> --id DEF-001 --evidence <file> --actor <who>
                              [--owner-ack "<the owner's words>"]      # required for a blocker
                              [--fix-commit <sha>]                     # required for a test_race
    python defects.py list    --project <dir> [--all] [--json]

Severity and what the gate does with an open defect (build_gate.py):
    blocker  data leak, security hole, payment error, data loss. Every stage is red: the build stops and the
             owner is told. Resolving it needs the owner's acknowledgement.
    major    a spec requirement fails. The capability's gate (and the done gate) is red until it is fixed.
    minor    cosmetic or edge case within spec. Logged; fixed when convenient.

A test_race is a test that fails because it measured before the app settled (a running animation, a value
the screen showed before the save reached the store). It is resolved with --fix-commit, which is refused if it
adds a sleep, a retry or a longer timeout (aeom_lib.timing_fix_problems; recipe ui-checks-playwright.md#settled).

A defect found by the owner or in production (--found-by owner|production) names its lesson: --lesson KP-NNNN
(an existing knowledge proposal or entry) or --no-lesson "<why planning could not have foreseen it>" (20
characters or more). Without one, add is refused and shows the knowledge.py propose command to run first. Each
such defect is a question the planner should have asked (playbooks/knowledge.md, "Lessons from the owner's
findings"). Other --found-by values are unchanged.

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
import knowledge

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
    ap = argparse.ArgumentParser(
        description="QA defect log.", formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="required per command:\n  add      --severity --title --clause --repro --evidence --actor\n"
               "  resolve  --id --evidence --actor (+ --owner-ack for a blocker, --fix-commit for a test_race)\n"
               "  list     (none)")
    ap.add_argument("command", choices=["add", "resolve", "list"])
    ap.add_argument("--project", required=True)
    ap.add_argument("--severity", choices=SEVERITIES, help="add: REQUIRED")
    ap.add_argument("--title", help="add: REQUIRED. One line")
    ap.add_argument("--clause", help="add: REQUIRED. The spec clause violated: artifact id and section, item or "
                                     "invariant id")
    ap.add_argument("--repro", help="add: REQUIRED. Reproduction steps")
    ap.add_argument("--evidence", help="add, resolve: REQUIRED. An existing file")
    ap.add_argument("--actor", help="add, resolve: REQUIRED. Who records it")
    ap.add_argument("--capability")
    ap.add_argument("--item")
    ap.add_argument("--found-by", default="qa", choices=FOUND_BY)
    ap.add_argument("--change-class", default="defect", choices=["defect", "gap"])
    ap.add_argument("--kind", default="product", choices=["product", "test_race"],
                    help="add: test_race = the test measured before the app settled")
    ap.add_argument("--lesson", help="add, owner/production: the knowledge proposal or entry (KP-0001) holding the lesson")
    ap.add_argument("--no-lesson", help="add, owner/production: why planning could not have foreseen it (20+ characters)")
    ap.add_argument("--knowledge-dir", default=None)
    ap.add_argument("--id", help="resolve: REQUIRED")
    ap.add_argument("--owner-ack", help="resolve: REQUIRED for a blocker. The owner's words")
    ap.add_argument("--fix-commit", help="resolve: REQUIRED for a test_race. The commit that makes the test wait")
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
            lesson = {}
            if a.found_by in knowledge.LESSON_SOURCES:
                lesson = knowledge.lesson_fields(Path(a.knowledge_dir) if a.knowledge_dir else None, a.lesson,
                                                 a.no_lesson, did, proj.name, f"A defect found by the {a.found_by}")
            lib.append_jsonl(log_path(proj), {**lesson,
                "event": "open", "id": did, "ts": lib.utc_now(), "severity": a.severity, "title": a.title,
                "clause": a.clause, "repro": a.repro, "evidence": ev, "actor": a.actor,
                "capability": a.capability, "item": a.item, "found_by": a.found_by, "change_class": a.change_class,
                "kind": a.kind})
        print(f"OK: {did} opened ({a.severity}): {a.title}")
        if a.severity == "blocker":
            print("BLOCKER: every gate stage is red until it is resolved. Stop the build and tell the owner now.")
        if a.found_by in {"owner", "production"}:
            print("ESCAPED: this defect got past the build loop. Add the acceptance item class that would have caught "
                  "it, and tell the Knowledge Manager (the lesson is recorded on the defect).")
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
        rec = {"event": "resolve", "id": a.id, "ts": lib.utc_now(), "actor": a.actor,
               "evidence": _evidence(proj, a.evidence), "owner_ack": a.owner_ack}
        if d.get("kind") == "test_race":
            if not a.fix_commit:
                lib.die(f"{a.id} is a test_race: resolve it with --fix-commit <the commit that makes the test wait>")
            top = lib.git(proj, "rev-parse", "--show-toplevel")
            repo = Path(top.strip()) if top else proj
            problems, notes = lib.timing_fix_problems(repo, a.fix_commit)
            for n in notes:
                print(f"NOTE: {n}")
            if problems:
                lib.die("a test race is fixed by waiting for proof the app has settled, never by a sleep, a retry "
                        "or a longer timeout (recipe ui-checks-playwright.md#settled):\n  " + "\n  ".join(problems))
            rec["fix_commit"] = a.fix_commit
        lib.append_jsonl(log_path(proj), rec)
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
