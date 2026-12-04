#!/usr/bin/env python3
"""retrofit_project — bring an existing project up to the AIP-006/007/008 build loop.

Ongoing projects were planned before the acceptance suite, build binding and
external-reality manifest existed. This adds the missing scaffolding WITHOUT
touching any existing artifact, ledger entry or source file:

  .aeom/build.json           toolchain binding, commands auto-detected from package.json/pyproject
  .aeom/external_deps.json   empty manifest (fails check_fixtures until filled — on purpose)
  .aeom/acceptance/ACC-…     draft acceptance suite + acceptance.json seeded from the PO's CAP ids
  .aeom/progress.md          session log

Then it prints the knowledge work that remains before /start-implementation will
accept the project. Filling those is planning work (knowledge-phase model class),
governed like any other artifact.

Usage:
    python retrofit_project.py --project <dir> [--dry-run]
    python retrofit_project.py --all [--workspace <dir>] [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib


def detect_build(proj: Path) -> dict:
    cfg = lib.load_json(lib.aeom_root() / "templates" / "build.json")
    roots = [proj, proj / "src", proj / "app"]
    pkg_root = next((r for r in roots if (r / "package.json").exists()), None)
    if pkg_root is not None:
        pkg = json.loads((pkg_root / "package.json").read_text(encoding="utf-8"))
        scripts = pkg.get("scripts", {})
        runner = "pnpm" if (pkg_root / "pnpm-lock.yaml").exists() else \
                 "yarn" if (pkg_root / "yarn.lock").exists() else "npm run"
        run = (lambda s: f"{runner} {s}") if runner != "npm run" else (lambda s: f"npm run {s}")

        def pick(*names):
            return next((run(n) for n in names if n in scripts), None)
        cfg["project_root"] = str(pkg_root.relative_to(proj)).replace("\\", "/") or "."
        fast = [c for c in [("typecheck", pick("typecheck", "type-check", "tsc")),
                            ("lint", pick("lint"))] if c[1]]
        full = [c for c in [("unit", pick("test", "test:unit")),
                            ("e2e", pick("test:e2e", "e2e"))] if c[1]]
        cfg["checks"]["fast"] = [{"name": n, "cmd": c, "timeout_s": 300} for n, c in fast] or \
            [{"name": "typecheck", "cmd": "TODO: fast check command", "timeout_s": 300}]
        cfg["checks"]["full"] = [{"name": n, "cmd": c, "timeout_s": 900} for n, c in full] or \
            [{"name": "unit", "cmd": "TODO: test command", "timeout_s": 900}]
        cfg["smoke"] = pick("smoke", "test:smoke") or "TODO: smoke command (fast end-to-end check)"
        dev = pick("dev", "start")
        cfg["init"] = f"TODO: script that backgrounds `{dev}` and waits until base_url responds" if dev \
            else "TODO: init command"
        cfg["checks"]["contract"] = [c for c in [{"name": "contract", "cmd": pick("test:contract")}] if c["cmd"]]
        cfg["checks"]["live"] = [c for c in [{"name": "live", "cmd": pick("test:live")}] if c["cmd"]]
        cfg["checks"]["mutation"] = [c for c in [{"name": "mutation", "cmd": pick("test:mutation", "mutation")}]
                                     if c["cmd"]]
        cfg["checks"]["property"] = []
    elif (proj / "pyproject.toml").exists() or (proj / "src" / "pyproject.toml").exists():
        cfg["project_root"] = "." if (proj / "pyproject.toml").exists() else "src"
        cfg["checks"]["fast"] = [{"name": "lint", "cmd": "ruff check .", "timeout_s": 120},
                                 {"name": "typecheck", "cmd": "mypy .", "timeout_s": 300}]
        cfg["checks"]["full"] = [{"name": "unit", "cmd": "pytest -q", "timeout_s": 900}]
        cfg["checks"]["mutation"] = []
        cfg["checks"]["contract"] = cfg["checks"]["live"] = cfg["checks"]["property"] = []
        cfg["init"] = "TODO: init command"
        cfg["smoke"] = "TODO: smoke command"
    else:
        cfg["init"] = "TODO: init command"
        cfg["smoke"] = "TODO: smoke command"
        for g in cfg["checks"]:
            cfg["checks"][g] = [{"name": "todo", "cmd": f"TODO: {g} check"}] if g in {"fast", "full"} else []
    cfg["stack_packs"] = []
    return cfg


def retrofit(proj: Path, dry: bool) -> list[str]:
    done: list[str] = []
    a = proj / ".aeom"
    if not lib.build_config_path(proj).exists():
        cfg = detect_build(proj)
        done.append(f"create .aeom/build.json (root '{cfg['project_root']}', "
                    f"fast={[c['name'] for c in cfg['checks']['fast']]}, full={[c['name'] for c in cfg['checks']['full']]})")
        if not dry:
            (a / "build.json").write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    if not (a / "external_deps.json").exists():
        done.append("create .aeom/external_deps.json (empty — declare services or none_reason)")
        if not dry:
            (a / "external_deps.json").write_text(json.dumps({"services": []}, indent=2) + "\n", encoding="utf-8")
    import acceptance
    if not acceptance.find_acc(proj):
        pos = [fm for _, fm in lib.artifacts_by_type(proj, "product_overview")
               if fm.get("state") not in {"superseded", "rejected"}]
        if pos:
            slug = lib.load_json(a / "project.json")["project"]
            done.append(f"create .aeom/acceptance/ACC-{slug}-001.md + acceptance.json "
                        f"(draft, seeded from {pos[-1]['artifact_id']})")
            if not dry:
                subprocess.run([sys.executable, str(Path(__file__).parent / "acceptance.py"), "init",
                                "--project", str(proj)], check=True)
        else:
            done.append("SKIP acceptance suite: no live Product Overview yet (created during planning)")
    if not (a / "progress.md").exists():
        done.append("create .aeom/progress.md")
        if not dry:
            (a / "progress.md").write_text("# Build progress log\n\nAppended by build_session.py end. "
                                           "Newest last.\n", encoding="utf-8")
    return done


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--workspace")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.all:
        ws = Path(a.workspace) if a.workspace else lib.aeom_root().parent
        projs = sorted(p.parent.parent for p in ws.glob("*/.aeom/project.json"))
    elif a.project:
        projs = [Path(a.project).resolve()]
    else:
        lib.die("--project <dir> or --all")
    for proj in projs:
        if not (proj / ".aeom" / "project.json").exists():
            print(f"SKIP {proj}: not an AEOM project")
            continue
        acts = retrofit(proj, a.dry_run)
        print(f"\n== {proj.name}{' (dry run)' if a.dry_run else ''}")
        for x in acts or ["already retrofitted"]:
            print(f"  {x}")
        if not a.dry_run:
            import build_session
            remaining = [r["msg"] for r in build_session.readiness(proj) if r["level"] == "FAIL"]
            print("  remaining before /start-implementation accepts this project:")
            for m in remaining or ["none — implementation-ready"]:
                print(f"    - {m}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
