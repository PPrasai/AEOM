#!/usr/bin/env python3
"""context_pack — the minimum context for one capability or slice, built by script (AIP-aeom-core-011).

    python context_pack.py build --project <dir> (--capability CAP-001 | --slice <name>) [--out <file>]
    python context_pack.py ids   --project <dir>            # ids defined in more than one artifact

Why: frozen artifacts grow far past what an implementer, reviewer or evaluator can read (one contract reached
653 KB). A pack holds only what one capability or slice needs: its acceptance items, the sections of the frozen
artifacts that name its ids, the stack gotcha packs and the matching knowledge entries. It is deterministic:
the same plan gives the same pack. It only works when each rule is stated once, under a stable id, and other
artifacts refer to it by that id instead of restating it (playbooks/produce.md).

A section (a `##`, `###` or `####` heading and its text) is included when it names the capability, one of its
acceptance item ids, one of its quality scenarios (QA-nn) or, inside the contract concerned, one of its
invariants (I-nn). A section larger than 6 KB is cut to an excerpt: only the paragraphs, table rows (with the
table's header) and code lines that name one of those ids. The pack says so and names the source, so the reader
can open the whole section when the excerpt is not enough. A pack that stays large means the artifacts restate
rules instead of citing them by id.
`ids` lists every id that heads a table row in more than one live artifact: a rule stated twice is where
contradictions come from.
Output: .aeom/packs/<name>.md (or --out).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib

TYPES = ["product_overview", "architecture_spec", "contract", "specification"]
ROW_ID_RE = re.compile(r"^\|\s*([A-Z]{1,5}-\d{2,})\s*\|", re.M)


BIG = 6 * 1024


def sections(body: str) -> list[tuple[str, str]]:
    """(heading path, text) for every ## / ### / #### section; text before the first heading is dropped.
    A heading inside a fenced code block is not a heading."""
    out, path, buf = [], ["", "", ""], []
    head, fenced = None, False
    for ln in body.splitlines():
        if ln.lstrip().startswith("```"):
            fenced = not fenced
        m = None if fenced else re.match(r"^(#{2,4})\s+(.*)$", ln)
        if m:
            if head is not None:
                out.append((head, "\n".join(buf).strip()))
            lvl = len(m.group(1)) - 2
            path[lvl] = m.group(2).strip()
            for k in range(lvl + 1, 3):
                path[k] = ""
            head, buf = " › ".join(x for x in path[: lvl + 1] if x), []
        elif head is not None:
            buf.append(ln)
    if head is not None:
        out.append((head, "\n".join(buf).strip()))
    return out


def blocks(text: str) -> list[list[str]]:
    """Paragraphs, tables and fenced code blocks: runs of lines separated by a blank line outside a fence."""
    out, cur, fenced = [], [], False
    for ln in text.splitlines():
        if ln.lstrip().startswith("```"):
            fenced = not fenced
        if not ln.strip() and not fenced:
            if cur:
                out.append(cur)
            cur = []
        else:
            cur.append(ln)
    if cur:
        out.append(cur)
    return out


def narrow(text: str, hit) -> tuple[str, bool]:
    """A large section cut to the blocks that name one of the pack's ids. Returns (text, was it cut)."""
    if len(text) <= BIG:
        return text, False
    kept = []
    for b in blocks(text):
        if not any(hit(ln) for ln in b):
            continue
        if b[0].lstrip().startswith("|") and len(b) > 2:              # a table: header + the rows that match
            head = b[:2] if re.match(r"^\s*\|[\s:|-]+\|?\s*$", b[1]) else b[:1]
            rows = [ln for ln in b[len(head):] if hit(ln)]
            kept.append("\n".join(head + rows))
        elif len("\n".join(b)) > BIG:                                  # a long code block: matching lines in context
            idx = sorted({j for i, ln in enumerate(b) if hit(ln) for j in range(max(0, i - 3), min(len(b), i + 4))})
            fence = "```" if b[0].lstrip().startswith("```") else ""
            body = "\n".join(("…\n" if n and idx[n - 1] != j - 1 else "") + b[j] for n, j in enumerate(idx))
            kept.append(f"{fence}\n{body}\n{fence}".strip() if fence and not body.lstrip().startswith("```") else body)
        else:
            kept.append("\n".join(b))
    return "\n\n".join(kept), True


def select_items(proj: Path, capability: str | None, slice_name: str | None) -> tuple[list[dict], str]:
    import acceptance
    found = acceptance.find_acc(proj)
    if not found:
        lib.die("no acceptance suite in this project")
    sp = acceptance.suite_path(*found)
    suite = lib.load_json(sp)
    if capability:
        items = [i for i in suite["items"] if i["capability"] == capability]
        name = capability
    else:
        order, _ = acceptance.load_slices(sp, suite)
        ids = dict(order).get(str(slice_name))
        if ids is None:
            lib.die(f"unknown slice '{slice_name}' (known: {[k for k, _ in order][:20]})")
        items = [i for i in suite["items"] if i["id"] in set(ids)]
        name = f"slice-{slice_name}"
    if not items:
        lib.die(f"no acceptance items for {name}")
    return items, name


