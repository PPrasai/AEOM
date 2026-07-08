#!/usr/bin/env python3
"""build_knowledge_index — make institutional knowledge findable.

Frozen trade-off records, spike reports, and discoveries only compound if future
projects can find them; without an index, aeom/ becomes a write-only archive.

Usage:
    python build_knowledge_index.py [--workspace <dir>] [--json]

Scans <workspace> (default: parent of aeom/) for */.aeom/**/*.md whose state is
frozen/implemented/verified/superseded/rejected (settled knowledge — including
what was rejected and why), and writes:

    aeom/knowledge/index.json   machine-readable (for Harness context assembly)
    aeom/knowledge/INDEX.md     human-browsable, grouped by artifact type

Deterministic: output depends only on artifact front-matter and first heading.
Exit code: 0 on success, 1 on unreadable/invalid artifacts.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib

SETTLED = {"frozen", "implemented", "verified", "superseded", "rejected"}
H1_RE = re.compile(r"^#\s+(.+)$", re.M)

GROUP_ORDER = [
    "trade_off_record", "spike_report", "discovery", "feasibility_matrix",
    "architecture_spec", "specification", "contract", "product_overview",
    "vision", "aeom_improvement_proposal",
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", default=None)
    ap.add_argument("--json", dest="as_json", action="store_true")
    args = ap.parse_args()

    workspace = Path(args.workspace) if args.workspace else lib.aeom_root().parent
    out_dir = lib.aeom_root() / "knowledge"
    out_dir.mkdir(exist_ok=True)

    entries, failures = [], []
    for md in sorted(workspace.glob("*/.aeom/**/*.md")):
        try:
            fm, _, body = lib.split_frontmatter(md.read_text(encoding="utf-8"))
        except Exception as e:
            failures.append(f"{md}: {e}")
            continue
        if not fm or fm.get("state") not in SETTLED:
            continue
        h1 = H1_RE.search(body)
        entries.append({
            "artifact_id": fm.get("artifact_id", "?"),
            "artifact_type": fm.get("artifact_type", "?"),
            "project": fm.get("project", "?"),
            "state": fm["state"],
            "version": fm.get("version", "?"),
            "risk_tier": fm.get("risk_tier", "?"),
            "title": h1.group(1).strip() if h1 else md.stem,
            "path": str(md.relative_to(workspace)).replace("\\", "/"),
            "depends_on": fm.get("depends_on", []),
            "supersedes": fm.get("supersedes"),
        })

    index = {"generated_from": str(workspace), "count": len(entries), "entries": entries}
    (out_dir / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")

    lines = ["# Institutional Knowledge Index",
             "",
             f"{len(entries)} settled artifacts across the workspace. Regenerate with "
             "`python aeom/scripts/build_knowledge_index.py` (do not edit by hand).",
             ""]
    by_type: dict[str, list] = {}
    for e in entries:
        by_type.setdefault(e["artifact_type"], []).append(e)
    for t in GROUP_ORDER + sorted(set(by_type) - set(GROUP_ORDER)):
        if t not in by_type:
            continue
        lines.append(f"## {t.replace('_', ' ').title()}")
        lines.append("")
        lines.append("| ID | Project | State | Tier | Title | Path |")
        lines.append("|---|---|---|---|---|---|")
        for e in sorted(by_type[t], key=lambda x: (x["project"], x["artifact_id"])):
            lines.append(f"| {e['artifact_id']} | {e['project']} | {e['state']} | "
                         f"{e['risk_tier']} | {e['title']} | `{e['path']}` |")
        lines.append("")
    (out_dir / "INDEX.md").write_text("\n".join(lines), encoding="utf-8")

    if args.as_json:
        print(json.dumps({"indexed": len(entries), "failures": failures}, indent=2))
    else:
        print(f"OK: indexed {len(entries)} settled artifacts -> {out_dir / 'index.json'}, {out_dir / 'INDEX.md'}")
        for f in failures:
            print(f"FAIL: {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
