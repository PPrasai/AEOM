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
  * Acceptance suites (AIP-007) must validate and be sealed to enter review or freeze.
  * implementation_complete / verification_passed on a specification need a GREEN
    build_gate evidence file (stage full+/done) — verification is never opinion.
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
    "depends_on_targets_frozen_or_later",          # AIP-aeom-core-005: computed below
    "acceptance_suite_valid_and_sealed",           # AIP-aeom-core-007: computed below
    "green_gate_evidence_linked",                  # AIP-aeom-core-007: computed below
    "owner_scope_signoff_current",                 # AIP-aeom-core-011: computed below
}

# AIP-aeom-core-007: which gate stage must be green, per (trigger, artifact_type).
GATE_REQUIRED = {
    ("implementation_complete", "specification"): {"full", "capability", "done"},
    ("verification_passed", "specification"): {"done"},
}


def check_acceptance_suite(art_path: Path, fm: dict, trigger: str) -> None:
    """AIP-aeom-core-007: an acceptance suite cannot enter review or freeze unless it
    validates (coverage, no placeholders) and its sealed hash matches its items."""
    if fm.get("artifact_type") != "acceptance_suite" or trigger not in {"submit_for_review", "resubmit", "freeze"}:
        return
    import acceptance
    proj = lib.find_project_dir(art_path)
    if proj is None:
        lib.die("acceptance suite is not inside a project (.aeom/project.json not found)")
    res, ctx = acceptance.validate(proj)
    fails = [r["msg"] for r in res if r["level"] == "FAIL"]
    if fails:
        lib.die("acceptance suite does not validate:\n  - " + "\n  - ".join(fails))
    if ctx and acceptance.suite_hash(ctx["suite"]) != (fm.get("suite_hash") or "").strip():
        lib.die("acceptance suite is not sealed at its current content — run `acceptance.py seal` "
                "(only legal in draft/revise) before this transition")


def check_gate_evidence(art_path: Path, fm: dict, trigger: str, evidence: list[str]) -> None:
    """AIP-aeom-core-007: implementation/verification claims on a specification need a
    GREEN build_gate evidence file of the right stage. Opinion never grants 'verified'."""
    stages = GATE_REQUIRED.get((trigger, fm.get("artifact_type")))
    if not stages:
        return
    proj = lib.find_project_dir(art_path)
    if proj is None:
        lib.die("artifact is not inside a project (.aeom/project.json not found)")
    if lib.load_build_config(proj) is None:
        lib.die(f"'{trigger}' now requires build_gate evidence, and this project has no .aeom/build.json — "
                f"run aeom/scripts/retrofit_project.py and complete the build binding (AIP-aeom-core-007)")
    ev_dir = (proj / ".aeom" / "evidence").resolve()
    cfg = lib.load_build_config(proj) or {}
    now_tree: list[str | None] = []           # computed once, on the first report that needs it
    why: list[str] = []
    for ev in evidence:
        p = Path(ev)
        if not p.is_absolute():
            p = proj / ev
        if not (p.name.startswith("gate-") and p.suffix == ".json" and p.exists()):
            continue
        if p.resolve().parent != ev_dir:     # build_gate.py saves only here; a report elsewhere is hand-made
            why.append(f"{ev}: not in {proj.name}/.aeom/evidence/, where build_gate.py saves its reports")
            continue
        try:
            rep = lib.load_json(p)
        except ValueError:
            continue
        # AIP-aeom-core-011: a partial (--only-failed, --checks) or narrowed (capability_cmd) run proves less
        if not (rep.get("result") == "green" and rep.get("stage") in stages
                and not rep.get("partial") and not rep.get("narrowed")):
            continue
        if rep.get("project") != proj.name:
            why.append(f"{p.name}: a report for project {rep.get('project')}, not {proj.name}")
            continue
        if not rep.get("tree") or rep.get("tree_changed"):
            why.append(f"{p.name}: " + ("the tree changed while it ran" if rep.get("tree_changed") else
                                        "records no tree (made before evidence was bound to the code)"))
            continue
        if not now_tree:
            now_tree.append(lib.content_tree(proj / cfg.get("project_root", ".")))
        if rep["tree"] != now_tree[0]:
            why.append(f"{p.name}: ran on other code than the tree now holds (head {str(rep.get('head'))[:12]})")
            continue
        return
    lib.die(f"'{trigger}' on a specification needs --evidence pointing to a GREEN "
            f"build_gate report of stage {sorted(stages)} (.aeom/evidence/gate-*.json) that ran on the code the "
            f"tree holds now. Run `python aeom/scripts/build_gate.py --project <dir> --stage {sorted(stages)[-1]}`."
            + ("".join(f"\n  - {w}" for w in why) if why else ""))

