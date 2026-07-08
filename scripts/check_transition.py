#!/usr/bin/env python3
"""check_transition — verify and execute an artifact state transition atomically.

Usage:
    python check_transition.py --artifact <path.md> --trigger <name> --actor <who>
                               [--authority <rule>] [--evidence <link> ...]
                               [--rationale <text>] [--attest] [--dry-run] [--json]

What it enforces deterministically:
  * The (current_state, trigger) pair is a legal transition in
    schemas/artifact_state_machine.json — otherwise hard fail listing legal triggers.
  * Front-matter lints clean (delegates to lint_frontmatter).
  * evidence links required for: raise_change_request, implementation_complete,
    verification_passed. rationale required for: reject, abandon, change_denied.
  * Ledger integrity: monotonic seq, front-matter state agrees with latest entry.
  * change_denied restores the state held before change_requested (recorded as
    previous_state_held), per the state machine's return-to-previous rule.
  * Version discipline: patch bump on resubmit, minor bump on change_approved.

What it cannot decide (human/reviewer guards): printed as a checklist; the caller
must pass --attest to affirm they are satisfied. The actor is accountable.

On success: appends the ledger entry AND rewrites the artifact's front-matter
state (and version where applicable). Ledger is written first via temp+rename.

Exit code: 0 executed (or dry-run legal), 1 refused.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib
import lint_frontmatter

EVIDENCE_REQUIRED = {"raise_change_request", "implementation_complete", "verification_passed"}
RATIONALE_REQUIRED = {"reject", "abandon", "change_denied"}
VERSION_BUMP = {"resubmit": "patch", "change_approved": "minor"}

# Guards this tool can evaluate itself; everything else needs attestation.
AUTO_GUARDS = {
    "frontmatter_valid",
    "frontmatter_version_patch_incremented",       # performed by this tool
    "frontmatter_version_minor_or_major_incremented",
    "denial_rationale_recorded_in_ledger",
    "written_rationale_recorded",
    "evidence_artifact_linked (discovery|trade_off_record|rationale)",
    "implementation_evidence_linked_in_ledger",
    "verification_evidence_linked_in_ledger",
}


def main() -> int:
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--artifact", required=True)
    ap.add_argument("--trigger", required=True)
    ap.add_argument("--actor", required=True)
    ap.add_argument("--authority", default="")
    ap.add_argument("--evidence", action="append", default=[])
    ap.add_argument("--rationale", default="")
    ap.add_argument("--attest", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--json", dest="as_json", action="store_true")
    args = ap.parse_args()

    art_path = Path(args.artifact)
    text = art_path.read_text(encoding="utf-8")
    fm, _, _ = lib.split_frontmatter(text)
    if fm is None:
        lib.die(f"{art_path}: no front-matter")

    # 1. Lint gate
    results: list[dict] = []
    lint_frontmatter.lint_file(art_path, lib.load_frontmatter_schema(), results)
    if any(r["level"] == "FAIL" for r in results):
        for r in results:
            print(f"{r['level']}: {r['msg']}")
        lib.die("front-matter lint failed; transition refused")

    # 2. Transition legality
    sm = lib.load_state_machine()
    state = fm["state"]
    legal = [t for t in sm["transitions"] if t["from"] == state]
    match = [t for t in legal if t["trigger"] == args.trigger]
    if not match:
        lib.die(f"illegal: no transition '{args.trigger}' from state '{state}'. "
                f"Legal triggers here: {sorted(t['trigger'] for t in legal) or 'NONE (terminal state)'}")
    tr = match[0]

    # 3. Input requirements
    if args.trigger in EVIDENCE_REQUIRED and not args.evidence:
        lib.die(f"trigger '{args.trigger}' requires --evidence (link at least one artifact/report)")
    if args.trigger in RATIONALE_REQUIRED and not args.rationale:
        lib.die(f"trigger '{args.trigger}' requires --rationale")

    # 4. Ledger integrity + state agreement
    ledger_path = lib.find_ledger(art_path)
    if ledger_path is None:
        lib.die("no .aeom/ledger.json found walking up from artifact (run init_project first)")
    ledger = lib.load_json(ledger_path)
    entries = ledger["entries"]
    seqs = [e["seq"] for e in entries]
    if seqs != sorted(seqs) or len(seqs) != len(set(seqs)):
        lib.die(f"{ledger_path}: seq not strictly monotonic — ledger corrupt, refusing")
    mine = [e for e in entries if e["artifact_id"] == fm["artifact_id"]]
    if mine and mine[-1]["to_state"] != state:
        lib.die(f"front-matter state '{state}' disagrees with ledger latest "
                f"'{mine[-1]['to_state']}' — resolve before any transition")

    # 5. change_denied: compute restore target
    to_state = tr["to"]
    previous_state_held = None
    if args.trigger == "change_denied":
        before_cr = [e for e in mine if e["to_state"] == "change_requested"]
        if not before_cr:
            lib.die("change_denied but no change_requested entry found in ledger")
        previous_state_held = before_cr[-1]["from_state"]
        to_state = previous_state_held  # return-to-previous rule

    # 6. Non-automatable guards -> attestation
    manual = [g for g in tr.get("guards", []) if g not in AUTO_GUARDS]
    if manual and not args.attest:
        print(f"Transition '{args.trigger}' ({state} -> {to_state}) requires attestation of:")
        for g in manual:
            print(f"  [ ] {g}")
        print(f"Authority per state machine: {tr.get('authority', 'unspecified')}")
        lib.die("re-run with --attest once every guard above is satisfied (actor is accountable)")

    # 7. Version discipline
    new_version = fm["version"]
    if args.trigger in VERSION_BUMP:
        new_version = lib.bump(fm["version"], VERSION_BUMP[args.trigger])

    entry = {
        "seq": (seqs[-1] + 1) if seqs else 1,
        "timestamp": lib.utc_now(),
        "artifact_id": fm["artifact_id"],
        "artifact_version": new_version,
        "from_state": state,
        "to_state": to_state,
        "trigger": args.trigger,
        "authority": args.authority or tr.get("authority", "unspecified"),
        "actor": args.actor,
        "evidence_links": args.evidence,
    }
    if previous_state_held:
        entry["previous_state_held"] = previous_state_held
    if args.rationale:
        entry["rationale"] = args.rationale

    import jsonschema
    probe = dict(ledger)
    probe["entries"] = entries + [entry]
    jsonschema.validate(probe, lib.load_ledger_schema())

    if args.dry_run:
        print(json.dumps({"legal": True, "would_append": entry}, indent=2))
        return 0

    # 8. Commit: ledger first (temp+rename), then artifact front-matter
    tmp = ledger_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(probe, indent=2), encoding="utf-8")
    tmp.replace(ledger_path)

    new_text = lib.set_frontmatter_scalar(text, "state", to_state)
    if new_version != fm["version"]:
        new_text = lib.set_frontmatter_scalar(new_text, "version", new_version)
    art_path.write_text(new_text, encoding="utf-8")

    out = {"executed": True, "artifact_id": fm["artifact_id"],
           "transition": f"{state} -> {to_state}", "seq": entry["seq"], "version": new_version}
    print(json.dumps(out, indent=2) if args.as_json else
          f"OK: {fm['artifact_id']} {state} -> {to_state} (seq {entry['seq']}, v{new_version})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
