#!/usr/bin/env python3
"""report_metrics — compute AEOM health metrics (harness/metrics.json) deterministically.

Usage:
    python report_metrics.py [--workspace <dir>] [--project <slug>] [--json] [--save]

Scans <workspace> (default: parent of aeom/) for */.aeom/ledger.json. Computes,
per project and aggregate:
    post_freeze_discovery_rate, review_escape_rate, rework_ratio,
    time_to_freeze_days (median), evidence_quality_share, assumption_residue
and the build-quality metrics of AIP-aeom-core-007:
    evaluator_first_pass_rate, acceptance_must_passing_share, escaped_defects,
    stop_gate_escalations, discovery_root_causes
and the planning, speed and release metrics of AIP-aeom-core-011:
    plan_corrections_per_item, findings, scope_changes_after_freeze, build_hours_per_item, gate_minutes,
    red_gate_share, reuse_saved_minutes, flaky_runs, defects, change_classes,
    defects_and_gaps_per_100_items_after_release, owner_found_in_planning, escalations, repeat_mistakes
A discovery with no root_cause or found_by in its front-matter is classified from
aeom/knowledge/discovery_classification.json when it is listed there (frozen artifacts are not edited).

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


BUILD_KEYS = ["evaluator_first_pass_rate", "acceptance_must_passing_share", "escaped_defects",
              "stop_gate_escalations", "discovery_root_causes"]
KEYS_011 = ["plan_corrections_per_item", "findings", "scope_changes_after_freeze", "build_hours_per_item",
            "gate_minutes", "red_gate_share", "reuse_saved_minutes", "flaky_runs", "defects", "change_classes",
            "defects_and_gaps_per_100_items_after_release", "owner_found_in_planning", "escalations",
            "repeat_mistakes"]


def sidecar() -> dict:
    try:
        return lib.load_json(lib.aeom_root() / "knowledge" / "discovery_classification.json").get("discoveries", {})
    except Exception:  # noqa: BLE001
        return {}


def metrics_011(aeom_dir: Path, entries: list[dict]) -> dict:
    """AIP-aeom-core-011. None where the data does not exist yet."""
    import defects as defects_mod
    import findings as findings_mod
    proj = aeom_dir.parent
    out: dict = {k: None for k in KEYS_011}
    side = sidecar()
    discoveries, classes, planning_owner, repeats = 0, {}, 0, 0
    release_dg = 0
    seen: set[str] = set()
    for md in aeom_dir.rglob("*.md"):
        try:
            fm, _, _ = lib.split_frontmatter(md.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if not (fm and fm.get("artifact_type") == "discovery") or fm.get("artifact_id") in seen:
            continue
        seen.add(fm["artifact_id"])
        discoveries += 1
        extra = side.get(fm["artifact_id"], {})
        get = lambda k: fm.get(k) or extra.get(k) or ""  # noqa: E731
        cc = get("change_class") or "unclassified"
        classes[cc] = classes.get(cc, 0) + 1
        if get("found_by") == "owner" and get("found_in") == "planning":
            planning_owner += 1
        if get("found_in") == "release" and cc in {"defect", "gap"}:
            release_dg += 1
        if fm.get("matches_entry"):
            repeats += 1
    f = findings_mod.count(proj)
    out["findings"] = f if f["total"] else None
    out["repeat_mistakes"] = repeats + f["repeats"]
    out["owner_found_in_planning"] = planning_owner
    out["change_classes"] = dict(sorted(classes.items())) or None
    acc_ids = {e["artifact_id"] for e in entries if e["artifact_id"].startswith("ACC-")}
    out["scope_changes_after_freeze"] = sum(1 for e in entries if e["trigger"] == "raise_change_request"
                                            and (e["artifact_id"] in acc_ids or e["artifact_id"].startswith("PO-")))
    judged = must = passing = 0
    for acc in aeom_dir.rglob("acceptance.json"):
        try:
            suite = lib.load_json(acc)
        except Exception:  # noqa: BLE001
            continue
        judged = len(suite.get("status", {}))
        ids = [i["id"] for i in suite.get("items", []) if i.get("priority") == "must"]
        must = len(ids)
        passing = sum(bool(suite.get("status", {}).get(i, {}).get("passes")) for i in ids)
    change_requests = sum(1 for e in entries if e["trigger"] == "raise_change_request")
    if judged:
        out["plan_corrections_per_item"] = round((discoveries + f["total"] + change_requests) / judged, 2)
    hours = sum(float(s.get("hours") or 0) for s in lib.read_jsonl(aeom_dir / "evidence" / "sessions.jsonl"))
    if hours and passing:
        out["build_hours_per_item"] = round(hours / passing, 2)
    t = lib.read_jsonl(aeom_dir / "evidence" / "check_timings.jsonl")
    if t:
        ran = [r for r in t if not r.get("reused")]
        total = sum(float(r.get("duration_s") or 0) for r in ran)
        red = sum(float(r.get("duration_s") or 0) for r in ran if not r.get("pass"))
        out["gate_minutes"] = round(total / 60, 1)
        out["red_gate_share"] = round(red / total, 3) if total else None
        out["reuse_saved_minutes"] = round(sum(float(r.get("saved_s") or 0) for r in t if r.get("reused")) / 60, 1)
        out["flaky_runs"] = sum(1 for r in t if r.get("flaky"))
    ds = defects_mod.all_defects(proj)
    if ds:
        out["defects"] = {"open": sum(d["open"] for d in ds),
                          **{s: sum(d["severity"] == s for d in ds) for s in defects_mod.SEVERITIES},
                          "escaped": sum(d.get("found_by") in {"owner", "production"} for d in ds)}
        release_dg += sum(d.get("found_by") == "production" for d in ds)
    if must:
        out["defects_and_gaps_per_100_items_after_release"] = round(100 * release_dg / must, 1)
    es = findings_mod.escalations(proj)
    if es:
        closed = [e for e in es if not e["open"]]
        out["escalations"] = {"total": len(es), "open": len(es) - len(closed),
                              "approved_unchanged_share": round(sum(e.get("outcome") == "approved_unchanged"
                                                                    for e in closed) / len(closed), 3) if closed else None}
    return out


def build_metrics(aeom_dir: Path) -> dict:
    """AIP-aeom-core-007 build-quality metrics. None where the data does not exist yet."""
    out: dict = {k: None for k in BUILD_KEYS}
    log = aeom_dir / "evidence" / "acceptance_log.jsonl"
    if log.exists():
        first: dict[str, str] = {}
        for line in log.read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            first.setdefault(rec["item"], rec["verdict"])
        if first:
            out["evaluator_first_pass_rate"] = round(sum(v == "pass" for v in first.values()) / len(first), 3)
    for acc in aeom_dir.rglob("acceptance.json"):
        try:
            suite = lib.load_json(acc)
            must = [i["id"] for i in suite.get("items", []) if i.get("priority") == "must"]
            if must:
                ok = sum(bool(suite.get("status", {}).get(i, {}).get("passes")) for i in must)
                out["acceptance_must_passing_share"] = round(ok / len(must), 3)
        except Exception:  # noqa: BLE001
            pass
    causes: dict[str, int] = {}
    escaped = 0
    side = sidecar()
    for md in aeom_dir.rglob("*.md"):
        try:
            fm, _, _ = lib.split_frontmatter(md.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if fm and fm.get("artifact_type") == "discovery":
            extra = side.get(fm.get("artifact_id"), {})
            rc = fm.get("root_cause") or extra.get("root_cause") or "unclassified"
            causes[rc] = causes.get(rc, 0) + 1
            # AIP-011: a scope gap the owner finds while planning, or a new wish, did not escape the build loop
            found_in = fm.get("found_in") or extra.get("found_in")
            cc = fm.get("change_class") or extra.get("change_class")
            if (fm.get("found_by") or extra.get("found_by")) in {"owner", "production"} \
                    and found_in != "planning" and cc != "new_wish":
                escaped += 1
    if causes:
        out["discovery_root_causes"] = dict(sorted(causes.items()))
        out["escaped_defects"] = escaped
    ev = aeom_dir / "evidence"
    if ev.exists():
        out["stop_gate_escalations"] = len(list(ev.glob("stop-gate-red-*.json")))
    return out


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

    build = build_metrics(aeom_dir)

    return {
        **build,
        **metrics_011(aeom_dir, entries),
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
                      "time_to_freeze_days_median", "evidence_quality_share", "assumption_residue",
                      *BUILD_KEYS, *KEYS_011]:
                v = r[k]
                print(f"  {k:32s} {'n/a' if v is None else v}")
        print("\n(Interpretation and action rules: harness/metrics.json)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
