#!/usr/bin/env python3
"""findings — the implementer's plan-correction log, counted and applied forward (AIP-aeom-core-011).

    python findings.py add      --project <dir> --slice <n> --where "<artifact §/id>" --finding "<what the plan
                                lacks or gets wrong>" --decision "<what was done>" --root-cause <class> --actor <who>
                                [--sprint <id>] [--irreversible] [--matches-entry KE-0001]
    python findings.py list     --project <dir> [--slice <n>] [--json]
    python findings.py stats    --project <dir> [--json]
    python findings.py forward  --project <dir> --slice <n>        # what to fix in the slices not built yet
    python findings.py intake   --project <dir> --kind gap|new_wish --what "<the owner's change request>"
                                (--lesson KP-0001 | --no-lesson "<why planning could not have foreseen it>")
                                --actor <who> [--knowledge-dir <dir>]
    python findings.py escalate --project <dir> --decision-type <row> --question "<what is asked>" --actor <who>
                                [--default "<what you do if nobody answers>"]
    python findings.py answer   --project <dir> --id ESC-001 --outcome approved_unchanged|changed|rejected
                                --said "<their words>" [--owner "<name>"]   # owner defaults to project.json#owner
    python findings.py correct  --project <dir> --id ESC-001 --owner "<name>" --reason "<why>" --actor <who>

A finding is a small plan correction the implementer may decide alone, inside a frozen contract: a named but
unbound knob, an ambiguous sentence, two artifacts that disagree on a detail. It is logged, never silent. Missing
or wrong knowledge that changes scope, a contract or a user flow is a Discovery, not a finding.

Why it is counted: one build logged 170 findings in its first 42% and no metric saw them. Each finding names a
root-cause class, so `report_metrics.py` can compute plan corrections per acceptance item, and `forward` lists
the classes found in a finished slice so the same errors are fixed in the unbuilt slices before they are built.

Escalations (governance_rules.json#decision_rights): a decision that belongs to the owner is raised with
`escalate` and closed with `answer`. The share answered `approved_unchanged` shows which rows could move to
the agents.
`answer` records the owner named in .aeom/project.json and refuses another name: an agent once wrote a name the
owner never used. `correct` fixes the owner name of an answer already recorded. It appends a correction event and
never rewrites the answer; the owner's words and the outcome are never corrected (a changed decision is a new
escalation).
`intake` records a change classified after release as a gap or a new wish (playbooks/increment.md), with the same
lesson rule as an owner defect (defects.py): a lesson KP-NNNN or a reason. It appends an `intake` event (IN-001) to
.aeom/findings.jsonl; `findings.py list` and `stats` count only `add` events.
Logs: .aeom/findings.jsonl and .aeom/escalations.jsonl, append-only, written only by this script.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib
import knowledge

ROOT_CAUSES = ["plan_ambiguity", "plan_contradiction", "spec_error", "scope_gap", "design_gap", "toolchain",
               "external_api_reality", "environment", "other"]
OUTCOMES = ["approved_unchanged", "changed", "rejected"]
LEGACY_RE = re.compile(r"^#{2,4}\s*IF-(\d+)\b", re.M)


def legacy_ids(proj: Path) -> list[int]:
    """Findings kept as `### IF-nnn` headings in a markdown log (projects that predate this script)."""
    p = proj / ".aeom" / "IMPLEMENTATION_FINDINGS.md"
    try:
        return [int(x) for x in LEGACY_RE.findall(p.read_text(encoding="utf-8"))]
    except OSError:
        return []


def findings(proj: Path) -> list[dict]:
    return [e for e in lib.read_jsonl(proj / ".aeom" / "findings.jsonl") if e.get("event") == "add"]


def count(proj: Path) -> dict:
    rows = findings(proj)
    by: dict[str, int] = {}
    for r in rows:
        by[r.get("root_cause") or "unclassified"] = by.get(r.get("root_cause") or "unclassified", 0) + 1
    legacy = len(set(legacy_ids(proj)))
    if legacy:
        by["unclassified"] = by.get("unclassified", 0) + legacy
    return {"total": len(rows) + legacy, "by_root_cause": dict(sorted(by.items())),
            "repeats": sum(1 for r in rows if r.get("matches_entry"))}


def escalations(proj: Path) -> list[dict]:
    out: dict[str, dict] = {}
    for e in lib.read_jsonl(proj / ".aeom" / "escalations.jsonl"):
        if e.get("event") == "raise":
            out[e["id"]] = {**e, "open": True}
        elif e.get("event") == "answer" and e.get("id") in out:
            out[e["id"]].update(open=False, outcome=e.get("outcome"), answered=e.get("ts"), by=e.get("owner"))
        elif e.get("event") == "correct" and e.get("id") in out and not out[e["id"]]["open"]:
            out[e["id"]].update(by=e.get("owner"), corrected=e.get("ts"))
        elif e.get("event") == "context" and e.get("id") in out:
            out[e["id"]]["why"] = e.get("why")
    return list(out.values())


def decision_types() -> list[str]:
    try:
        rows = lib.load_json(lib.aeom_root() / "harness" / "governance_rules.json")["decision_rights"]["rows"]
        return [r["id"] for r in rows if r["decides"] != "agents"]
    except Exception:  # noqa: BLE001
        return []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["add", "intake", "list", "stats", "forward", "escalate", "answer", "correct", "context"])
    ap.add_argument("--project", required=True)
    ap.add_argument("--slice", dest="slice_name")
    ap.add_argument("--sprint")
    ap.add_argument("--where")
    ap.add_argument("--finding")
    ap.add_argument("--decision")
    ap.add_argument("--root-cause", choices=ROOT_CAUSES)
    ap.add_argument("--actor")
    ap.add_argument("--irreversible", action="store_true")
    ap.add_argument("--matches-entry")
    ap.add_argument("--decision-type")
    ap.add_argument("--question")
    ap.add_argument("--default", help="escalate: what you will do if the owner does not answer (the owner board shows it)")
    ap.add_argument("--why", help="escalate (required), context: why the owner must decide this, in plain words a "
                    "person new to the build understands: what the thing is, what the plan says or misses, what each "
                    "answer changes (the owner board shows it)")
    ap.add_argument("--kind", choices=["gap", "new_wish"], help="intake: REQUIRED")
    ap.add_argument("--what", help="intake: REQUIRED. The owner's change request, in one or two sentences")
    ap.add_argument("--lesson", help="intake: the knowledge proposal or entry (KP-0001) holding the lesson")
    ap.add_argument("--no-lesson", help="intake: why planning could not have foreseen it (20+ characters)")
    ap.add_argument("--knowledge-dir", default=None)
    ap.add_argument("--id")
    ap.add_argument("--outcome", choices=OUTCOMES)
    ap.add_argument("--owner")
    ap.add_argument("--said")
    ap.add_argument("--reason", help="correct: why the recorded owner name is wrong")
    ap.add_argument("--json", dest="as_json", action="store_true")
    a = ap.parse_args()
    proj = Path(a.project).resolve()
    if not (proj / ".aeom" / "project.json").exists():
        lib.die(f"{proj} is not an AEOM project")
    c = a.command

    if c == "add":
        if not (a.slice_name and a.where and a.finding and a.decision and a.root_cause and a.actor):
            lib.die("add needs --slice, --where, --finding, --decision, --root-cause and --actor")
        if a.irreversible:
            lib.die("an irreversible decision is not a finding: stop and escalate (findings.py escalate) or log a "
                    "Discovery — governance_rules.json#decision_rights")
        with lib.file_lock(proj / ".aeom" / "findings.jsonl"):     # parallel implementers: one id per finding
            n = max([int(r["id"].split("-")[1]) for r in findings(proj)] + legacy_ids(proj) + [0]) + 1
            rec = {"event": "add", "id": f"IF-{n:03d}", "ts": lib.utc_now(), "slice": str(a.slice_name),
                   "sprint": a.sprint, "where": a.where, "finding": a.finding, "decision": a.decision,
                   "root_cause": a.root_cause, "actor": a.actor}
            if a.matches_entry:
                rec["matches_entry"] = a.matches_entry
            lib.append_jsonl(proj / ".aeom" / "findings.jsonl", rec)
        print(f"OK: {rec['id']} logged ({a.root_cause})")
        if a.matches_entry:
            print(f"REPEAT: {a.matches_entry} already described this. Tell the Knowledge Manager the pack missed it.")
        return 0

    if c == "intake":
        if not (a.kind and a.what and a.actor):
            lib.die("intake needs --kind gap|new_wish, --what and --actor")
        with lib.file_lock(proj / ".aeom" / "findings.jsonl"):
            n = max([int(e["id"].split("-")[1]) for e in lib.read_jsonl(proj / ".aeom" / "findings.jsonl")
                     if e.get("event") == "intake"] + [0]) + 1
            iid = f"IN-{n:03d}"
            lesson = knowledge.lesson_fields(Path(a.knowledge_dir) if a.knowledge_dir else None, a.lesson,
                                             a.no_lesson, iid, proj.name, f"A {a.kind.replace('_', ' ')} after release")
            lib.append_jsonl(proj / ".aeom" / "findings.jsonl", {
                "event": "intake", "id": iid, "ts": lib.utc_now(), "kind": a.kind, "what": a.what.strip(),
                "actor": a.actor, **lesson})
        print(f"OK: {iid} recorded ({a.kind}). Next: plan it as an Increment (playbooks/increment.md).")
        return 0

    if c == "list":
        rows = [r for r in findings(proj) if not a.slice_name or r["slice"] == str(a.slice_name)]
        if a.as_json:
            print(json.dumps(rows, indent=2, ensure_ascii=False))
        else:
            for r in rows:
                print(f"  {r['id']} slice {r['slice']} [{r['root_cause']}] {r['where']}: {r['finding']}")
            print(f"RESULT: {len(rows)} finding(s)")
        return 0

    if c == "stats":
        s = {**count(proj), "escalations": len(escalations(proj)),
             "escalations_open": sum(e["open"] for e in escalations(proj))}
        print(json.dumps(s, indent=2) if a.as_json else
              f"{s['total']} finding(s): {s['by_root_cause']}; {s['repeats']} repeat(s); "
              f"{s['escalations']} escalation(s), {s['escalations_open']} open")
        return 0

    if c == "forward":
        if not a.slice_name:
            lib.die("forward needs --slice (the slice that just closed)")
        rows = [r for r in findings(proj) if r["slice"] == str(a.slice_name)]
        by: dict[str, list[dict]] = {}
        for r in rows:
            by.setdefault(r["root_cause"], []).append(r)
        print(f"# Findings of slice {a.slice_name} to apply forward ({len(rows)})\n")
        for cause in sorted(by, key=lambda k: -len(by[k])):
            print(f"## {cause} ({len(by[cause])})")
            for r in by[cause]:
                print(f"- {r['id']} {r['where']}: {r['finding']} -> {r['decision']}")
            print()
        print("Forward step (knowledge-phase model, playbooks/implement.md §6): for each class above, search the "
              "sections of the slices not built yet for the same error. Fix them in ONE batched change request per "
              "artifact, citing these ids. Do not wait for the next slice to find them again.")
        return 0

    if c == "escalate":
        types = decision_types()
        if not (a.decision_type and a.question and a.actor):
            lib.die("escalate needs --decision-type, --question, --why and --actor")
        if len((a.why or "").strip()) < 40:
            lib.die("escalate needs --why: two or three plain sentences on why the owner must decide this (what the "
                    "thing is, what the plan says or misses, what each answer changes). The owner cannot answer a "
                    "question without it (owner 2026-12-08)")
        if types and a.decision_type not in types:
            lib.die(f"--decision-type must be one of {types} (governance_rules.json#decision_rights)")
        with lib.file_lock(proj / ".aeom" / "escalations.jsonl"):
            n = len(escalations(proj)) + 1
            rec = {"event": "raise", "id": f"ESC-{n:03d}", "ts": lib.utc_now(), "decision_type": a.decision_type,
                   "question": a.question, "why": a.why.strip(), "actor": a.actor}
            if (a.default or "").strip():
                rec["default"] = a.default.strip()
            lib.append_jsonl(proj / ".aeom" / "escalations.jsonl", rec)
        print(f"OK: ESC-{n:03d} raised ({a.decision_type}). This decision is the owner's: ask, and wait for the answer"
              + (f"; until then the default applies where the rules allow: {rec['default']}" if "default" in rec else ".")
              )
        return 0

    if c == "context":
        if not (a.id and len((a.why or "").strip()) >= 40 and a.actor):
            lib.die("context needs --id, --why (two or three plain sentences) and --actor")
        e = next((x for x in escalations(proj) if x["id"] == a.id), None)
        if e is None or not e["open"]:
            lib.die(f"{a.id} is not an open escalation")
        lib.append_jsonl(proj / ".aeom" / "escalations.jsonl", {
            "event": "context", "id": a.id, "ts": lib.utc_now(), "why": a.why.strip(), "actor": a.actor})
        print(f"OK: {a.id} context recorded; the owner board shows it at the next snapshot")
        return 0

    owner_of_record = str(lib.project_config(proj).get("owner") or "").strip()
    if c == "correct":
        if not (a.id and (a.owner or "").strip() and (a.reason or "").strip() and a.actor):
            lib.die("correct needs --id, --owner, --reason and --actor")
        e = next((x for x in escalations(proj) if x["id"] == a.id), None)
        if e is None or e["open"]:
            lib.die(f"{a.id} is not an answered escalation: nothing to correct")
        if owner_of_record and a.owner.strip() != owner_of_record:
            lib.die(f"the owner in .aeom/project.json is '{owner_of_record}'; a correction names that owner")
        lib.append_jsonl(proj / ".aeom" / "escalations.jsonl", {
            "event": "correct", "id": a.id, "ts": lib.utc_now(), "field": "owner", "was": e.get("by"),
            "owner": a.owner.strip(), "reason": a.reason.strip(), "actor": a.actor})
        print(f"OK: {a.id} owner corrected ({e.get('by')} -> {a.owner.strip()}); the answer itself is unchanged")
        return 0

    owner = (a.owner or owner_of_record).strip()
    if not (a.id and a.outcome and owner and len((a.said or "").strip()) >= 2):
        lib.die("answer needs --id, --outcome and --said \"<the owner's words>\" (--owner defaults to "
                ".aeom/project.json#owner)")
    if owner_of_record and owner != owner_of_record:
        lib.die(f"--owner '{owner}' is not the owner in .aeom/project.json ('{owner_of_record}'). Only the owner "
                f"answers an escalation; leave --owner out to use that name.")
    e = next((x for x in escalations(proj) if x["id"] == a.id), None)
    if e is None or not e["open"]:
        lib.die(f"{a.id} is not an open escalation")
    lib.append_jsonl(proj / ".aeom" / "escalations.jsonl", {
        "event": "answer", "id": a.id, "ts": lib.utc_now(), "outcome": a.outcome, "owner": owner,
        "said": a.said.strip()})
    print(f"OK: {a.id} answered ({a.outcome})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
