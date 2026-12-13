#!/usr/bin/env python3
"""knowledge — the Knowledge Manager's tool: curated entries, a cheap index, context packs (AIP-aeom-core-011).

Any agent proposes; only the Knowledge Manager writes; only the owner promotes an entry to a rule.

    python knowledge.py propose   --claim "<one sentence>" --type engineering|product|domain|user_evidence|process
                                  --evidence <project>:<ref> [--evidence …] --by <actor>
                                  [--phase plan,implement,review,evaluate] [--domain postgres,offline-sync]
                                  [--applies "<where it applies>"] [--not "<where it does not>"]
                                  [--from DEF-001|ESC-001|IF-001|IN-001 [--project <slug>]]   # the finding it came from
    python knowledge.py lessons-due --project <dir>                 # old owner/production defects and intakes with no lesson
    python knowledge.py proposals                                   # open proposals
    python knowledge.py curate    --proposal KP-0001 (--accept | --reject --why "<reason>" | --merge-into KE-0001)
                                  --actor knowledge-manager [--recheck-days 180]
    python knowledge.py promote   --entry KE-0001 --owner "<name>" --said "<the owner's words>"
    python knowledge.py contradict --entry KE-0001 --evidence <project>:<ref> --note "<what happened>" --by <actor>
    python knowledge.py pack      --phase <phase> [--domain a,b] [--project <slug>] [--limit 12] [--by <actor>]
    python knowledge.py cite      --entry KE-0001 --project <slug> --phase <phase> --by <actor> [--outcome applied|wrong]
    python knowledge.py expire-check [--today YYYY-MM-DD]
    python knowledge.py report    [--since YYYY-MM-DD]
    python knowledge.py index                                       # regenerate knowledge/ENTRIES.md
    python knowledge.py import-gotchas                              # one entry per gotcha-pack line, once

Entry: claim, type, status (hypothesis | observed_once | confirmed | rule | expired | merged), evidence
(project + reference), sample size (the number of distinct projects in the evidence, computed), scope (where it
applies and where it does not), tags (phase, domain), re-check date, usage (who cited it, when).

An owner or production defect, and a gap or new wish after release, must name its lesson (defects.py add,
findings.py intake): `--lesson KP-…` or `--no-lesson "<why planning could not have foreseen it>"`.
How to write the lesson: playbooks/knowledge.md, "Lessons from the owner's findings".

Guardrails enforced here:
  * an entry backed by one project stays `observed_once` and cannot become a rule (promote refuses);
  * a contradicted entry is flagged with the evidence, never silently edited;
  * an entry not cited during two re-check cycles is proposed for expiry (expire-check), never dropped silently;
  * `pack` returns at most --limit entries for one phase: agents read the pack, never the whole base.

Files (under aeom/knowledge/, or --knowledge-dir): entries.json (the base), proposals.jsonl (the queue),
usage.jsonl (retrievals and citations; local to a workspace, not published), ENTRIES.md (the index).
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib

TYPES = ["engineering", "product", "domain", "user_evidence", "process"]
RANK = {"rule": 0, "confirmed": 1, "observed_once": 2, "hypothesis": 3}
LIVE = set(RANK)
REF_RE = re.compile(r"\b(?:DIS|SPK|CON|AS|TOR|PO|SPEC|ACC|AIP)-([a-z0-9]+(?:-[a-z0-9]+)*)-\d{3,}")


LESSON_RE = re.compile(r"^K[PE]-\d{4,}$")
LESSON_SOURCES = {"owner", "production"}


def lesson_fields(kdir: Path | None, lesson: str | None, no_lesson: str | None, source_id: str, project: str,
                  what: str) -> dict:
    """The lesson link of an owner or production defect, a gap or a new wish; dies with the command to run first."""
    lesson, no_lesson = (lesson or "").strip(), (no_lesson or "").strip()
    if lesson and no_lesson:
        lib.die("give --lesson or --no-lesson, not both")
    if lesson:
        base = Base(kdir or lib.aeom_root() / "knowledge")
        known = set(base.proposals()) | {e["id"] for e in base.data["entries"]}
        if not LESSON_RE.match(lesson) or lesson not in known:
            lib.die(f"--lesson {lesson} is not a proposal or an entry in {base.dir}. Propose it first: "
                    f"knowledge.py propose --from {source_id} --project {project} ...")
        return {"lesson": lesson}
    if no_lesson:
        if len(no_lesson) < 20:
            lib.die("--no-lesson needs at least 20 characters: why planning could not have foreseen this")
        return {"no_lesson": no_lesson}
    lib.die(f"{what} is a learning opportunity for the planner (owner 2026-12-12). Record the lesson first:\n"
            f"  python aeom/scripts/knowledge.py propose --from {source_id} --project {project} --claim \"<the question "
            f"a planner should have asked>\" --type product --phase plan --evidence {project}:{source_id} --by <you>\n"
            f"then repeat this command with --lesson KP-NNNN. If planning really could not have foreseen it: "
            f"--no-lesson \"<why, at least 20 characters>\". How to write it: playbooks/knowledge.md.")


def lessons_due(proj: Path, base: Base) -> list[tuple[str, str]]:
    """Owner/production defects and intakes with neither a lesson nor a reason, and no proposal made from them."""
    keys = {proj.name, str(lib.project_config(proj).get("project") or proj.name)}
    covered = {p["from"] for p in base.proposals().values() if p.get("from")
               and (p.get("from_project") in keys or any(x.get("project") in keys for x in p.get("evidence", [])))}
    due = []
    seen: dict[str, dict] = {}
    for e in lib.read_jsonl(proj / ".aeom" / "defects.jsonl"):
        if e.get("event") == "open":
            seen[e["id"]] = e
    for did, e in seen.items():
        if e.get("found_by") in LESSON_SOURCES and not (e.get("lesson") or e.get("no_lesson")) and did not in covered:
            due.append((did, f"[{e.get('found_by')}] {e.get('title', '')}"))
    for e in lib.read_jsonl(proj / ".aeom" / "findings.jsonl"):
        if e.get("event") == "intake" and not (e.get("lesson") or e.get("no_lesson")) and e["id"] not in covered:
            due.append((e["id"], f"[{e.get('kind')}] {e.get('what', '')}"))
    return due


class Base:
    def __init__(self, d: Path):
        self.dir = d
        self.entries_path = d / "entries.json"
        self.proposals_path = d / "proposals.jsonl"
        self.usage_path = d / "usage.jsonl"
        try:
            self.data = lib.load_json(self.entries_path)
        except Exception:  # noqa: BLE001
            self.data = {"version": 1, "entries": []}

    def save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        lib.write_json_atomic(self.entries_path, self.data)

    def entry(self, eid: str) -> dict:
        for e in self.data["entries"]:
            if e["id"] == eid:
                return e
        lib.die(f"unknown entry {eid}")

    def next_id(self) -> str:
        n = max([int(e["id"].split("-")[1]) for e in self.data["entries"]] or [0]) + 1
        return f"KE-{n:04d}"

    def proposals(self) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for ev in lib.read_jsonl(self.proposals_path):
            if ev.get("event") == "propose":
                out[ev["id"]] = {**ev, "open": True}
            elif ev.get("event") == "decide" and ev.get("id") in out:
                out[ev["id"]].update(open=False, decision=ev.get("decision"), decided_by=ev.get("actor"))
        return out


def sample_size(e: dict) -> int:
    return len({x["project"] for x in e.get("evidence", []) if x.get("project")})


def status_for(e: dict) -> str:
    n = sample_size(e)
    return "confirmed" if n >= 2 else ("observed_once" if n == 1 else "hypothesis")


def parse_evidence(items: list[str]) -> list[dict]:
    out = []
    for raw in items or []:
        if ":" not in raw:
            lib.die(f"--evidence '{raw}': write <project>:<reference>, e.g. gymkhata:DIS-gymkhata-002")
        proj, ref = raw.split(":", 1)
        out.append({"project": proj.strip(), "ref": ref.strip()})
    return out


def csv(v: str | None) -> list[str]:
    return sorted({x.strip() for x in (v or "").split(",") if x.strip()})


def today(a) -> datetime.date:
    return datetime.date.fromisoformat(a.today) if getattr(a, "today", None) else datetime.date.today()


def cited_since(base: Base, eid: str, since: str) -> bool:
    return any(u.get("event") == "cite" and u.get("entry") == eid and str(u.get("ts", ""))[:10] >= since
               for u in lib.read_jsonl(base.usage_path))


def line(e: dict) -> str:
    scope = e.get("scope") or {}
    extra = f" Applies: {scope['applies']}." if scope.get("applies") else ""
    extra += f" Not: {scope['not']}." if scope.get("not") else ""
    flag = " [CONTRADICTED]" if e.get("contradicted_by") else ""
    n = sample_size(e)
    return f"{e['id']} [{e['status']}, {n} project{'s' if n != 1 else ''}]{flag} {e['claim']}{extra}"


def select(base: Base, phase: str | None, domains: list[str], limit: int) -> list[dict]:
    rows = []
    for e in base.data["entries"]:
        if e["status"] not in LIVE:
            continue
        tags = e.get("tags") or {}
        if phase and tags.get("phase") and phase not in tags["phase"]:
            continue
        if domains and tags.get("domain") and not set(domains) & set(tags["domain"]):
            continue
        specific = bool(domains and set(domains) & set(tags.get("domain") or []))
        rows.append((RANK[e["status"]], 0 if specific else 1, -sample_size(e), e["id"], e))
    return [r[-1] for r in sorted(rows, key=lambda r: r[:4])[:limit]]


def write_index(base: Base) -> Path:
    out = ["# Knowledge entries", "",
           "> Generated by `python aeom/scripts/knowledge.py index` from `entries.json`. Do not edit by hand.",
           "> Agents read a pack (`knowledge.py pack --phase …`), not this file. Role: `playbooks/knowledge.md`.", "",
           "| Id | Status | Projects | Type | Phase | Domain | Claim | Re-check |", "|---|---|---|---|---|---|---|---|"]
    for e in sorted(base.data["entries"], key=lambda e: (RANK.get(e["status"], 9), e["id"])):
        t = e.get("tags") or {}
        claim = e["claim"].replace("|", "\\|")
        out.append(f"| {e['id']} | {e['status']}{' ⚠' if e.get('contradicted_by') else ''} | {sample_size(e)} | "
                   f"{e['type']} | {', '.join(t.get('phase') or [])} | {', '.join(t.get('domain') or [])} | "
                   f"{claim} | {e.get('recheck') or ''} |")
    p = base.dir / "ENTRIES.md"
    p.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    return p


def new_entry(base: Base, claim: str, typ: str, evidence: list[dict], tags: dict, scope: dict,
              recheck_days: int, source: str, day: datetime.date) -> dict:
    e = {"id": base.next_id(), "claim": claim.strip(), "type": typ, "evidence": evidence, "tags": tags,
         "scope": scope, "created": day.isoformat(), "updated": day.isoformat(),
         "recheck": (day + datetime.timedelta(days=recheck_days)).isoformat(), "recheck_days": recheck_days,
         "recheck_misses": 0, "source": source}
    e["status"] = status_for(e)
    base.data["entries"].append(e)
    return e


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["propose", "proposals", "lessons-due", "curate", "promote", "contradict", "pack", "cite",
                                        "expire-check", "report", "index", "import-gotchas"])
    ap.add_argument("--knowledge-dir", default=None)
    ap.add_argument("--claim")
    ap.add_argument("--type", dest="typ", choices=TYPES)
    ap.add_argument("--evidence", action="append", default=[])
    ap.add_argument("--by")
    ap.add_argument("--actor")
    ap.add_argument("--phase")
    ap.add_argument("--domain")
    ap.add_argument("--applies", default="")
    ap.add_argument("--not", dest="not_", default="")
    ap.add_argument("--from", dest="from_id", help="propose: the finding this lesson came from (DEF-, ESC-, IF- or IN- id)")
    ap.add_argument("--proposal")
    ap.add_argument("--accept", action="store_true")
    ap.add_argument("--reject", action="store_true")
    ap.add_argument("--why", default="")
    ap.add_argument("--merge-into")
    ap.add_argument("--recheck-days", type=int, default=180)
    ap.add_argument("--entry")
    ap.add_argument("--owner")
    ap.add_argument("--said")
    ap.add_argument("--note", default="")
    ap.add_argument("--project")
    ap.add_argument("--limit", type=int, default=12)
    ap.add_argument("--outcome", choices=["applied", "wrong"], default="applied")
    ap.add_argument("--today")
    ap.add_argument("--since")
    ap.add_argument("--json", dest="as_json", action="store_true")
    a = ap.parse_args()
    base = Base(Path(a.knowledge_dir) if a.knowledge_dir else lib.aeom_root() / "knowledge")
    day = today(a)
    c = a.command

    if c == "propose":
        if not (a.claim and a.typ and a.by):
            lib.die("propose needs --claim, --type and --by (and --evidence unless it is a hypothesis)")
        n = len(base.proposals()) + 1
        rec = {"event": "propose", "id": f"KP-{n:04d}", "ts": lib.utc_now(), "kind": "entry", "claim": a.claim.strip(),
               "type": a.typ, "evidence": parse_evidence(a.evidence), "by": a.by,
               "tags": {"phase": csv(a.phase), "domain": csv(a.domain)},
               "scope": {"applies": a.applies.strip(), "not": a.not_.strip()}}
        if (a.from_id or "").strip():
            if not re.match(r"^(DEF|ESC|IF|IN)-\d+$", a.from_id.strip()):
                lib.die("--from names a finding: DEF-001, ESC-001, IF-001 or IN-001")
            rec["from"] = a.from_id.strip()
            if a.project:
                rec["from_project"] = a.project
        lib.append_jsonl(base.proposals_path, rec)
        print(f"OK: {rec['id']} proposed. The Knowledge Manager curates it (knowledge.py curate).")
        return 0

    if c == "proposals":
        rows = [p for p in base.proposals().values() if p["open"]]
        if a.as_json:
            print(json.dumps(rows, indent=2, ensure_ascii=False))
        else:
            for p in rows:
                what = p.get("claim") or f"expire {p.get('entry')}: {p.get('why', '')}"
                print(f"  {p['id']} ({p.get('kind')}, by {p.get('by')}): {what}")
            print(f"RESULT: {len(rows)} open proposal(s)")
        return 0

    if c == "lessons-due":
        if not a.project:
            lib.die("lessons-due needs --project <dir>")
        proj = Path(a.project).resolve()
        if not (proj / ".aeom" / "project.json").exists():
            lib.die(f"{proj} is not an AEOM project")
        due = lessons_due(proj, base)
        for i, what in due:
            print(f"  {i} {what}")
            print(f"      knowledge.py propose --from {i} --project {proj.name} --claim \"<the question a planner should "
                  f"have asked>\" ...")
        print(f"RESULT: {len(due)} owner or production finding(s) without a lesson (a report; no gate reads it)")
        return 0

    if c == "curate":
        if not a.proposal or not a.actor or sum([a.accept, a.reject, bool(a.merge_into)]) != 1:
            lib.die("curate needs --proposal, --actor and exactly one of --accept, --reject, --merge-into")
        p = base.proposals().get(a.proposal)
        if p is None or not p["open"]:
            lib.die(f"{a.proposal} is not an open proposal")
        decision = "rejected"
        if a.reject:
            if len(a.why.strip()) < 5:
                lib.die("--reject needs --why")
        elif p.get("kind") == "expire":
            e = base.entry(p["entry"])
            if e["status"] == "rule":
                lib.die(f"{e['id']} is a rule: the owner retires a rule (an AIP), not the Knowledge Manager")
            e.update(status="expired", updated=day.isoformat())
            decision = f"expired {e['id']}"
        elif a.merge_into:
            e = base.entry(a.merge_into)
            have = {(x["project"], x["ref"]) for x in e["evidence"]}
            e["evidence"] += [x for x in p.get("evidence", []) if (x["project"], x["ref"]) not in have]
            if e["status"] != "rule":
                e["status"] = status_for(e)
            e["updated"] = day.isoformat()
            decision = f"merged into {e['id']}"
        else:
            e = new_entry(base, p["claim"], p["type"], p.get("evidence", []), p.get("tags") or {},
                          p.get("scope") or {}, a.recheck_days, p["id"], day)
            decision = f"accepted as {e['id']} ({e['status']})"
        base.save()
        lib.append_jsonl(base.proposals_path, {"event": "decide", "id": p["id"], "ts": lib.utc_now(),
                                               "decision": decision, "why": a.why, "actor": a.actor})
        write_index(base)
        print(f"OK: {p['id']} {decision}")
        return 0

    if c == "promote":
        if not (a.entry and (a.owner or "").strip() and len((a.said or "").strip()) >= 2):
            lib.die("promote needs --entry, --owner and --said \"<the owner's own words>\": only the owner makes a rule")
        e = base.entry(a.entry)
        if e["status"] not in LIVE:
            lib.die(f"{e['id']} is {e['status']}")
        if sample_size(e) < 2:
            lib.die(f"{e['id']} rests on {sample_size(e)} project(s): an entry from one project stays "
                    f"'observed once' and cannot become a rule")
        if e.get("contradicted_by"):
            lib.die(f"{e['id']} is flagged as contradicted: settle that before making it a rule")
        e.update(status="rule", updated=day.isoformat(),
                 promoted={"by": a.owner.strip(), "said": a.said.strip(), "at": lib.utc_now()})
        base.save()
        write_index(base)
        print(f"OK: {e['id']} is now a rule (approved by {a.owner.strip()})")
        return 0

    if c == "contradict":
        if not (a.entry and a.evidence and a.by and len(a.note.strip()) >= 5):
            lib.die("contradict needs --entry, --evidence, --note and --by")
        e = base.entry(a.entry)
        e.setdefault("contradicted_by", []).append({"evidence": parse_evidence(a.evidence), "note": a.note.strip(),
                                                    "by": a.by, "at": lib.utc_now()})
        e["updated"] = day.isoformat()
        base.save()
        write_index(base)
        print(f"OK: {e['id']} flagged as contradicted. It stays as written until the Knowledge Manager settles it.")
        return 0

    if c == "pack":
        if not a.phase:
            lib.die("pack needs --phase")
        rows = select(base, a.phase, csv(a.domain), a.limit)
        lib.append_jsonl(base.usage_path, {"event": "retrieve", "ts": lib.utc_now(), "phase": a.phase,
                                           "domain": csv(a.domain), "project": a.project, "by": a.by,
                                           "entries": [e["id"] for e in rows]})
        if a.as_json:
            print(json.dumps(rows, indent=2, ensure_ascii=False))
        else:
            print(f"# Knowledge pack — phase {a.phase}" + (f", domain {', '.join(csv(a.domain))}" if a.domain else ""))
            for e in rows:
                print(f"- {line(e)}")
            print(f"\n{len(rows)} of {sum(e['status'] in LIVE for e in base.data['entries'])} live entries. List the "
                  f"ones you will apply, and cite each you use: knowledge.py cite --entry KE-…")
        return 0

    if c == "cite":
        if not (a.entry and a.project and a.phase and a.by):
            lib.die("cite needs --entry, --project, --phase and --by")
        e = base.entry(a.entry)
        lib.append_jsonl(base.usage_path, {"event": "cite", "ts": lib.utc_now(), "entry": e["id"],
                                           "project": a.project, "phase": a.phase, "by": a.by, "outcome": a.outcome})
        print(f"OK: citation of {e['id']} recorded ({a.outcome})")
        if a.outcome == "wrong":
            print("It turned out wrong here: flag it with `knowledge.py contradict` and the evidence.")
        return 0

    if c == "expire-check":
        opened = {p.get("entry") for p in base.proposals().values() if p["open"] and p.get("kind") == "expire"}
        due = 0
        for e in base.data["entries"]:
            if e["status"] not in LIVE or not e.get("recheck") or e["recheck"] > day.isoformat():
                continue
            due += 1
            cycle = int(e.get("recheck_days") or 180)
            start = (datetime.date.fromisoformat(e["recheck"]) - datetime.timedelta(days=cycle)).isoformat()
            e["recheck_misses"] = 0 if cited_since(base, e["id"], start) else int(e.get("recheck_misses") or 0) + 1
            e["recheck"] = (day + datetime.timedelta(days=cycle)).isoformat()
            if e["recheck_misses"] >= 2 and e["id"] not in opened:
                n = len(base.proposals()) + 1
                lib.append_jsonl(base.proposals_path, {
                    "event": "propose", "id": f"KP-{n:04d}", "ts": lib.utc_now(), "kind": "expire", "entry": e["id"],
                    "why": f"not cited during {e['recheck_misses']} re-check cycles", "by": "expire-check"})
                print(f"  proposed for expiry: {e['id']} {e['claim'][:80]}")
        base.save()
        print(f"RESULT: {due} entr{'y' if due == 1 else 'ies'} were due for re-check")
        return 0

    if c == "report":
        since = a.since or (day - datetime.timedelta(days=30)).isoformat()
        usage = lib.read_jsonl(base.usage_path)
        cited = {u["entry"] for u in usage if u.get("event") == "cite"}
        live = [e for e in base.data["entries"] if e["status"] in LIVE]
        decided = [p for p in base.proposals().values() if not p["open"]]
        rep = {"since": since,
               "added": [e["id"] for e in base.data["entries"] if e.get("created", "") >= since],
               "merged": [p["id"] for p in decided if str(p.get("decision", "")).startswith("merged")
                          and str(p.get("ts", ""))[:10] >= since],
               "expired": [e["id"] for e in base.data["entries"] if e["status"] == "expired"
                           and e.get("updated", "") >= since],
               "never_cited": [e["id"] for e in live if e["id"] not in cited],
               "contradicted": [e["id"] for e in live if e.get("contradicted_by")],
               "live": len(live), "cited_share": round(len([e for e in live if e["id"] in cited]) / len(live), 3) if live else None,
               "open_proposals": sum(p["open"] for p in base.proposals().values())}
        if a.as_json:
            print(json.dumps(rep, indent=2))
        else:
            print(f"Knowledge report since {since}: {rep['live']} live entries, {len(rep['added'])} added, "
                  f"{len(rep['merged'])} merged, {len(rep['expired'])} expired, {len(rep['never_cited'])} never cited, "
                  f"{len(rep['contradicted'])} contradicted, {rep['open_proposals']} proposals open; "
                  f"cited share {rep['cited_share']}")
        return 0

    if c == "index":
        print(f"OK: wrote {write_index(base)}")
        return 0

    # import-gotchas: one entry per pack line, once
    have = {e["claim"] for e in base.data["entries"]}
    added = 0
    for pack in sorted((base.dir / "gotchas").glob("*.md")):
        if pack.name.lower() == "readme.md":
            continue
        for ln in pack.read_text(encoding="utf-8").splitlines():
            if not ln.startswith("- "):
                continue
            claim = ln[2:].strip()
            if claim in have:
                continue
            refs = [m.group(0) for m in REF_RE.finditer(claim)]
            ev = [{"project": REF_RE.match(r).group(1), "ref": r} for r in refs]
            new_entry(base, claim, "engineering", ev, {"phase": ["implement", "review"], "domain": [pack.stem]},
                      {}, 180, f"gotchas/{pack.name}", day)
            have.add(claim)
            added += 1
    base.save()
    write_index(base)
    print(f"OK: imported {added} gotcha line(s); {len(base.data['entries'])} entries in the base")
    return 0


if __name__ == "__main__":
    sys.exit(main())
