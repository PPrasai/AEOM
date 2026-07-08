#!/usr/bin/env python3
"""report_metrics — compute AEOM health metrics (harness/metrics.json) deterministically.

Usage:
    python report_metrics.py [--workspace <dir>] [--project <slug>] [--json] [--save]

Scans <workspace> (default: parent of aeom/) for */.aeom/ledger.json. Computes,
per project and aggregate:
    post_freeze_discovery_rate, review_escape_rate, rework_ratio,
    time_to_freeze_days (median), evidence_quality_share, assumption_residue

--save writes the report to <project>/.aeom/metrics/<utc-date>.json.
Exit code: 0 (reporting tool — thresholds are judged by governance, not here).
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib

TAG_RE = re.compile(r"\[(E[1-4]|A)\]")
FROZEN_PLUS = {"frozen", "implemented", "verified", "superseded"}


def project_metrics(aeom_dir: Path) -> dict:
    ledger = lib.load_json(aeom_dir / "ledger.json")
    entries = ledger["entries"]

    frozen_ids, verified_ids = set(), set()
    first_seen, first_freeze = {}, {}
    n_change_req = n_revreq = n_first_submits = 0
    change_req_on_verified = 0
    submitted_once = set()
    state_now: dict[str, str] = {}

    for e in entries:
        aid, ts = e["artifact_id"], e["timestamp"]
        first_seen.setdefault(aid, ts)
        if e["to_state"] == "frozen" and aid not in first_freeze:
            first_freeze[aid] = ts
        if e["to_state"] == "frozen":
            frozen_ids.add(aid)
        if e["to_state"] == "verified":
            verified_ids.add(aid)
        if e["trigger"] == "raise_change_request":
            n_change_req += 1
            if state_now.get(aid) == "verified":
                change_req_on_verified += 1
        if e["trigger"] == "revision_requested":
            n_revreq += 1
        if e["trigger"] == "submit_for_review" and aid not in submitted_once:
            submitted_once.add(aid)
            n_first_submits += 1
        state_now[aid] = e["to_state"]

    def days(a: str, b: str) -> float:
        pa = datetime.datetime.fromisoformat(a)
        pb = datetime.datetime.fromisoformat(b)
        return (pb - pa).total_seconds() / 86400.0

    ttf = [days(first_seen[a], first_freeze[a]) for a in first_freeze if a in first_seen]

    # Evidence tags in frozen+ artifacts (body text scan)
    tag_counts = {"E1": 0, "E2": 0, "E3": 0, "E4": 0, "A": 0}
    for md in aeom_dir.rglob("*.md"):
        fm, _, body = lib.split_frontmatter(md.read_text(encoding="utf-8"))
        if fm and fm.get("state") in FROZEN_PLUS:
            for t in TAG_RE.findall(body):
                tag_counts[t] += 1
    total_tags = sum(tag_counts.values())
    e12 = tag_counts["E1"] + tag_counts["E2"]

    return {
        "project": ledger["project"],
        "artifacts_tracked": len(first_seen),
        "post_freeze_discovery_rate": round(n_change_req / len(frozen_ids), 3) if frozen_ids else None,
        "review_escape_rate": round(change_req_on_verified / len(verified_ids), 3) if verified_ids else None,
        "rework_ratio": round(n_revreq / n_first_submits, 3) if n_first_submits else None,
        "time_to_freeze_days_median": round(statistics.median(ttf), 3) if ttf else None,
        "evidence_quality_share": round(e12 / total_tags, 3) if total_tags else None,
        "assumption_residue": tag_counts["A"],
        "tag_counts": tag_counts,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", default=None)
    ap.add_argument("--project", default=None)
    ap.add_argument("--json", dest="as_json", action="store_true")
    ap.add_argument("--save", action="store_true")
    args = ap.parse_args()

    workspace = Path(args.workspace) if args.workspace else lib.aeom_root().parent
    reports = []
    for ledger_file in sorted(workspace.glob("*/.aeom/ledger.json")):
        aeom_dir = ledger_file.parent
        if args.project and aeom_dir.parent.name != args.project:
            continue
        rep = project_metrics(aeom_dir)
        reports.append(rep)
        if args.save:
            out_dir = aeom_dir / "metrics"
            out_dir.mkdir(exist_ok=True)
            stamp = datetime.date.today().isoformat()
            (out_dir / f"{stamp}.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")

    if not reports:
        print(f"No project ledgers found under {workspace}")
        return 0

    if args.as_json:
        print(json.dumps(reports, indent=2))
    else:
        for r in reports:
            print(f"\nProject: {r['project']}  ({r['artifacts_tracked']} artifacts)")
            for k in ["post_freeze_discovery_rate", "review_escape_rate", "rework_ratio",
                      "time_to_freeze_days_median", "evidence_quality_share", "assumption_residue"]:
                v = r[k]
                print(f"  {k:32s} {'n/a' if v is None else v}")
        print("\n(Interpretation and action rules: harness/metrics.json)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
