#!/usr/bin/env python3
"""scope_matrix — who can do what to which thing, and the owner's sign-off on it (AIP-aeom-core-011).

    python scope_matrix.py init     --project <dir>     # scaffold .aeom/scope_matrix.json
    python scope_matrix.py validate --project <dir> [--json]
    python scope_matrix.py card     --project <dir>     # write .aeom/SCOPE_CARD.md, the page the owner signs
    python scope_matrix.py signoff  --project <dir> --owner "<name>" --said "<the owner's own words>"
    python scope_matrix.py status   --project <dir>

Why: the largest class of discoveries across projects is a scope gap the owner finds after the plan froze
(staff accounts, one person with roles at several gyms, a pet's death, a custom domain). Gap analysis traces the
Product Overview into the architecture, so it cannot find what the overview itself lacks. The matrix asks the
question for every role, thing and lifecycle event before the overview freezes, and the owner signs the answer.

The matrix (.aeom/scope_matrix.json):
    roles, things   the product's actors and the things they act on
    events          lifecycle events asked of every thing (default: create, view, change, undo, expire,
                    transfer, end, several). "several" = one person or thing belonging to more than one
                    (a member of two gyms, a pet with two owners).
    cells           the answers. Each cell names a role, a thing and an event ("*" = all), and says
                    scope in (with the PO capability that delivers it), out or na (each with a reason).
                    The most specific cell wins; every role x thing x event must be answered by one.

Rules checked here:
  * every combination is answered, and no two equally specific cells disagree;
  * an in-scope cell names a capability the Product Overview §4 lists; out and na cells give a reason;
  * no placeholder text (TODO).
The sign-off (.aeom/scope_signoff.json, written only by this script) records the owner's words against a hash
of the matrix and the overview's capability list. Any later change to either voids it. A project pinned to
aeom_rules >= 11 cannot freeze its Product Overview without a current sign-off (check_transition.py).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib

DEAD = {"superseded", "rejected"}
DEFAULT_EVENTS = ["create", "view", "change", "undo", "expire", "transfer", "end", "several"]
ID_RE = re.compile(r"^SM-\d{3,}$")


def matrix_path(proj: Path) -> Path:
    return proj / ".aeom" / "scope_matrix.json"


def signoff_path(proj: Path) -> Path:
    return proj / ".aeom" / "scope_signoff.json"


def live_po(proj: Path) -> tuple[Path, dict] | None:
    live = [(p, fm) for p, fm in lib.artifacts_by_type(proj, "product_overview") if fm.get("state") not in DEAD]
    exact = [(p, fm) for p, fm in live if p.name == f"{fm['artifact_id']}.md"]
    pick = exact or live
    return pick[-1] if pick else None


def po_section(proj: Path, n: int) -> str:
    po = live_po(proj)
    if not po:
        return ""
    _, _, body = lib.split_frontmatter(po[0].read_text(encoding="utf-8"))
    m = re.search(rf"^##\s*{n}\b.*?$(.*?)(?=^##\s*\d|\Z)", body, re.S | re.M)
    return m.group(1).strip() if m else ""


def po_caps(proj: Path) -> set[str]:
    return set(lib.CAP_RE.findall(po_section(proj, 4)))


def load(proj: Path) -> dict | None:
    p = matrix_path(proj)
    return lib.load_json(p) if p.exists() else None


def matrix_hash(proj: Path, m: dict) -> str:
    return lib.canonical_hash({"matrix": m, "capabilities": sorted(po_caps(proj))})


def resolve(m: dict) -> tuple[dict, list[tuple], list[tuple]]:
    """(triple -> winning cell, unanswered triples, ambiguous triples)."""
    answer, missing, clash = {}, [], []
    for r in m["roles"]:
        for t in m["things"]:
            for e in m["events"]:
                best, best_n = [], -1
                for c in m["cells"]:
                    if c.get("role") in (r, "*") and c.get("thing") in (t, "*") and c.get("event") in (e, "*"):
                        n = sum(c.get(k) != "*" for k in ("role", "thing", "event"))
                        if n > best_n:
                            best, best_n = [c], n
                        elif n == best_n:
                            best.append(c)
                if not best:
                    missing.append((r, t, e))
                elif len({c.get("scope") for c in best}) > 1:
                    clash.append((r, t, e))
                else:
                    answer[(r, t, e)] = best[0]
    return answer, missing, clash


def validate(proj: Path) -> tuple[list[dict], dict | None]:
    res: list[dict] = []

    def fail(x): res.append({"level": "FAIL", "msg": f"scope matrix: {x}"})
    def warn(x): res.append({"level": "WARN", "msg": f"scope matrix: {x}"})
    def ok(x): res.append({"level": "OK", "msg": f"scope matrix: {x}"})

    try:
        m = load(proj)
    except Exception as e:  # noqa: BLE001
        fail(f"not valid JSON ({e})")
        return res, None
    if m is None:
        fail("no .aeom/scope_matrix.json — run `scope_matrix.py init`, then answer every role x thing x event")
        return res, None
    for e in lib.validate_against("scope_matrix.schema.json", m):
        fail(f"schema: {e}")
    if res:
        return res, m
    if "TODO" in json.dumps(m):
        fail("placeholder text (TODO) — finish the matrix before review")
    for k in ("roles", "things", "events"):
        dup = sorted({x for x in m[k] if m[k].count(x) > 1})
        if dup:
            fail(f"duplicate {k}: {dup}")
    ids = [c["id"] for c in m["cells"]]
    dup = sorted({x for x in ids if ids.count(x) > 1})
    if dup:
        fail(f"duplicate cell ids: {dup}")
    caps = po_caps(proj)
    for c in m["cells"]:
        for k, allowed in (("role", m["roles"]), ("thing", m["things"]), ("event", m["events"])):
            if c[k] != "*" and c[k] not in allowed:
                fail(f"{c['id']}: {k} '{c[k]}' is not in {k}s")
        if c["scope"] == "in":
            if not c.get("capability"):
                fail(f"{c['id']}: an in-scope cell names the capability that delivers it")
            elif caps and c["capability"] not in caps:
                fail(f"{c['id']}: {c['capability']} is not in the Product Overview §4")
        elif len((c.get("reason") or "").strip()) < 5:
            fail(f"{c['id']}: an out or na cell gives its reason")
    answer, missing, clash = resolve(m)
    if missing:
        fail(f"{len(missing)} combination(s) unanswered, e.g. "
             + "; ".join(f"{r} / {t} / {e}" for r, t, e in missing[:8]) + (" …" if len(missing) > 8 else ""))
    if clash:
        fail(f"{len(clash)} combination(s) answered two ways by equally specific cells, e.g. "
             + "; ".join(f"{r} / {t} / {e}" for r, t, e in clash[:8]))
    placed = {c.get("capability") for c in m["cells"] if c["scope"] == "in"}
    unplaced = sorted(caps - placed)
    if unplaced:
        warn(f"capabilities with no in-scope cell: {unplaced} — the card will not show who uses them")
    if not any(r["level"] == "FAIL" for r in res):
        n_in = sum(1 for c in answer.values() if c["scope"] == "in")
        ok(f"{len(answer)} combinations answered ({n_in} in scope) by {len(m['cells'])} cells")
    return res, m


def in_cells(m: dict) -> list[dict]:
    """In-scope cells that win at least one combination: each needs acceptance coverage."""
    answer, _, _ = resolve(m)
    winners = {c["id"] for c in answer.values() if c["scope"] == "in"}
    return [c for c in m["cells"] if c["id"] in winners]


def signoff_state(proj: Path, m: dict) -> tuple[bool, str]:
    p = signoff_path(proj)
    if not p.exists():
        return False, ("the owner has not signed off the scope — show them .aeom/SCOPE_CARD.md "
                       "(`scope_matrix.py card`), then record their words with `scope_matrix.py signoff`")
    try:
        s = lib.load_json(p)
    except ValueError:
        return False, "scope_signoff.json is not valid JSON"
    if s.get("hash") != matrix_hash(proj, m):
        return False, (f"the scope changed after {s.get('by')} signed it on {str(s.get('at'))[:10]} — "
                       f"render the card again and ask for a new sign-off")
    return True, f"signed off by {s.get('by')} on {str(s.get('at'))[:10]}"


def check(proj: Path) -> list[dict]:
    """Matrix valid and signed: what readiness and the Product Overview freeze require (aeom_rules >= 11)."""
    res, m = validate(proj)
    if m is not None and not any(r["level"] == "FAIL" for r in res):
        good, msg = signoff_state(proj, m)
        res.append({"level": "OK" if good else "FAIL", "msg": f"scope sign-off: {msg}"})
    return res


def render_card(proj: Path, m: dict) -> str:
    answer, _, _ = resolve(m)
    po = live_po(proj)
    title = po[1]["artifact_id"] if po else "Product Overview"
    out = [f"# Scope card — {m['project']}", "",
           f"> Generated by `scope_matrix.py card` from `.aeom/scope_matrix.json` and {title} §4–5. Do not edit by hand.",
           "> The owner reads this page and signs it before the Product Overview freezes.", "",
           "## Capabilities", "", po_section(proj, 4) or "_none listed_", "",
           "## Who can do what", "",
           "Each cell lists the roles for whom that event is in scope. A dash means nobody: out of scope or not applicable.", "",
           "| Thing | " + " | ".join(m["events"]) + " |", "|---|" + "---|" * len(m["events"])]
    for t in m["things"]:
        row = []
        for e in m["events"]:
            roles = [r for r in m["roles"] if answer.get((r, t, e), {}).get("scope") == "in"]
            row.append("all" if roles and len(roles) == len(m["roles"]) and len(roles) > 1 else (", ".join(roles) or "—"))
        out.append(f"| {t} | " + " | ".join(row) + " |")
    outs = [c for c in m["cells"] if c["scope"] != "in"]
    out += ["", "## Left out, and why", ""]
    out += [f"- **{c['role']} / {c['thing']} / {c['event']}** ({c['scope']}): {c.get('reason', '')}" for c in outs] \
        or ["_nothing is left out_"]
    out += ["", "## Non-goals", "", po_section(proj, 5) or "_none listed_", "",
            "## Sign-off", "",
            "`python aeom/scripts/scope_matrix.py signoff --project <dir> --owner \"<name>\" --said \"<their words>\"`", ""]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["init", "validate", "card", "signoff", "status"])
    ap.add_argument("--project", required=True)
    ap.add_argument("--owner")
    ap.add_argument("--said", help="the owner's own words approving the scope card")
    ap.add_argument("--json", dest="as_json", action="store_true")
    a = ap.parse_args()
    proj = Path(a.project).resolve()
    if not (proj / ".aeom" / "project.json").exists():
        lib.die(f"{proj} is not an AEOM project")

    if a.command == "init":
        if matrix_path(proj).exists():
            print("OK: scope matrix already exists — nothing to do")
            return 0
        m = lib.load_json(lib.aeom_root() / "templates" / "scope_matrix.json")
        m["project"] = lib.project_config(proj).get("project", proj.name)
        lib.write_json_atomic(matrix_path(proj), m)
        print(f"OK: created {matrix_path(proj)}. Replace every TODO: list the roles and things, then answer each "
              f"lifecycle event for each (\"*\" answers many at once). Then validate, render the card and ask the owner.")
        return 0

    if a.command == "validate":
        res, _ = validate(proj)
        return lib.report(res, a.as_json)

    res, m = validate(proj)
    fails = [r for r in res if r["level"] == "FAIL"]
    if a.command == "status":
        if m is not None and not fails:
            good, msg = signoff_state(proj, m)
            res.append({"level": "OK" if good else "WARN", "msg": f"scope sign-off: {msg}"})
        return lib.report(res, a.as_json)
    if fails or m is None:
        for r in fails:
            print(f"FAIL: {r['msg']}")
        lib.die("the matrix does not validate")

    if a.command == "card":
        p = proj / ".aeom" / "SCOPE_CARD.md"
        p.write_text(render_card(proj, m), encoding="utf-8", newline="\n")
        print(f"OK: wrote {p} — show it to the owner; record their answer with `scope_matrix.py signoff`")
        return 0

    # signoff
    if not (a.owner or "").strip() or len((a.said or "").strip()) < 2:
        lib.die("signoff needs --owner and --said \"<the owner's own words>\". Never sign on the owner's behalf: "
                "user-facing scope is the owner's decision (governance_rules.json#decision_rights).")
    owner = lib.project_config(proj).get("owner")
    if owner and owner.strip().lower() != a.owner.strip().lower():
        lib.die(f"--owner '{a.owner}' is not this project's named owner ('{owner}')")
    po = live_po(proj)
    lib.write_json_atomic(signoff_path(proj), {
        "by": a.owner.strip(), "said": a.said.strip(), "at": lib.utc_now(), "hash": matrix_hash(proj, m),
        "po": po[1]["artifact_id"] if po else None, "po_version": po[1].get("version") if po else None})
    print(f"OK: scope signed off by {a.owner.strip()} ({len(m['cells'])} cells, hash {matrix_hash(proj, m)[:12]}…)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
