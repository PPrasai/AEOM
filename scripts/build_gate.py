#!/usr/bin/env python3
"""build_gate — run the project's deterministic checks for a build stage and record evidence.

Implements AIP-aeom-core-006/007. Reads <project>/.aeom/build.json
(schemas/build_config.schema.json). The same gate is run by the hooks (PostToolUse:
fast, Stop: build.json#stop_stage), by the build skill before any capability is
claimed, and by check_transition.py, which requires a green 'done' gate before a
specification may reach `verified`.

Usage:
    python build_gate.py --project <dir> --stage fast|full|capability|done
                         [--capability CAP-001] [--no-save] [--json] [--quiet]

Stages (cumulative):
    fast        checks.fast                                   (typecheck, lint)
    full        fast + full + contract + property              (unit, e2e, fixture replay, PBT)
    capability  full + every 'must' acceptance item of --capability passing
    done        full + mutation + live + ALL must items passing (live ones live-verified), none stale
                (a PASS older than a later change to its slice's files must be re-run, P-9)
                + acceptance suite valid + fixtures real with runtime schemas present

Evidence: .aeom/evidence/gate-<stage>-<UTC>.json (unless --no-save). Exit 0 green, 1 red.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib

STAGE_GROUPS = {
    "fast": ["fast"],
    "full": ["fast", "full", "contract", "property"],
    "capability": ["fast", "full", "contract", "property"],
    "done": ["fast", "full", "contract", "property", "mutation", "live"],
}
TAIL_LINES = 60


def run_check(proj: Path, cfg: dict, group: str, chk: dict) -> dict:
    cwd = proj / (chk.get("cwd") or cfg.get("project_root") or ".")
    timeout = chk.get("timeout_s") or (cfg.get("timeouts_s") or {}).get(group) or 900
    t0 = time.time()
    try:
        p = subprocess.run(chk["cmd"], shell=True, cwd=str(cwd), capture_output=True, text=True,
                           timeout=timeout, encoding="utf-8", errors="replace")
        code, out = p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired as e:
        code = 124
        out = ((e.stdout or "") if isinstance(e.stdout, str) else "") + f"\nTIMEOUT after {timeout}s"
    except Exception as e:  # noqa: BLE001
        code, out = 127, f"could not run: {e}"
    tail = "\n".join(out.strip().splitlines()[-TAIL_LINES:])
    return {"group": group, "name": chk["name"], "cmd": chk["cmd"], "cwd": str(cwd),
            "exit": code, "pass": code == 0, "duration_s": round(time.time() - t0, 1), "tail": tail}


def fresh_items(proj: Path, cfg: dict, results: list[dict], suite: dict) -> set[str]:
    """Items re-proven by this very gate run (DIS-gymkhata-009 F-7, P-23): the item names a test file in `check`,
    the file exists, and a check that declares the file in its `covers` globs passed in this run. Such an item is
    not counted stale, so shared files that change in every slice do not send every test-backed verdict back, but only
    while the test file itself is unchanged since the verdict's commit (Fable re-check N-4: acceptance._test_unchanged)."""
    passed = {r["name"] for r in results if r.get("pass")}
    globs = [g for grp in cfg["checks"].values() for c in (grp or [])
             if c["name"] in passed for g in c.get("covers", [])]
    out = set()
    for it in suite.get("items", []):
        path = (it.get("check") or "").split("::", 1)[0].strip()
        if path and globs and (proj / path).is_file() and any(fnmatch.fnmatch(path, g) for g in globs):
            out.add(it["id"])
    return out


