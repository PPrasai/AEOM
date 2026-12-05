#!/usr/bin/env python3
"""check_baseline_coverage: the quality baselines are covered by the Architecture Spec (AIP-aeom-core-010, -011).

    python check_baseline_coverage.py --project <dir> [--json]   # exit 0/1
    python check_baseline_coverage.py --project <dir> --list     # the items this project must cover
    python check_baseline_coverage.py --render                   # regenerate knowledge/baselines/ui-quality.md

**A project opts in** with `.aeom/project.json#ui = {"baseline": <version>, "traits": ["pwa", "offline"]}`.
- `ui: false` (no user interface) and a missing `ui` (the project predates AIP-010) are reported SKIP, not FAIL.
  An older project adopts the baseline at its next planning cycle.

**Each Required item must appear in §5 of every live Architecture Spec,** as a QA scenario row naming its id, or
as `UQ-nn N/A: <reason>`.
- UQ-06 (themes) may be N/A only with a reason that names the owner.
- Items added in a later baseline version (`since` > the pinned version) are not required.
- The lightweight profile requires only `lightweight: true` items.
- `when: pwa|offline` items apply only with that trait.

**The backend baseline (AIP-aeom-core-011)** works the same way with `project.json#backend = {"baseline": <version>}`
and BQ ids. A line whose `status` is `proposed` is not required yet: the owner approves each line first
(`governance_rules.json#baseline_governance`). `--list` shows proposed lines apart.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib  # noqa: E402

AEOM = Path(__file__).resolve().parent.parent
BASELINE = AEOM / "knowledge" / "baselines" / "ui-quality.json"
BACKEND = AEOM / "knowledge" / "baselines" / "backend-quality.json"
DEAD = {"rejected", "superseded", "deprecated"}
OWNER_NA = {"UQ-06"}


def load_baseline() -> dict:
    return json.loads(BASELINE.read_text(encoding="utf-8"))


def project_ui(proj: Path):
    p = proj / ".aeom" / "project.json"
    cfg = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return cfg, cfg.get("ui", None)


def required_items(cfg: dict, ui: dict, base: dict) -> list[dict]:
    pinned = int(ui.get("baseline", base["version"]))
    traits = set(ui.get("traits", []))
    light = cfg.get("profile") == "lightweight"
    out = []
    for it in base["items"]:
        if it["class"] != "required" or it.get("since", 1) > pinned:
            continue
        if it.get("status", "approved") != "approved":      # AIP-011: a proposed line waits for the owner
            continue
        if it.get("removed_in") and it["removed_in"] <= pinned:
            continue
        if it.get("when") and it["when"] not in traits:
            continue
        if light and not it.get("lightweight"):
            continue
        out.append(it)
    return out


def section5(text: str) -> str:
    m = re.search(r"^##\s*5\.[^\n]*\n(.*?)(?=^##\s|\Z)", text, re.S | re.M)
    return m.group(1) if m else ""


def coverage(proj: Path, only: Path | None = None) -> list[dict]:
    res: list[dict] = []
    cfg, ui = project_ui(proj)
    if ui is None:
        return [{"level": "SKIP", "msg": "UI baseline not adopted (project.json has no 'ui'); adopt it at the next planning cycle"}]
    if ui is False:
        return [{"level": "SKIP", "msg": "project has no user interface (ui: false)"}]
    base = load_baseline()
    req = required_items(cfg, ui, base)
    specs = [(p, fm) for p, fm in lib.artifacts_by_type(proj, "architecture_spec") if fm.get("state") not in DEAD]
    if only is not None:
        specs = [(p, fm) for p, fm in specs if p.resolve() == only.resolve()] or [(only, lib.split_frontmatter(only.read_text(encoding="utf-8"))[0] or {})]
    if not specs:
        return [{"level": "SKIP", "msg": "no architecture spec yet"}]
    for path, fm in specs:
        sec = section5(path.read_text(encoding="utf-8"))
        missing, bad_na = [], []
        for it in req:
            lines = [ln for ln in sec.splitlines() if re.search(rf"\b{it['id']}\b", ln)]
            if not lines:
                missing.append(it["id"])
                continue
            for ln in lines:
                if "N/A" in ln:
                    m = re.search(r"N/A:\s*(.+)", ln)
                    reason = m.group(1).strip(" |") if m else ""
                    if len(reason) < 3 or (it["id"] in OWNER_NA and "owner" not in reason.lower()):
                        bad_na.append(it["id"])
        aid = fm.get("artifact_id", path.name)
        if missing:
            res.append({"level": "FAIL", "msg": f"{aid} §5 does not cover baseline items {missing} (scenario row or 'UQ-nn N/A: <reason>')"})
        if bad_na:
            res.append({"level": "FAIL", "msg": f"{aid} §5 marks {sorted(set(bad_na))} N/A without a reason (UQ-06 needs the owner's decision)"})
        if not missing and not bad_na:
            res.append({"level": "OK", "msg": f"{aid} covers ui-quality v{ui.get('baseline')} ({len(req)} required items)"})
    return res


def backend_coverage(proj: Path, only: Path | None = None) -> list[dict]:
    """AIP-aeom-core-011: the backend baseline, checked like the UI one. A project without project.json#backend
    (it predates the baseline, or has no server side) is skipped."""
    cfg, _ = project_ui(proj)
    be = cfg.get("backend")
    if not be or not BACKEND.exists():
        return []
    base = json.loads(BACKEND.read_text(encoding="utf-8"))
    req = required_items(cfg, be, base)
    proposed = sum(1 for it in base["items"] if it.get("status") == "proposed")
    specs = [(p, fm) for p, fm in lib.artifacts_by_type(proj, "architecture_spec") if fm.get("state") not in DEAD]
    if only is not None:
        specs = [(p, fm) for p, fm in specs if p.resolve() == only.resolve()] or [(only, lib.split_frontmatter(only.read_text(encoding="utf-8"))[0] or {})]
    res: list[dict] = []
    for path, fm in specs:
        sec = section5(path.read_text(encoding="utf-8"))
        aid = fm.get("artifact_id", path.name)
        missing = []
        for it in req:
            lines = [ln for ln in sec.splitlines() if re.search(rf"\b{it['id']}\b", ln)]
            if not lines or any("N/A" in ln and len((re.search(r"N/A:\s*(.+)", ln) or [None, ""])[1].strip(" |")) < 3
                                for ln in lines):
                missing.append(it["id"])
        if missing:
            res.append({"level": "FAIL", "msg": f"{aid} §5 does not cover backend baseline items {missing} (scenario row or 'BQ-nn N/A: <reason>')"})
        else:
            res.append({"level": "OK", "msg": f"{aid} covers backend-quality v{be.get('baseline')} ({len(req)} required items"
                                              f"{f'; {proposed} proposed lines await the owner' if proposed else ''})"})
    return res


def render_backend() -> Path | None:
    if not BACKEND.exists():
        return None
    d = json.loads(BACKEND.read_text(encoding="utf-8"))
    out = [f"# Backend quality baseline, v{d['version']}", "",
           "> Generated from `backend-quality.json`, which is the source of truth. Do not edit this file by hand;",
           "> regenerate it with `python aeom/scripts/check_baseline_coverage.py --render`.", "",
           "- **Required:** each approved item becomes an Architecture Spec §5 QA scenario with a named check, or `BQ-nn N/A: <reason>`.",
           "- **Status proposed:** the line is not enforced until the owner approves it.", ""]
    area = None
    for it in d["items"]:
        if it["area"] != area:
            area = it["area"]
            out += ["", f"## {area.replace('-', ' ').capitalize()}", "",
                    "| Id | Class | Status | When | Rule | Check | Source |", "|---|---|---|---|---|---|---|"]
        out.append(f"| {it['id']} | {it['class'].capitalize()} | {it.get('status', 'approved')} | {it.get('when', '')} | "
                   f"{it['rule']} | {it['check']} | {it['source']} |")
    md = BACKEND.with_suffix(".md")
    md.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    return md


def render() -> Path:
    render_backend()
    d = load_baseline()
    out = [f"# UI quality baseline, v{d['version']}", "",
           "> Generated from `ui-quality.json`, which is the source of truth. Do not edit this file by hand;",
           "> regenerate it with `python aeom/scripts/check_baseline_coverage.py --render`. See `README.md` for how projects use the baseline.", "",
           "- **Required:** each item becomes an Architecture Spec §5 QA scenario with a named check, or `UQ-nn N/A: <reason>`.",
           "- **Offered:** each item is a product choice the owner makes during Brainstorm Q&A.",
           "- **LW:** the item is also required on the lightweight profile.",
           "- **When:** the item applies only to a project with that trait.", ""]
    area = None
    for it in d["items"]:
        if it["area"] != area:
            area = it["area"]
            out += ["", f"## {area.replace('-', ' ').capitalize()}", "",
                    "| Id | Class | LW | When | Rule | Check | Source |", "|---|---|---|---|---|---|---|"]
        out.append(f"| {it['id']} | {it['class'].capitalize()} | {'yes' if it['lightweight'] else ''} | "
                   f"{it.get('when', '')} | {it['rule']} | {it['check']} | {it['source']} |")
    md = BASELINE.with_suffix(".md")
    md.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    return md


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--json", dest="as_json", action="store_true")
    a = ap.parse_args()
    if a.render:
        print(f"OK: wrote {render()}")
        return 0
    if not a.project:
        ap.error("--project is required")
    proj = Path(a.project).resolve()
    if a.list:
        cfg, ui = project_ui(proj)
        if cfg.get("backend") and BACKEND.exists():
            base = json.loads(BACKEND.read_text(encoding="utf-8"))
            for it in required_items(cfg, cfg["backend"], base):
                print(f"{it['id']}  {it['rule']}")
            for it in base["items"]:
                if it.get("status") == "proposed":
                    print(f"{it['id']}  (proposed, not enforced) {it['rule']}")
        if not ui:
            print("no UI baseline applies to this project")
            return 0
        for it in required_items(cfg, ui, load_baseline()):
            print(f"{it['id']}  {it['rule']}")
        return 0
    res = coverage(proj) + backend_coverage(proj)
    if a.as_json:
        print(json.dumps(res, indent=2))
    else:
        for r in res:
            print(f"{r['level']}: {r['msg']}")
    return 1 if any(r["level"] == "FAIL" for r in res) else 0


if __name__ == "__main__":
    sys.exit(main())
