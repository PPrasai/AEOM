#!/usr/bin/env python3
"""init_aeom_ledger — create the AEOM-level ledger and register improvement proposals.

Implements AIP-aeom-core-002 (governed registration path for AEOM-level proposals).

Usage:
    python init_aeom_ledger.py                          # create aeom/.aeom/ledger.json once
    python init_aeom_ledger.py --register <AIP-file.md> # register a proposal (create -> draft)

Design (per AIP-002):
  * `aeom/.aeom/ledger.json` is created exactly once, with no entries until the
    first registration. Refuses if it already exists (mirrors init_project.py).
  * A proposal registered here gets the same `create -> draft` genesis entry
    shape init_project.py writes, after which the EXISTING check_transition.py
    governs it unchanged. No new state logic, no parallel governance track.
  * Proposal files must live under aeom/.aeom/proposals/ so find_ledger() resolves
    to this ledger, not a product project's.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--register", default=None,
                    help="Path to an AIP .md file to register (moved under aeom/.aeom/proposals/ if outside)")
    args = ap.parse_args()

    root = lib.aeom_root()
    aeom_dir = root / ".aeom"
    proposals = aeom_dir / "proposals"
    ledger_path = aeom_dir / "ledger.json"

    if args.register is None:
        if ledger_path.exists():
            lib.die(f"{ledger_path} already exists — refusing to re-initialize")
        proposals.mkdir(parents=True, exist_ok=True)
        ledger = {"project": "aeom-core", "ledger_version": "1.0.0", "entries": []}
        import jsonschema
        # An empty entries list is schema-valid; the first registration writes seq 1.
        jsonschema.validate(ledger, lib.load_ledger_schema())
        ledger_path.write_text(json.dumps(ledger, indent=2), encoding="utf-8")
        print(f"OK: AEOM-level ledger created ({ledger_path})")
        print(f"OK: proposals directory ready ({proposals})")
        return 0

    if not ledger_path.exists():
        lib.die("no AEOM-level ledger — run without --register first")

    src = Path(args.register)
    if not src.exists():
        lib.die(f"{src}: not found")
    text = src.read_text(encoding="utf-8")
    fm, _, _ = lib.split_frontmatter(text)
    if fm is None:
        lib.die(f"{src}: no front-matter")
    if fm.get("artifact_type") != "aeom_improvement_proposal":
        lib.die(f"{src}: artifact_type must be aeom_improvement_proposal, got {fm.get('artifact_type')!r}")
    if fm.get("state") != "draft":
        lib.die(f"{src}: proposals register in state 'draft', got {fm.get('state')!r}")

    ledger = lib.load_json(ledger_path)
    if any(e["artifact_id"] == fm["artifact_id"] for e in ledger["entries"]):
        lib.die(f"{fm['artifact_id']} already registered")

    dest = proposals / src.name
    if src.resolve() != dest.resolve():
        proposals.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dest))

    seqs = [e["seq"] for e in ledger["entries"]]
    entry = {
        "seq": (seqs[-1] + 1) if seqs else 1,
        "timestamp": lib.utc_now(),
        "artifact_id": fm["artifact_id"],
        "artifact_version": fm.get("version", "0.1.0"),
        "from_state": None,
        "to_state": "draft",
        "trigger": "create",
        "authority": "AIP-aeom-core-002 (governed registration path)",
        "actor": (fm.get("owners") or ["harness"])[0],
        "evidence_links": [],
    }
    import jsonschema
    probe = dict(ledger)
    probe["entries"] = ledger["entries"] + [entry]
    jsonschema.validate(probe, lib.load_ledger_schema())
    tmp = ledger_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(probe, indent=2), encoding="utf-8")
    tmp.replace(ledger_path)
    print(f"OK: registered {fm['artifact_id']} at {dest} (seq {entry['seq']}, state draft)")
    print("Next: govern it with check_transition.py exactly like any artifact.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