def run_gate(proj: Path, stage: str, capability: str | None = None, save: bool = True) -> dict:
    proj = proj.resolve()
    rep = {"project": proj.name, "stage": stage, "capability": capability,
           "started": lib.utc_now(), "checks": [], "problems": [], "warnings": []}
    cfg = lib.load_build_config(proj)
    if cfg is None:
        rep["problems"].append("no .aeom/build.json — the build has no machine-readable binding "
                               "(run retrofit_project.py, then fill it in the contracts phase)")
    else:
        for e in lib.validate_against("build_config.schema.json", cfg):
            rep["problems"].append(f"build.json schema: {e}")
    if rep["problems"]:
        return _finish(proj, rep, save)

    services = []
    dep = proj / ".aeom" / "external_deps.json"
    if dep.exists():
        try:
            services = [s["service"] for s in lib.load_json(dep).get("services", [])]
        except Exception:  # noqa: BLE001
            pass

    for group in STAGE_GROUPS[stage]:
        checks = cfg["checks"].get(group) or []
        if not checks:
            if group in {"fast", "full"}:
                rep["problems"].append(f"checks.{group} is empty — a gate with nothing to run is theatre")
            elif group == "live" and services:
                rep["problems"].append(f"external services {services} but checks.live is empty — "
                                       f"nothing proves the build against reality (AIP-008)")
            elif group == "mutation":
                rep["warnings"].append("checks.mutation not configured — test strength is unmeasured")
            continue
        for chk in checks:
            r = run_check(proj, cfg, group, chk)
            rep["checks"].append(r)
            if stage == "fast" and not r["pass"]:
                break  # fast feedback: first failure is enough

    if stage in {"capability", "done"}:
        import acceptance  # noqa: E402  (same scripts dir)
        res, ctx = acceptance.validate(proj)
        for r in res:
            if r["level"] == "FAIL":
                rep["problems"].append(f"acceptance: {r['msg']}")
        if ctx and not any(r["level"] == "FAIL" for r in res):
            if ctx["acc"]["state"] not in lib.SETTLED:
                rep["problems"].append(f"acceptance suite {ctx['acc']['artifact_id']} is "
                                       f"'{ctx['acc']['state']}' — it must be frozen before the build")
            s = acceptance.summarize(ctx["suite"], capability if stage == "capability" else None,
                                     require_live=(stage == "done"))
            rep["acceptance"] = {"must_total": s["must_total"], "must_passing": s["must_passing"],
                                 "failing": [r["id"] for r in s["items"]
                                             if r["priority"] == "must" and not r["pass"]]}
            if stage == "capability" and s["must_total"] == 0:
                rep["problems"].append(f"no must acceptance items for {capability}")
            elif not s["green"]:
                rep["problems"].append(f"acceptance: {s['must_passing']}/{s['must_total']} must items "
                                       f"passing; failing {rep['acceptance']['failing']}")
            if stage == "done":                # a PASS is tied to its commit (DIS-gymkhata-009 P-9)
                fresh = fresh_items(proj, cfg, rep["checks"], ctx["suite"])
                rep["acceptance"]["fresh"] = sorted(fresh)
                stale, warns = acceptance.stale_passes(proj, ctx["suite"], ctx["path"], fresh)
                rep["warnings"] += [f"acceptance: {w}" for w in warns]
                rep["acceptance"]["stale"] = stale
                if stale:
                    rep["problems"].append(
                        f"acceptance: {len(stale)} PASS verdict(s) predate a later change to their slice's files "
                        f"and must be re-run (acceptance.py stale): "
                        + "; ".join(f"{r['id']} ({r['why']})" for r in stale[:10])
                        + (" …" if len(stale) > 10 else ""))

    if stage == "done":
        import check_fixtures  # noqa: E402
        for r in check_fixtures.validate(proj, require_schemas=True):
            if r["level"] == "FAIL":
                rep["problems"].append(f"fixtures: {r['msg']}")
            elif r["level"] == "WARN":
                rep["warnings"].append(f"fixtures: {r['msg']}")

    return _finish(proj, rep, save)


def _finish(proj: Path, rep: dict, save: bool) -> dict:
    failed = [c["name"] for c in rep["checks"] if not c["pass"]]
    rep["failed_checks"] = failed
    rep["result"] = "green" if not failed and not rep["problems"] else "red"
    rep["finished"] = lib.utc_now()
    if save and (proj / ".aeom").exists():
        path = lib.evidence_dir(proj) / f"gate-{rep['stage']}-{lib.stamp()}.json"
        path.write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
        rep["evidence_path"] = str(path.relative_to(proj)).replace("\\", "/")
    return rep


def render(rep: dict) -> str:
    lines = [f"build_gate {rep['stage']}{' ' + rep['capability'] if rep.get('capability') else ''}"
             f" — {rep['project']}: {rep['result'].upper()}"]
    for c in rep["checks"]:
        lines.append(f"  {'PASS' if c['pass'] else 'FAIL'}  {c['group']}/{c['name']}  "
                     f"(exit {c['exit']}, {c['duration_s']}s)")
    for p in rep["problems"]:
        lines.append(f"  PROBLEM  {p}")
    for w in rep["warnings"]:
        lines.append(f"  WARN  {w}")
    for c in rep["checks"]:
        if not c["pass"]:
            lines.append(f"\n--- {c['group']}/{c['name']} output (tail) ---\n{c['tail']}")
    if rep.get("evidence_path"):
        lines.append(f"\nevidence: {rep['evidence_path']}")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--stage", required=True, choices=list(STAGE_GROUPS))
    ap.add_argument("--capability")
    ap.add_argument("--no-save", action="store_true")
    ap.add_argument("--json", dest="as_json", action="store_true")
    a = ap.parse_args()
    proj = Path(a.project).resolve()
    if not (proj / ".aeom" / "project.json").exists():
        lib.die(f"{proj} is not an AEOM project")
    if a.stage == "capability" and not a.capability:
        lib.die("--stage capability needs --capability CAP-xx")
    rep = run_gate(proj, a.stage, a.capability, save=not a.no_save)
    print(json.dumps(rep, indent=2) if a.as_json else render(rep))
    return 0 if rep["result"] == "green" else 1


if __name__ == "__main__":
    sys.exit(main())
