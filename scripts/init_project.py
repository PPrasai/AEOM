#!/usr/bin/env python3
"""init_project — scaffold a new project workspace from the AEOM master molds.

Usage:
    python init_project.py <project-name> --route vision|overview
                           [--profile lightweight|standard|full]
                           [--workspace <dir>] [--owner <name>]

  --route vision    Input is a broad Vision Document -> instantiates VISION.md;
                    the Harness will run the Brainstorm Q&A loop (routing V1-V8).
  --route overview  Input is a detailed Project Overview -> instantiates
                    PRODUCT_OVERVIEW.md directly (routing D1-D6).
  --profile         Project-scale profile (harness/project_profiles.json).
                    May be raised later, never lowered. Default: standard.
  --workspace       Parent directory for the project (default: sibling of aeom/).
  --owner           Named human owner written into front-matter owners list.

Creates:
    <workspace>/<project>/
    ├── src/                      (empty — Knowledge Before Code)
    └── .aeom/
        ├── ledger.json           (creation entry appended)
        ├── project.json          (route, profile, implementation gate)
        ├── <first artifact>.md   (mold copied, front-matter filled)
        ├── architecture/  contracts/  discoveries/  spikes/

Then prints the routing steps the Harness must follow next.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib

ROUTE_FIRST_ARTIFACT = {
    "vision": ("vision", "VISION.md"),
    "overview": ("product_overview", "PRODUCT_OVERVIEW.md"),
}


def _ui_config(args):
    if args.ui == "none":
        return False
    traits = sorted({t.strip() for t in args.ui_traits.split(",") if t.strip()})
    bad = [t for t in traits if t not in ("pwa", "offline")]
    if bad:
        lib.die(f"--ui-traits: unknown {bad} (allowed: pwa, offline)")
    base = json.loads((lib.aeom_root() / "knowledge" / "baselines" / "ui-quality.json").read_text(encoding="utf-8"))
    return {"baseline": base["version"], "traits": traits}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--route", required=True, choices=["vision", "overview"])
    ap.add_argument("--profile", default="standard", choices=["lightweight", "standard", "full"],
                    help="Project-scale profile (harness/project_profiles.json). "
                         "May be raised later, never lowered.")
    ap.add_argument("--workspace", default=None)
    ap.add_argument("--ui", default="web", choices=["web", "none"],
                    help="web: the project has a user interface and inherits the UI quality baseline (AIP-aeom-core-010)")
    ap.add_argument("--ui-traits", default="", help="comma list of pwa,offline: turns on the baseline items for installed or offline-first apps")
    ap.add_argument("--owner", default="")
    args = ap.parse_args()

    slug = re.sub(r"[^a-z0-9-]+", "-", args.project.lower()).strip("-")
    if not slug:
        lib.die("project name produces empty slug")

    root = lib.aeom_root()
    workspace = Path(args.workspace) if args.workspace else root.parent
    proj = workspace / slug
    aeom_dir = proj / ".aeom"
    if aeom_dir.exists():
        lib.die(f"{aeom_dir} already exists — refusing to re-initialize")

    for d in ["architecture", "contracts", "discoveries", "spikes"]:
        (aeom_dir / d).mkdir(parents=True, exist_ok=True)
    (proj / "src").mkdir(exist_ok=True)

    atype, template_name = ROUTE_FIRST_ARTIFACT[args.route]
    prefix = lib.TYPE_PREFIX[atype]
    artifact_id = f"{prefix}-{slug}-001"

    text = (root / "templates" / template_name).read_text(encoding="utf-8")
    text = lib.set_frontmatter_scalar(text, "artifact_id", f'"{artifact_id}"')
    text = lib.set_frontmatter_scalar(text, "project", f'"{slug}"')
    if args.owner:
        text = lib.set_frontmatter_scalar(text, "owners", f'["{args.owner}"]')
    dest = aeom_dir / f"{artifact_id}.md"
    dest.write_text(text, encoding="utf-8")

    ledger = {
        "project": slug,
        "ledger_version": "1.0.0",
        "entries": [{
            "seq": 1,
            "timestamp": lib.utc_now(),
            "artifact_id": artifact_id,
            "artifact_version": "0.1.0",
            "from_state": None,
            "to_state": "draft",
            "trigger": "create",
            "authority": "harness/workflow_routing.json#input_classification",
            "actor": args.owner or "harness",
            "evidence_links": [],
        }],
    }
    import jsonschema
    jsonschema.validate(ledger, lib.load_ledger_schema())
    (aeom_dir / "ledger.json").write_text(json.dumps(ledger, indent=2), encoding="utf-8")

    project_cfg = {
        "project": slug,
        "route": args.route,
        "profile": args.profile,
        "owner": args.owner or None,
        "created": lib.utc_now(),
        "ui": _ui_config(args),
        "profile_rule": "Profile may be raised (ledger-visible, medium-tier), never lowered. See aeom/harness/project_profiles.json.",
        "implementation_gate": "Implementation is a separate step initiated explicitly by the user. The Harness reports readiness and waits. See workflow_routing.json#phases.implementation.",
    }
    (aeom_dir / "project.json").write_text(json.dumps(project_cfg, indent=2), encoding="utf-8")

    routing = lib.load_json(root / "harness" / "workflow_routing.json")
    route_key = "vision_document" if args.route == "vision" else "detailed_project_overview"
    steps = routing["routes"][route_key]["steps"]

    print(f"OK: initialized project '{slug}' at {proj}")
    print(f"OK: first artifact {artifact_id} ({dest.name}) in state 'draft'")
    print(f"OK: ledger created ({aeom_dir / 'ledger.json'})")
    print(f"OK: profile '{args.profile}' recorded ({aeom_dir / 'project.json'})")
    print(f"\nHarness route '{route_key}' — next steps:")
    for s in steps:
        gate = f"  [gate: {s['gate']}]" if "gate" in s else ""
        print(f"  {s['id']}: {s.get('capability', s.get('action'))} — "
              f"{s.get('detail', s.get('action', ''))[:100]}{gate}")
    print("\nReminder: implementation is a separate, user-initiated phase "
          "(workflow_routing.json#phases.implementation).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
