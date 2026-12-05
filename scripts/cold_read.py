#!/usr/bin/env python3
"""cold_read — record what a fresh implementer would have to guess, slice by slice (AIP-aeom-core-011).

    python cold_read.py record --project <dir> --slice <name> --questions <file.json> --actor <who>
    python cold_read.py status --project <dir> [--json]

Why: plan errors surface during the build as implementer findings (170 in the first 42% of one build). A cold
read moves them into planning. Before the specification freezes, a fresh implementer-class model reads one
slice's context pack (context_pack.py) with nothing else, and lists every question it would have to guess:
an ambiguity, a contradiction between artifacts, a missing rule, a command that cannot run. The planner fixes
the plan or records the answer, and this script records the outcome (playbooks/cold_read.md).

The questions file is a JSON list:
    [{"q": "...", "where": "SPEC §2 slice 1", "kind": "ambiguity|contradiction|missing|toolchain|other",
      "status": "open|answered|implementer_choice", "resolution": "what the plan now says, or why it is left open"}]
  answered            the plan was changed or already says it (give the place)
  implementer_choice  deliberately left to the implementer (say so, and why it is safe)

Readiness (build_session.py, aeom_rules >= 11) needs, for every slice (acceptance/slices.json, or one slice
"all"), a latest record with no open question, made against the current specification version and acceptance
suite hash. A plan that changed after its cold read needs a new one.
Evidence: .aeom/evidence/cold-read-<slice>-<UTC>.json, written only by this script.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib

KINDS = {"ambiguity", "contradiction", "missing", "toolchain", "other"}
STATUSES = {"open", "answered", "implementer_choice"}


def plan_identity(proj: Path) -> dict:
    """What a cold read was made against: the live specification versions and the sealed acceptance hash."""
    specs = {fm["artifact_id"]: str(fm.get("version")) for _, fm in lib.live_artifacts(proj, "specification")}
    acc = [fm for _, fm in lib.live_artifacts(proj, "acceptance_suite")]
    return {"specifications": specs, "suite_hash": (acc[0].get("suite_hash") or "") if acc else ""}


def slice_names(proj: Path) -> list[str]:
    for p in (proj / ".aeom").rglob("slices.json"):
        try:
            names = [str(k) for k in (lib.load_json(p).get("slices") or {})]
        except ValueError:
            names = []
        if names:
            return names
    return ["all"]


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.]+", "_", name).strip("_") or "slice"


def latest(proj: Path, name: str) -> dict | None:
    files = sorted((proj / ".aeom" / "evidence").glob(f"cold-read-{_safe(name)}-*.json"))
    for f in reversed(files):
        try:
            rec = lib.load_json(f)
        except ValueError:
            continue
        if rec.get("slice") == name:
            return {**rec, "_file": f.name}
    return None


def check(proj: Path) -> list[dict]:
    res: list[dict] = []
    now = plan_identity(proj)
    for name in slice_names(proj):
        rec = latest(proj, name)
        if rec is None:
            res.append({"level": "FAIL", "msg": f"cold read: slice '{name}' has none (playbooks/cold_read.md)"})
        elif rec.get("open", 0) > 0:
            res.append({"level": "FAIL", "msg": f"cold read: slice '{name}' has {rec['open']} open question(s) "
                                                f"({rec['_file']})"})
        elif rec.get("plan") != now:
            res.append({"level": "FAIL", "msg": f"cold read: the plan changed after slice '{name}' was read "
                                                f"({rec['_file']}) — read it again"})
        else:
            res.append({"level": "OK", "msg": f"cold read: slice '{name}' — {rec.get('total', 0)} question(s), "
                                              f"none open"})
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["record", "status"])
    ap.add_argument("--project", required=True)
    ap.add_argument("--slice", dest="slice_name")
    ap.add_argument("--questions")
    ap.add_argument("--actor")
    ap.add_argument("--json", dest="as_json", action="store_true")
    a = ap.parse_args()
    proj = Path(a.project).resolve()
    if not (proj / ".aeom" / "project.json").exists():
        lib.die(f"{proj} is not an AEOM project")
    if a.command == "status":
        return lib.report(check(proj), a.as_json)

    if not (a.slice_name and a.questions and a.actor):
        lib.die("record needs --slice, --questions and --actor")
    if a.slice_name not in slice_names(proj):
        lib.die(f"unknown slice '{a.slice_name}' (known: {slice_names(proj)})")
    try:
        qs = lib.load_json(a.questions)
    except Exception as e:  # noqa: BLE001
        lib.die(f"{a.questions}: not valid JSON ({e})")
    if not isinstance(qs, list):
        lib.die("the questions file is a JSON list (an empty list is a legal result)")
    for n, q in enumerate(qs, 1):
        if not isinstance(q, dict) or len(str(q.get("q", "")).strip()) < 5 or not str(q.get("where", "")).strip():
            lib.die(f"question {n}: needs 'q' and 'where'")
        if q.get("kind") not in KINDS or q.get("status") not in STATUSES:
            lib.die(f"question {n}: kind must be one of {sorted(KINDS)}, status one of {sorted(STATUSES)}")
        if q["status"] != "open" and len(str(q.get("resolution", "")).strip()) < 5:
            lib.die(f"question {n}: a closed question says how it was resolved")
    rec = {"slice": a.slice_name, "at": lib.utc_now(), "actor": a.actor, "plan": plan_identity(proj),
           "total": len(qs), "open": sum(q["status"] == "open" for q in qs),
           "by_kind": {k: sum(q["kind"] == k for q in qs) for k in sorted(KINDS) if any(q["kind"] == k for q in qs)},
           "questions": qs}
    path = lib.evidence_dir(proj) / f"cold-read-{_safe(a.slice_name)}-{lib.stamp()}.json"
    path.write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"OK: cold read of slice '{a.slice_name}' recorded: {rec['total']} question(s), {rec['open']} open "
          f"({path.relative_to(proj)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