def check_scope_signoff(art_path: Path, fm: dict, trigger: str) -> None:
    """AIP-aeom-core-011: user-facing scope is the owner's decision. A Product Overview of a project pinned to
    aeom_rules >= 11 freezes only with a valid scope matrix and the owner's current sign-off on it, autonomous
    planning included."""
    if fm.get("artifact_type") != "product_overview" or trigger != "freeze":
        return
    proj = lib.find_project_dir(art_path)
    if proj is None or lib.rules_level(proj) < lib.RULES_011:
        return
    import scope_matrix
    fails = [r["msg"] for r in scope_matrix.check(proj) if r["level"] == "FAIL"]
    if fails:
        lib.die("the Product Overview cannot freeze without the owner's scope sign-off:\n  - " + "\n  - ".join(fails))


def snapshot_knowledge(art_path: Path, message: str) -> None:
    """AIP-aeom-core-011: with project.json#knowledge_vcs = local, every transition is a commit in .aeom/."""
    try:
        proj = lib.find_project_dir(art_path)
        if proj is not None and lib.project_config(proj).get("knowledge_vcs") == "local":
            import knowledge_vcs
            knowledge_vcs.snapshot(proj, message)
    except Exception:  # noqa: BLE001  (history is a convenience; it never blocks a transition)
        pass


# States that satisfy state-machine invariant 4 for depends_on targets.
DEP_SETTLED = {"frozen", "implemented", "verified"}
# AIP-aeom-core-005: a discovery's depends_on names the artifact it OBSERVES,
# which is legitimately often pre-freeze; the invariant targets knowledge
# consumption, not commentary.
DEP_EXEMPT_TYPES = {"discovery"}


def check_dependency_states(fm: dict, entries: list[dict], trigger: str) -> None:
    """Enforce state-machine invariants 3 and 4 on depends_on targets (AIP-aeom-core-005).

    freeze                    -> every target must be frozen/implemented/verified (hard refuse)
    submit_for_review/resubmit -> refuse targets in change_requested; WARN if not yet frozen+
    """
    if fm.get("artifact_type") in DEP_EXEMPT_TYPES:
        return
    deps = fm.get("depends_on") or []
    if not deps or trigger not in {"freeze", "submit_for_review", "resubmit"}:
        return
    latest: dict[str, str] = {}
    for e in entries:
        latest[e["artifact_id"]] = e["to_state"]
    for dep in deps:
        state = latest.get(dep)
        if state is None:
            lib.die(f"depends_on target '{dep}' has no entry in this project's ledger — "
                    f"unregistered or misspelled dependency (invariant 4)")
        if state == "change_requested":
            lib.die(f"depends_on target '{dep}' is in change_requested — "
                    f"this artifact may not advance until it settles (invariant 3)")
        if trigger == "freeze" and state not in DEP_SETTLED:
            lib.die(f"cannot freeze: depends_on target '{dep}' is '{state}', not frozen+ "
                    f"(invariant 4: downstream artifacts may only depend on settled knowledge)")
        if trigger in {"submit_for_review", "resubmit"} and state not in DEP_SETTLED:
            print(f"WARN: depends_on target '{dep}' is '{state}' (not frozen+); "
                  f"it must be settled before this artifact can freeze")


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

    # 2b. UI quality baseline (AIP-aeom-core-010): an Architecture Spec cannot be approved or frozen
    #     while §5 misses a Required baseline item.
    if fm.get("artifact_type") == "architecture_spec" and args.trigger in ("all_reviews_approve", "freeze"):
        led = lib.find_ledger(art_path)
        if led is not None:
            import check_baseline_coverage
            bfails = [r for r in check_baseline_coverage.coverage(led.parent.parent, only=art_path)
                      + check_baseline_coverage.backend_coverage(led.parent.parent, only=art_path) if r["level"] == "FAIL"]
            if bfails:
                for r in bfails:
                    print(f"FAIL: {r['msg']}")
                lib.die("UI quality baseline not covered in §5; transition refused (scripts/check_baseline_coverage.py --list; "
                        "the same guard covers approved backend baseline lines)")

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

    # 4b. Dependency-state gate (AIP-aeom-core-005; state-machine invariants 3 & 4)
    check_dependency_states(fm, entries, args.trigger)

    # 4c. Build-loop gates (AIP-aeom-core-007)
    check_acceptance_suite(art_path, fm, args.trigger)
    check_gate_evidence(art_path, fm, args.trigger, args.evidence)
    check_scope_signoff(art_path, fm, args.trigger)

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

    snapshot_knowledge(art_path, f"{fm['artifact_id']} {state} -> {to_state} ({args.trigger}, v{new_version})")

    out = {"executed": True, "artifact_id": fm["artifact_id"],
           "transition": f"{state} -> {to_state}", "seq": entry["seq"], "version": new_version}
    print(json.dumps(out, indent=2) if args.as_json else
          f"OK: {fm['artifact_id']} {state} -> {to_state} (seq {entry['seq']}, v{new_version})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