def build(proj: Path, capability: str | None, slice_name: str | None) -> tuple[str, str, dict]:
    items, name = select_items(proj, capability, slice_name)
    refs = {i["id"] for i in items} | {i["capability"] for i in items} | {q for i in items for q in i.get("qa", [])}
    inv: dict[str, set[str]] = {}
    for i in items:
        for x in i.get("invariants", []):
            con, iid = x.split("#", 1)
            inv.setdefault(con, set()).add(iid)
    pat = re.compile(r"\b(" + "|".join(re.escape(r) for r in sorted(refs, key=len, reverse=True)) + r")\b")
    out = [f"# Context pack — {name}", "",
           "> Built by `context_pack.py`. Frozen knowledge only: if something here is unclear or contradicts another",
           "> part, log a finding (findings.py) or a Discovery. Do not guess.", "",
           f"## Acceptance items ({len(items)})", ""]
    for i in items:
        out += [f"### {i['id']} · {i['capability']} · {i['priority']} · {i['category']} · {i['verify_by']}",
                f"- **{i['title']}**"]
        out += [f"- {k.capitalize()}: {i[k]}" for k in ("given", "when", "then") if i.get(k)]
        out.append("- Steps: " + "; ".join(i["steps"]))
        out += [f"- {k}: {i[k]}" for k in ("check", "property", "judgement") if i.get(k)]
        out += [f"- {k}: {', '.join(i[k])}" for k in ("scope_cells", "invariants", "qa", "trace") if i.get(k)]
        out.append("")
    total, used, sources, excerpts = 0, 0, [], 0
    for t in TYPES:
        for p, fm in lib.live_artifacts(proj, t):
            if fm.get("state") not in lib.SETTLED:
                continue
            _, _, body = lib.split_frontmatter(p.read_text(encoding="utf-8"))
            total += len(body)
            mine = inv.get(fm["artifact_id"], set())
            ipat = re.compile(r"\b(" + "|".join(re.escape(x) for x in sorted(mine)) + r")\b") if mine else None
            hit = lambda ln: bool(pat.search(ln) or (ipat and ipat.search(ln)))  # noqa: E731
            hits = [(h, txt) for h, txt in sections(body) if hit(h + "\n" + txt)]
            for h, txt in hits:
                short, cut = narrow(txt, hit)
                note = " (excerpt: only the parts that name this pack's ids)" if cut else ""
                out += [f"## {fm['artifact_id']} v{fm.get('version')} — {h}{note}", "", short, ""]
                used += len(short)
                excerpts += cut
            if hits:
                sources.append(f"{fm['artifact_id']} ({len(hits)} section(s))")
    cfg = lib.load_build_config(proj) or {}
    for pack in cfg.get("stack_packs") or []:
        gp = lib.aeom_root() / "knowledge" / "gotchas" / f"{pack}.md"
        if gp.exists():
            out += [f"## Stack pack — {pack}", "", gp.read_text(encoding="utf-8").strip(), ""]
    try:
        import knowledge
        base = knowledge.Base(lib.aeom_root() / "knowledge")
        rows = [e for e in knowledge.select(base, "implement", list(cfg.get("stack_packs") or []), 12)
                if not str(e.get("source", "")).startswith("gotchas/")]
        if rows:
            out += ["## Knowledge entries", ""] + [f"- {knowledge.line(e)}" for e in rows] + [""]
    except Exception:  # noqa: BLE001
        pass
    text = "\n".join(out) + "\n"
    return name, text, {"items": len(items), "sources": sources, "pack_kb": round(len(text) / 1024, 1),
                        "artifacts_kb": round(total / 1024, 1), "excerpted_sections": excerpts}


def duplicate_ids(proj: Path) -> dict[str, list[str]]:
    seen: dict[str, set[str]] = {}
    for t in TYPES:
        for p, fm in lib.live_artifacts(proj, t):
            _, _, body = lib.split_frontmatter(p.read_text(encoding="utf-8"))
            for rid in set(ROW_ID_RE.findall(body)):
                if rid.startswith("CAP-") and t != "product_overview":
                    continue                      # capabilities are defined in the PO and cited elsewhere
                key = rid if not rid.startswith("I-") else f"{fm['artifact_id']}#{rid}"
                seen.setdefault(key, set()).add(fm["artifact_id"])
    return {k: sorted(v) for k, v in sorted(seen.items()) if len(v) > 1}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["build", "ids"])
    ap.add_argument("--project", required=True)
    ap.add_argument("--capability")
    ap.add_argument("--slice", dest="slice_name")
    ap.add_argument("--out")
    ap.add_argument("--json", dest="as_json", action="store_true")
    a = ap.parse_args()
    proj = Path(a.project).resolve()
    if not (proj / ".aeom" / "project.json").exists():
        lib.die(f"{proj} is not an AEOM project")
    if a.command == "ids":
        dup = duplicate_ids(proj)
        if a.as_json:
            print(json.dumps(dup, indent=2))
        else:
            for k, v in dup.items():
                print(f"  {k} heads a table row in {v}")
            print(f"RESULT: {len(dup)} id(s) defined in more than one artifact"
                  + (" — state each rule once and cite it by id elsewhere" if dup else ""))
        return 0
    if bool(a.capability) == bool(a.slice_name):
        lib.die("build needs exactly one of --capability or --slice")
    name, text, info = build(proj, a.capability, a.slice_name)
    out = Path(a.out) if a.out else proj / ".aeom" / "packs" / f"{name}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8", newline="\n")
    print(json.dumps({"pack": str(out), **info}, indent=2) if a.as_json else
          f"OK: {out} — {info['items']} items, {info['pack_kb']} KB from {info['artifacts_kb']} KB of frozen "
          f"artifacts ({info['excerpted_sections']} large section(s) cut to excerpts); sections from: "
          f"{', '.join(info['sources']) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
