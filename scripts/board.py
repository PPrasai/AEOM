#!/usr/bin/env python3
"""board — the owner board: one private claude.ai page with every project's work in progress, and the owner's
instructions to the orchestrators.

    python board.py snapshot --project <dir> [--step "<what runs now>"] [--stage "<name>"] [--pct 74] [--eta "1.5-2.5 d"]
                             [--orchestrator <who>] [--note "<one line>"]
    python board.py roadmap  --project <dir> --id <id> [--title …] [--state done|now|next|later] [--pct n] [--eta …]
                             [--weight w]
    python board.py ack      --project <dir> --id <intervention id> --said "<owner's words>" --action "<what you did>"
                             --actor <who> [--status acked|done|declined]
    python board.py polled   --project <dir>
    python board.py due      --project <dir> [--minutes 30]
    python board.py where

The page lives on claude.ai, so only the agent can reach it (the claude-artifacts tools, never this script). This
script prepares what the agent sends and keeps the trail in the project:

- `snapshot` builds the project's status document from the project's own state: the build session (number,
  elapsed hours less pauses, paused for, delegated sprint), build hours from evidence/sessions.jsonl, acceptance
  must-items passing, open escalations (the owner's questions), open blocker and major defects, the last CI
  result, and the roadmap. The orchestrator adds its step, stage name, stage % and ETA, which the page labels as its estimate. The
  snapshot computes `project_pct`: the roadmap items averaged by `--weight` (default 1; 0 = not counted, e.g. a
  hotfix or a setup stage), done = 100, null when no item has weight.
  Prints the JSON; the agent writes it with db_write to `projects/<project>` on the board, and keeps step, % and
  ETA from the last snapshot when they are not given.
- `roadmap` keeps .aeom/board/roadmap.json: the slices or phases, each done, now, next or later.
- `ack` records the owner's intervention and what was done about it in .aeom/board/interventions.jsonl (the trail
  stays with the project, whatever happens to the page). Then the agent sets the intervention's status on the
  board.
- `polled` notes that the inbox was read; `due` exits 1 when it was not read for --minutes (the Stop hook reminds).
- `where` prints the board's slug and url from <workspace>/.aeom-board.json.

Playbook: playbooks/owner_board.md.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib  # noqa: E402

WORKSPACE = Path(__file__).resolve().parent.parent.parent
CONFIG = Path(os.environ["AEOM_BOARD_CONFIG"]) if os.environ.get("AEOM_BOARD_CONFIG") else WORKSPACE / ".aeom-board.json"
STATES = ("done", "now", "next", "later")


def bdir(proj: Path) -> Path:
    d = proj / ".aeom" / "board"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _hours_since(iso: str | None) -> float | None:
    try:
        return (_now() - datetime.datetime.fromisoformat(iso)).total_seconds() / 3600 if iso else None
    except ValueError:
        return None


def session_part(proj: Path) -> dict:
    s = lib.load_json(proj / ".aeom" / "build_session.json") if (proj / ".aeom" / "build_session.json").exists() else {}
    done_h = sum(float(r.get("hours") or 0) for r in lib.read_jsonl(lib.evidence_dir(proj) / "sessions.jsonl"))
    out = {"number": s.get("session_count"), "active": bool(s.get("active")), "started": s.get("started"),
           "model": s.get("model"), "build_hours_done": round(done_h, 1)}
    if s.get("started") and not s.get("ended"):
        h = _hours_since(s["started"]) or 0.0
        h -= float(s.get("paused_s") or 0) / 3600
        if s.get("paused"):
            h -= _hours_since(s["paused"].get("at")) or 0.0
        out["elapsed_h"] = round(max(h, 0.0), 1)
    if s.get("paused"):
        out["paused_for"] = s["paused"].get("for")
    if s.get("delegated"):
        out["delegated_sprint"] = s["delegated"].get("sprint")
    return out


def acceptance_part(proj: Path) -> dict | None:
    try:
        import acceptance
        found = acceptance.find_acc(proj)
        if not found:
            return None
        suite = lib.load_json(acceptance.suite_path(*found))
        s = acceptance.summarize(suite, None, False)
        return {"must_passing": s["must_passing"], "must_total": s["must_total"]}
    except (Exception, SystemExit):  # noqa: BLE001  (a project before AIP-007 has no suite)
        return None


def waiting_part(proj: Path) -> list[dict]:
    import findings
    return [{"id": e["id"], "question": e.get("question", ""), "why": e.get("why"), "since": e.get("ts"),
             "decision_type": e.get("decision_type"), "default": e.get("default")}
            for e in findings.escalations(proj) if e.get("open")]


def blockers_part(proj: Path) -> list[dict]:
    import defects
    return [{"id": d["id"], "severity": d.get("severity"), "title": d.get("title", "")}
            for d in defects.open_defects(proj) if d.get("severity") in ("blocker", "major")]


def ci_part(proj: Path) -> dict | None:
    p = proj / ".aeom" / "impact" / "ci_state.json"
    if not p.exists():
        return None
    st = lib.load_json(p)
    return {"sha": (st.get("last_checked") or "")[:7], "failed": len(st.get("failed") or [])}


def cmd_snapshot(proj: Path, a: argparse.Namespace) -> int:
    prev_p = bdir(proj) / "snapshot.json"
    prev = lib.load_json(prev_p) if prev_p.exists() else {}
    pj = lib.load_json(proj / ".aeom" / "project.json")
    est = dict(prev.get("estimate") or {})
    for k in ("step", "stage", "pct", "eta", "orchestrator", "note"):
        v = getattr(a, k)
        if v is not None:
            est[k] = v
    if a.pct is not None or a.step is not None or a.eta is not None or a.stage is not None:
        est["at"] = lib.utc_now()
    if est.get("pct") is not None and not 0 <= float(est["pct"]) <= 100:
        lib.die("--pct is 0..100")
    rm = bdir(proj) / "roadmap.json"
    items = lib.load_json(rm).get("items", []) if rm.exists() else []
    doc = {"project": pj.get("project", proj.name), "owner": pj.get("owner"), "profile": pj.get("profile"),
           "session": session_part(proj), "acceptance": acceptance_part(proj), "waiting": waiting_part(proj),
           "blockers": blockers_part(proj), "ci": ci_part(proj),
           "roadmap": items, "project_pct": project_pct(items),
           "estimate": est, "updated": lib.utc_now()}
    lib.write_json_atomic(prev_p, doc)
    cfg = lib.load_json(CONFIG) if CONFIG.exists() else {}
    print(json.dumps({"board": cfg.get("slug"), "path": f"projects/{_slug(doc['project'])}", "data": doc}, indent=1))
    return 0


def project_pct(items: list[dict]) -> float | None:
    """Roadmap items averaged by weight (default 1; 0 = not counted); done = 100. None when nothing has weight."""
    w = tot = 0.0
    for x in items:
        wt = float(x.get("weight", 1))
        if wt <= 0:
            continue
        v = 100.0 if x.get("state") == "done" else min(max(float(x.get("pct") or 0), 0.0), 100.0)
        w, tot = w + wt, tot + wt * v
    return round(tot / w, 1) if w > 0 else None


def _slug(name: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "-" for c in name.lower()).strip("-") or "project"


def cmd_roadmap(proj: Path, a: argparse.Namespace) -> int:
    p = bdir(proj) / "roadmap.json"
    rm = lib.load_json(p) if p.exists() else {"items": []}
    it = next((x for x in rm["items"] if x["id"] == a.id), None)
    if it is None:
        if not a.title:
            lib.die(f"{a.id} is new: give --title")
        it = {"id": a.id, "title": a.title, "state": "later"}
        rm["items"].append(it)
    if a.weight is not None and a.weight < 0:
        lib.die("--weight is 0 or more (0 = not counted)")
    for k in ("title", "state", "pct", "eta", "weight"):
        if getattr(a, k) is not None:
            it[k] = getattr(a, k)
    if a.state == "done":
        it["pct"], it["done_at"] = 100, lib.utc_now()
    lib.write_json_atomic(p, rm)
    print(f"OK: {a.id} {it['state']}" + (f" {it['pct']}%" if it.get("pct") is not None else ""))
    return 0


def cmd_ack(proj: Path, a: argparse.Namespace) -> int:
    lib.append_jsonl(bdir(proj) / "interventions.jsonl",
                     {"ts": lib.utc_now(), "id": a.id, "said": a.said, "action": a.action, "status": a.status,
                      "actor": a.actor})
    (bdir(proj) / "last_poll").write_text(lib.utc_now(), encoding="utf-8")
    print(f"OK: {a.id} {a.status}. Now set it on the board: db_write merge interventions/{a.id} "
          f"{{status: '{a.status}', ack: <what you did>, ack_at: <now>, ack_by: '{a.actor}'}}")
    return 0


def last_poll(proj: Path) -> str | None:
    p = proj / ".aeom" / "board" / "last_poll"
    return p.read_text(encoding="utf-8").strip() if p.exists() else None


def poll_due(proj: Path, minutes: float = 30) -> bool:
    """True when this workspace has a board and the project's inbox was not read for `minutes`."""
    if not CONFIG.exists():
        return False
    h = _hours_since(last_poll(proj))
    return h is None or h * 60 >= minutes


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    s = sub.add_parser("snapshot")
    s.add_argument("--step")
    s.add_argument("--stage", help="name of the stage the %% is for")
    s.add_argument("--pct", type=float, help="%% of the current stage")
    s.add_argument("--eta")
    s.add_argument("--orchestrator")
    s.add_argument("--note")
    r = sub.add_parser("roadmap")
    r.add_argument("--id", required=True)
    r.add_argument("--title")
    r.add_argument("--state", choices=STATES)
    r.add_argument("--pct", type=float)
    r.add_argument("--eta")
    r.add_argument("--weight", type=float, help="share of the project, 0 = not counted")
    k = sub.add_parser("ack")
    k.add_argument("--id", required=True)
    k.add_argument("--said", required=True, help="the owner's words, as written on the board")
    k.add_argument("--action", required=True)
    k.add_argument("--actor", required=True)
    k.add_argument("--status", choices=("acked", "done", "declined"), default="acked")
    sub.add_parser("polled")
    d = sub.add_parser("due")
    d.add_argument("--minutes", type=float, default=30)
    sub.add_parser("where")
    for p in (s, r, k, sub.choices["polled"], d):
        p.add_argument("--project", required=True)
    a = ap.parse_args()
    if a.command == "where":
        if not CONFIG.exists():
            lib.die(f"no board yet: {CONFIG} is missing")
        print(json.dumps(lib.load_json(CONFIG), indent=1))
        return 0
    proj = Path(a.project).resolve()
    if not (proj / ".aeom" / "project.json").exists():
        lib.die(f"{proj} is not an AEOM project")
    if a.command == "snapshot":
        return cmd_snapshot(proj, a)
    if a.command == "roadmap":
        return cmd_roadmap(proj, a)
    if a.command == "ack":
        return cmd_ack(proj, a)
    if a.command == "polled":
        (bdir(proj) / "last_poll").write_text(lib.utc_now(), encoding="utf-8")
        print("OK: inbox read")
        return 0
    if poll_due(proj, a.minutes):
        print(f"DUE: the owner board was last read {last_poll(proj) or 'never'}")
        return 1
    print("OK: read recently" if CONFIG.exists() else "OK: no board in this workspace")
    return 0


if __name__ == "__main__":
    sys.exit(main())
