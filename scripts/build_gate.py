#!/usr/bin/env python3
"""build_gate — run the project's deterministic checks for a build stage and record evidence.

Implements AIP-aeom-core-006/007, with the gate-runner changes of AIP-aeom-core-011. Reads
<project>/.aeom/build.json (schemas/build_config.schema.json). The same gate is run by the hooks
(PostToolUse: fast, Stop: build.json#stop_stage), by the build skill before any capability is
claimed, and by check_transition.py, which requires a green 'done' gate before a
specification may reach `verified`.

Usage:
    python build_gate.py --project <dir> --stage fast|full|capability|done
                         [--capability CAP-001] [--no-save] [--json]
                         [--no-reuse] [--keep-going] [--only-failed] [--source <who>]
                         [--lane-evidence <lane-*.json>] [--checks name,name]

Stages (cumulative; cheap groups run first):
    fast        checks.fast                                              (typecheck, lint)
    full        fast + contract + property + invariant + full           (fixture replay, PBT, unit, e2e)
    capability  full + every 'must' acceptance item of --capability passing; no open major defect on it
    done        full + mutation + live + ALL must items passing (live ones live-verified), none stale
                (a PASS older than a later change to its slice's files must be re-run, P-9)
                + acceptance suite valid + fixtures real with runtime schemas present + no open defect

AIP-aeom-core-011:
    reuse       a check that was green on the same product tree (or the same `inputs` files) with the same
                build.json is not run again: its result is reused. Never at --stage done, never for the
                `mutation` and `live` groups, never for a check with "cache": false. --no-reuse turns it off,
                and so does build.json#reuse_results: false.
    order       groups run cheapest first, and the run stops after the first red group (the later groups are
                listed as skipped). --keep-going, or build.json#fail_fast: false, runs everything.
    parallel    checks marked "parallel": true run side by side inside their group (build.json#gate_workers).
    retry       a check with "retry": n is re-run up to n times when it fails; a pass on a re-run is recorded
                as FLAKY (.aeom/evidence/flaky_log.jsonl). No retries at --stage done.
    narrowing   at --stage capability a check with "capability_cmd" runs that command with {capability} filled
                in. Such a report is marked `narrowed` and is not evidence for a state transition.
    partial     --only-failed re-runs what the last saved run of the stage left red or skipped. The report is
                marked `partial`, saved as gate-partial-*.json, and is not evidence for a state transition.
    --checks    run only the named checks (the post-edit hook uses it for build.json#post_edit_checks lists);
                a partial report like --only-failed.
    timings     every executed check is appended to .aeom/evidence/check_timings.jsonl, saved or not.

AIP-aeom-core-012 (projects with .aeom/impact.json):
    select      a check with "select": "impact" runs only the tests impact.py picks for the change ({specs} in
                its cmd); a subset is marked narrowed. Never at --stage done.
    ci          a check with "ci": true takes the CI result of a clean, pushed HEAD at --stage full, capability
                and done instead of running here (complete evidence, not narrowed). Done requires it.
    misses      an open CI miss (a test that failed in CI but was not picked) or a CI that ran no tests turns
                every stage red until it is triaged and fixed (impact.py triage / verify-fix).

Evidence: .aeom/evidence/gate-<stage>-<UTC>.json (unless --no-save). Exit 0 green, 1 red.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aeom_lib as lib

_CHEAP_FIRST = ["fast", "contract", "property", "invariant", "full"]
STAGE_GROUPS = {
    "fast": ["fast"],
    "full": _CHEAP_FIRST,
    "capability": _CHEAP_FIRST,
    "done": _CHEAP_FIRST + ["mutation", "live"],
}
NO_REUSE_GROUPS = {"mutation", "live"}
TAIL_LINES = 60
CACHE_FILE = "gate-cache.json"
CACHE_MAX_ENTRIES = 600


# --------------------------------------------------------------------------- result reuse

class Run:
    """State of one gate run: where checks execute, and what may be reused."""

    def __init__(self, proj: Path, cfg: dict, stage: str, capability: str | None, reuse: bool,
                 source: str, root: Path | None = None, env: dict | None = None):
        self.proj, self.cfg, self.stage, self.capability = proj, cfg, stage, capability
        self.root = (root or proj).resolve()
        self.env = env
        self.source = source
        self.reuse = bool(reuse and stage != "done" and cfg.get("reuse_results", True))
        self.max_age_s = float(cfg.get("reuse_max_age_h", 24)) * 3600
        self.cfg_hash = lib.canonical_hash(cfg)
        self._tree: dict[str, str | None] = {}
        self.cache = self._load_cache() if self.reuse else {}
        self.fresh: dict[str, dict] = {}

    def _cache_path(self) -> Path:
        return self.proj / ".aeom" / "evidence" / CACHE_FILE

    def _load_cache(self) -> dict:
        try:
            return lib.load_json(self._cache_path()).get("entries", {})
        except Exception:  # noqa: BLE001
            return {}

    def cwd(self, chk: dict) -> Path:
        return self.root / (chk.get("cwd") or self.cfg.get("project_root") or ".")

    def fingerprint(self, chk: dict) -> str | None:
        if chk.get("inputs"):
            return lib.inputs_fingerprint(self.root, chk["inputs"])
        key = str(self.cwd(chk))
        if key not in self._tree:
            self._tree[key] = lib.tree_fingerprint(self.cwd(chk)) if self.cwd(chk).exists() else None
        return self._tree[key]

    def key(self, group: str, chk: dict, cmd: str) -> str | None:
        if group in NO_REUSE_GROUPS or not chk.get("cache", True):
            return None
        fp = self.fingerprint(chk)
        if not fp:
            return None
        return lib.canonical_hash([group, chk["name"], cmd, chk.get("cwd") or "", fp, self.cfg_hash])

    def lookup(self, key: str | None) -> dict | None:
        hit = self.cache.get(key) if (self.reuse and key) else None
        if not hit or not hit.get("pass"):
            return None
        return hit if time.time() - float(hit.get("t", 0)) <= self.max_age_s else None

    def remember(self, key: str | None, r: dict) -> None:
        if key and r["pass"]:
            self.fresh[key] = {"pass": True, "t": time.time(), "at": lib.utc_now(), "group": r["group"],
                               "name": r["name"], "duration_s": r["duration_s"]}

    def flush(self) -> None:
        if not self.fresh or not (self.proj / ".aeom").exists():
            return
        entries = {**self._load_cache(), **self.fresh}
        if len(entries) > CACHE_MAX_ENTRIES:
            keep = sorted(entries.items(), key=lambda kv: kv[1].get("t", 0))[-CACHE_MAX_ENTRIES:]
            entries = dict(keep)
        try:
            lib.evidence_dir(self.proj)
            lib.write_json_atomic(self._cache_path(), {"version": 1, "entries": entries})
        except OSError:
            pass


# --------------------------------------------------------------------------- running checks

def _kill_tree(p: subprocess.Popen) -> None:
    """Stop a check and every process it started. Killing only the shell leaves its children running: a
    Playwright webServer (app + API + test containers) outlived a timed-out e2e check and held the machine's
    memory for hours (IF-086 in petcare)."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, timeout=60)
        else:
            import signal
            os.killpg(p.pid, signal.SIGKILL)
    except Exception:  # noqa: BLE001
        pass
    try:
        p.kill()
    except Exception:  # noqa: BLE001
        pass


def _once(cmd: str, cwd: Path, timeout: int, env: dict | None) -> tuple[int, str, float]:
    t0 = time.time()
    group = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
             else {"start_new_session": True})
    try:
        p = subprocess.Popen(lib.shell_cmd(cmd), shell=True, cwd=str(cwd), stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                             env={**os.environ, **env} if env else None, **group)
    except Exception as e:  # noqa: BLE001
        return 127, f"could not run: {e}", round(time.time() - t0, 1)
    try:
        stdout, stderr = p.communicate(timeout=timeout)
        code, out = p.returncode, (stdout or "") + (stderr or "")
    except subprocess.TimeoutExpired:
        _kill_tree(p)
        try:
            stdout, stderr = p.communicate(timeout=30)
        except Exception:  # noqa: BLE001
            stdout, stderr = "", ""
        code = 124
        out = (stdout or "") + (stderr or "") + f"\nTIMEOUT after {timeout}s (the check's whole process tree was stopped)"
    except Exception as e:  # noqa: BLE001
        _kill_tree(p)
        code, out = 127, f"could not run: {e}"
    return code, out, round(time.time() - t0, 1)


def _machine_loaded() -> bool:
    """True while another process tree holds the machine's heavy-run lock (an e2e or docker run, heavy.py)."""
    try:
        import heavy
        h = heavy.holder()
        return bool(h) and not os.environ.get(heavy.HELD_ENV) and lib.pid_alive(int(h.get("pid", 0)))
    except Exception:  # noqa: BLE001
        return False


def _clean_and_pushed(proj: Path) -> str | None:
    """HEAD's sha when the product tree has no uncommitted change and a remote branch holds HEAD, else None."""
    st = lib.git(proj, "status", "--porcelain", "--", ".", ":(exclude).aeom", ":(exclude)**/.aeom/**")
    sha = lib.git(proj, "rev-parse", "HEAD")
    if st is None or st.strip() or not sha:
        return None
    remote = lib.git(proj, "branch", "-r", "--contains", sha.strip())
    return sha.strip() if remote and remote.strip() else None


def _from_ci(run: Run, chk: dict, base: dict) -> dict | None:
    """AIP-012: the CI result for a clean, pushed HEAD stands in for running the check here."""
    import impact  # noqa: E402  (same scripts dir)
    icfg = impact.load_cfg(run.proj) if (run.proj / ".aeom" / impact.CONFIG).exists() else None
    if not icfg or not icfg.get("ci"):
        return None
    sha = _clean_and_pushed(run.proj)
    if not sha:
        if run.stage == "done":
            return {**base, "exit": 1, "pass": False, "duration_s": 0.0,
                    "tail": "stage done takes this check from CI: commit and push the tree first"}
        return None
    res = impact.ci_result(run.proj, icfg, sha)
    if res.get("state") == "done":
        failed, _ = impact.failed_tests(res["report"], icfg["ci"].get("format", "playwright-json"))
        ok = res.get("conclusion") == "success" and not failed
        return {**base, "exit": 0 if ok else 1, "pass": ok, "duration_s": 0.0, "from_ci": res.get("url") or True,
                "tail": "" if ok else "CI failed at " + sha[:12] + (": " + ", ".join(sorted(failed)[:20]) if failed
                                                                     else f" ({res.get('conclusion')})")}
    if res.get("state") == "broken":
        return {**base, "exit": 1, "pass": False, "duration_s": 0.0, "from_ci": res.get("url") or True,
                "tail": res.get("why", "CI ran no tests")}
    if run.stage == "done":
        return {**base, "exit": 1, "pass": False, "duration_s": 0.0,
                "tail": f"stage done needs the CI result for {sha[:12]}: {res.get('state')} "
                        f"({res.get('why', 'not finished')})"}
    return None


def _impact_cmd(run: Run, chk: dict, cmd: str) -> tuple[str, bool, str]:
    """(command, narrowed, note) for a check with "select": "impact"."""
    import impact  # noqa: E402  (same scripts dir)
    icfg = impact.load_cfg(run.proj) if (run.proj / ".aeom" / impact.CONFIG).exists() else None
    if run.stage == "done" or not icfg:
        return cmd.replace("{specs}", ""), False, ""
    at = None
    if run.root != run.proj:                  # a sprint worktree: select over its own tree
        top = lib.git(run.proj, "rev-parse", "--show-toplevel")
        rel = Path(run.proj).resolve().relative_to(Path(top.strip()).resolve()) if top else Path(".")
        at = run.root / rel
    sel = impact.local_select(run.proj, icfg, at=at)
    impact.record(run.proj, sel)
    if sel["all"]:
        return cmd.replace("{specs}", ""), False, "impact: every test picked"
    specs = " ".join(f'"{s}"' for s in sel["selected"])
    return cmd.replace("{specs}", specs), True, f"impact: {len(sel['selected'])}/{sel['total_specs']} tests picked"


def run_check(run: Run, group: str, chk: dict) -> dict:
    cfg, cwd = run.cfg, run.cwd(chk)
    cmd, narrowed, note = chk["cmd"], False, ""
    if run.stage == "capability" and run.capability and chk.get("capability_cmd"):
        cmd, narrowed = chk["capability_cmd"].replace("{capability}", run.capability), True
    base = {"group": group, "name": chk["name"], "cmd": cmd, "cwd": str(cwd)}
    if chk.get("ci") and run.stage in {"full", "capability", "done"}:
        r = _from_ci(run, chk, base)
        if r is not None:
            return r
    if chk.get("select") == "impact" and not narrowed:
        cmd, narrowed, note = _impact_cmd(run, chk, cmd)
        base["cmd"] = cmd
        if note:
            base["impact"] = note
        if narrowed and cmd.strip() == chk["cmd"].replace("{specs}", "").strip():
            return {**base, "narrowed": True, "exit": 0, "pass": True, "duration_s": 0.0,
                    "tail": "impact: no test can be affected by this change"}
    if narrowed:
        base["narrowed"] = True

    key = run.key(group, chk, cmd) if run.reuse else None
    hit = run.lookup(key)
    if hit:
        return {**base, "exit": 0, "pass": True, "duration_s": 0.0, "reused": True,
                "reused_from": hit.get("at"), "saved_s": hit.get("duration_s", 0.0), "tail": ""}

    timeout = chk.get("timeout_s") or (cfg.get("timeouts_s") or {}).get(group) or 900
    retries = 0 if run.stage == "done" else int(chk.get("retry", 0))
    import contextlib
    import heavy  # noqa: E402  (same scripts dir)
    is_heavy = chk.get("heavy", group in ((cfg.get("heavy") or {}).get("groups") or []))
    ctx = heavy.heavy_lock(f"gate {group}/{chk['name']}", run.proj.name, wait_max_s=float(
        (cfg.get("heavy") or {}).get("wait_max_s", 1200))) if is_heavy else contextlib.nullcontext()
    try:
        lk = ctx.__enter__()
    except heavy.HeavyBusy as e:              # red, saying who holds the machine; nothing ran
        return {**base, "exit": 75, "pass": False, "duration_s": 0.0, "tail": str(e), "heavy_busy": True}
    if not is_heavy:
        lk = None
    try:                                      # one heavy run at a time on this machine (heavy.py)
        code, out, dur = _once(cmd, cwd, timeout, run.env)
        attempts, total = 1, dur
        first_tail = ""
        while code != 0 and attempts <= retries:
            first_tail = first_tail or "\n".join(out.strip().splitlines()[-20:])
            code, out, dur = _once(cmd, cwd, timeout, run.env)
            attempts += 1
            total = round(total + dur, 1)
        loaded = code == 124 and not is_heavy and _machine_loaded()
        if loaded:                             # a timeout while another heavy run holds the machine says nothing
            code, out, dur = _once(cmd, cwd, timeout * 2, run.env)   # about the code: once more, with room
            attempts += 1
            total = round(total + dur, 1)
    finally:
        ctx.__exit__(None, None, None)
    r = {**base, "exit": code, "pass": code == 0, "duration_s": total,
         "tail": "\n".join(out.strip().splitlines()[-TAIL_LINES:])}
    if is_heavy and getattr(lk, "waited_s", 0):
        r["heavy_wait_s"] = lk.waited_s
    if loaded:
        r["timeout_under_load"] = True        # probation 2026-12-06: fast/lint hit 165 s against 120 s mid-e2e
    if attempts > 1:
        r["attempts"] = attempts
        if r["pass"]:
            r["flaky"], r["first_failure_tail"] = True, first_tail
    run.remember(key, r)
    return r


def run_group(run: Run, group: str, checks: list[dict]) -> list[dict]:
    """Checks marked parallel run side by side first; the rest follow in order. At --stage fast the first
    failure ends the group (fast feedback: one failure is enough)."""
    out: dict[str, dict] = {}
    par = [c for c in checks if c.get("parallel")]
    seq = [c for c in checks if not c.get("parallel")]
    if len(par) > 1:
        workers = max(1, min(int(run.cfg.get("gate_workers", 4)), len(par)))
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for c, r in zip(par, ex.map(lambda c: run_check(run, group, c), par)):
                out[c["name"]] = r
    else:
        seq = par + seq
    stop = run.stage == "fast" and any(not r["pass"] for r in out.values())
    for c in seq:
        if stop:
            break
        out[c["name"]] = run_check(run, group, c)
        stop = run.stage == "fast" and not out[c["name"]]["pass"]
    return [out[c["name"]] for c in checks if c["name"] in out]


def last_red(proj: Path, stage: str) -> set[tuple[str, str]] | None:
    """(group, name) of every check the latest complete saved run of `stage` left red or skipped."""
    files = sorted((proj / ".aeom" / "evidence").glob(f"gate-{stage}-*.json"))
    for f in reversed(files):
        try:
            rep = lib.load_json(f)
        except ValueError:
            continue
        if rep.get("partial"):
            continue
        red = {(c["group"], c["name"]) for c in rep.get("checks", []) if not c.get("pass")}
        red |= {(c["group"], c["name"]) for c in rep.get("skipped", [])}
        return red
    return None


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


def _lane_checks(proj: Path, path: str, rep: dict) -> list[dict] | None:
    """Checks of a green background lane (lane.py) that may stand in for running them here."""
    p = Path(path)
    if not p.is_absolute():
        p = proj / path
    try:
        lane = lib.load_json(p)
    except Exception:  # noqa: BLE001
        rep["problems"].append(f"lane evidence not readable: {p}")
        return None
    sha = lane.get("lane_sha")
    if not (p.name.startswith("lane-") and lane.get("result") == "green" and lane.get("stage") == "full"
            and sha and not lane.get("partial") and not lane.get("narrowed")):
        rep["problems"].append(f"{p.name} is not a green, complete, full-stage lane report")
        return None
    if lib.git(proj, "merge-base", "--is-ancestor", sha, "HEAD") is None:
        rep["problems"].append(f"lane commit {sha[:12]} is not in this branch's history")
        return None
    rep["lane"] = {"evidence": p.name, "sha": sha}
    return [{**c, "from_lane": sha[:12]} for c in lane.get("checks", [])]


def run_gate(proj: Path, stage: str, capability: str | None = None, save: bool = True, *,
             reuse: bool = True, keep_going: bool = False, only_failed: bool = False, source: str = "cli",
             root: Path | None = None, env: dict | None = None, lane_evidence: str | None = None,
             lane_sha: str | None = None, names: list[str] | None = None) -> dict:
    proj = proj.resolve()
    rep = {"project": proj.name, "stage": stage, "capability": capability, "source": source,
           "started": lib.utc_now(), "checks": [], "skipped": [], "problems": [], "warnings": []}
    cfg = lib.load_build_config(proj)
    if cfg is None:
        rep["problems"].append("no .aeom/build.json — the build has no machine-readable binding "
                               "(run retrofit_project.py, then fill it in the contracts phase)")
    else:
        for e in lib.validate_against("build_config.schema.json", cfg):
            rep["problems"].append(f"build.json schema: {e}")
    if rep["problems"]:
        return _finish(proj, rep, save)
    if lane_sha:
        rep["lane_sha"] = lane_sha
    if save:                                  # evidence is bound to the code it ran on (check_transition)
        rep["_tree_root"] = str((root or proj).resolve() / cfg.get("project_root", "."))
        rep["tree"] = lib.content_tree(Path(rep["_tree_root"]))
        head = lib.git(proj, "rev-parse", "HEAD")
        rep["head"] = head.strip() if head else None

    services = []
    dep = proj / ".aeom" / "external_deps.json"
    if dep.exists():
        try:
            services = [s["service"] for s in lib.load_json(dep).get("services", [])]
        except Exception:  # noqa: BLE001
            pass

    only: set[tuple[str, str]] | None = None
    if only_failed:
        only = last_red(proj, stage)
        if not only:
            rep["problems"].append(f"--only-failed: no saved {stage} run with red or skipped checks to re-run")
            return _finish(proj, rep, save)
        rep["partial"] = True

    if names:
        rep["partial"] = True
    run = Run(proj, cfg, stage, capability, reuse, source, root, env)
    fail_fast = bool(cfg.get("fail_fast", True)) and not keep_going and only is None and not names
    groups = STAGE_GROUPS[stage]
    lane_checks = _lane_checks(proj, lane_evidence, rep) if lane_evidence else None
    if lane_evidence and lane_checks is None:
        return _finish(proj, rep, save)

    if lane_checks is not None:
        rep["checks"] = lane_checks
    else:
        for n, group in enumerate(groups):
            checks = cfg["checks"].get(group) or []
            if not checks:
                if group in {"fast", "full"}:
                    rep["problems"].append(f"checks.{group} is empty — a gate with nothing to run is theatre")
                elif group == "live" and services:
                    rep["problems"].append(f"external services {services} but checks.live is empty — "
                                           f"nothing proves the build against reality (AIP-008)")
                elif group == "mutation":
                    rep["warnings"].append("checks.mutation not configured — test strength is unmeasured")
                elif group == "invariant" and "multi-tenant" in (lib.project_config(proj).get("traits") or []) \
                        and lib.rules_level(proj) >= lib.RULES_011:
                    rep["problems"].append("a multi-tenant project needs a permanent invariant check that one "
                                           "tenant can never see another tenant's data (checks.invariant is empty)")
                continue
            if only is not None:
                checks = [c for c in checks if (group, c["name"]) in only]
                if not checks:
                    continue
            if names:
                checks = [c for c in checks if c["name"] in names]
                if not checks:
                    continue
            results = run_group(run, group, checks)
            rep["checks"] += results
            ran = {r["name"] for r in results}
            rep["skipped"] += [{"group": group, "name": c["name"]} for c in checks if c["name"] not in ran]
            if fail_fast and any(not r["pass"] for r in results):
                for later in groups[n + 1:]:
                    rep["skipped"] += [{"group": later, "name": c["name"]}
                                       for c in (cfg["checks"].get(later) or [])]
                break
    run.flush()
    _log_runs(proj, rep)
    if any(c.get("narrowed") for c in rep["checks"]):
        rep["narrowed"] = True
    flaky = [c["name"] for c in rep["checks"] if c.get("flaky")]
    if flaky:
        rep["warnings"].append(f"FLAKY: {flaky} passed only on a re-run — fix before the slice closes "
                               f"(no retries at --stage done)")

    import defects  # noqa: E402  (same scripts dir)
    opened = defects.open_defects(proj)
    blockers = [d["id"] for d in opened if d["severity"] == "blocker"]
    if blockers:
        rep["problems"].append(f"open BLOCKER defect(s) {blockers} — the build stops until each is resolved "
                               f"with the owner's acknowledgement (defects.py resolve)")
    import impact  # noqa: E402  (same scripts dir)
    rep["problems"] += impact.open_problems(proj)          # AIP-012: CI misses and a CI that runs no tests
    majors = [d["id"] for d in opened if d["severity"] == "major"
              and (stage == "done" or (stage == "capability" and d.get("capability") == capability))]
    if majors:
        rep["problems"].append(f"open MAJOR defect(s) {majors} — fix before "
                               f"{'the release' if stage == 'done' else 'the capability closes'}")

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


def _log_runs(proj: Path, rep: dict) -> None:
    """Every executed or reused check, saved run or not: the data behind 'where does build time go'."""
    if not (proj / ".aeom").exists():
        return
    try:
        ev = lib.evidence_dir(proj)
        for c in rep["checks"]:
            if c.get("from_lane"):
                continue
            rec = {"ts": rep["started"], "source": rep.get("source"), "stage": rep["stage"], "group": c["group"],
                   "name": c["name"], "pass": c["pass"], "duration_s": c["duration_s"]}
            for k in ("reused", "saved_s", "attempts", "flaky", "narrowed"):
                if c.get(k):
                    rec[k] = c[k]
            lib.append_jsonl(ev / "check_timings.jsonl", rec)
            if c.get("flaky"):
                lib.append_jsonl(ev / "flaky_log.jsonl", {"ts": rep["started"], "stage": rep["stage"],
                                                          "group": c["group"], "name": c["name"],
                                                          "attempts": c.get("attempts"),
                                                          "first_failure_tail": c.get("first_failure_tail", "")})
    except OSError:
        pass


def _finish(proj: Path, rep: dict, save: bool) -> dict:
    tree_root = rep.pop("_tree_root", None)
    if tree_root and rep.get("tree") and lib.content_tree(Path(tree_root)) != rep["tree"]:
        rep["tree_changed"] = True            # someone edited the tree while the gate ran: it proves nothing
        rep["warnings"].append("the product tree changed while the gate ran: this report is not evidence for a "
                               "transition; run the gate again on a quiet tree")
    failed = [c["name"] for c in rep["checks"] if not c["pass"]]
    rep["failed_checks"] = failed
    rep["result"] = "green" if not failed and not rep["problems"] else "red"
    rep["duration_s"] = round(sum(c.get("duration_s", 0) for c in rep["checks"]), 1)
    rep["saved_s"] = round(sum(c.get("saved_s", 0) for c in rep["checks"]), 1)
    rep["finished"] = lib.utc_now()
    if save and (proj / ".aeom").exists():
        kind = f"partial-{rep['stage']}" if rep.get("partial") else rep["stage"]
        path = lib.evidence_dir(proj) / f"gate-{kind}-{lib.stamp()}.json"
        path.write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
        rep["evidence_path"] = str(path.relative_to(proj)).replace("\\", "/")
    return rep


def render(rep: dict) -> str:
    notes = "".join(f" [{k.upper()}]" for k in ("partial", "narrowed") if rep.get(k))
    lines = [f"build_gate {rep['stage']}{' ' + rep['capability'] if rep.get('capability') else ''}"
             f" — {rep['project']}: {rep['result'].upper()}{notes}"]
    for c in rep["checks"]:
        if c.get("reused"):
            lines.append(f"  REUSE {c['group']}/{c['name']}  (green on this tree at {c.get('reused_from')}, "
                         f"saved {c.get('saved_s', 0)}s)")
            continue
        tag = "PASS" if c["pass"] else "FAIL"
        extra = f", FLAKY after {c['attempts']} attempts" if c.get("flaky") else ""
        lane = f", lane {c['from_lane']}" if c.get("from_lane") else ""
        lane += f", from CI {c['from_ci']}" if c.get("from_ci") else ""
        lane += f", {c['impact']}" if c.get("impact") else ""
        lines.append(f"  {tag}  {c['group']}/{c['name']}  (exit {c['exit']}, {c['duration_s']}s{extra}{lane})")
    if rep.get("skipped"):
        lines.append("  SKIPPED after the first red group: "
                     + ", ".join(f"{c['group']}/{c['name']}" for c in rep["skipped"])
                     + "  (--keep-going runs everything)")
    for p in rep["problems"]:
        lines.append(f"  PROBLEM  {p}")
    for w in rep["warnings"]:
        lines.append(f"  WARN  {w}")
    for c in rep["checks"]:
        if not c["pass"]:
            lines.append(f"\n--- {c['group']}/{c['name']} output (tail) ---\n{c['tail']}")
    if rep.get("partial"):
        lines.append("\nPARTIAL run: confirm with a complete run before claiming anything.")
    if rep.get("evidence_path"):
        lines.append(f"\nevidence: {rep['evidence_path']}")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--stage", required=True, choices=list(STAGE_GROUPS))
    ap.add_argument("--capability")
    ap.add_argument("--no-save", action="store_true")
    ap.add_argument("--no-reuse", action="store_true", help="run every check even if it was green on this tree")
    ap.add_argument("--keep-going", action="store_true", help="do not stop after the first red group")
    ap.add_argument("--only-failed", action="store_true",
                    help="re-run what the last saved run of this stage left red or skipped (a partial report)")
    ap.add_argument("--source", default="cli", help="who ran the gate (cli, post-edit, stop, session-end, lane)")
    ap.add_argument("--lane-evidence", help="with --stage capability: a green lane report standing in for the checks")
    ap.add_argument("--checks", help="comma list: run only these checks (a partial report)")
    ap.add_argument("--worktree", help="run in this sprint worktree (worktree.py), with its slot's environment")
    ap.add_argument("--json", dest="as_json", action="store_true")
    a = ap.parse_args()
    proj = Path(a.project).resolve()
    if not (proj / ".aeom" / "project.json").exists():
        lib.die(f"{proj} is not an AEOM project")
    root = env = None
    if a.worktree:
        wt = lib.worktree_of(Path(a.worktree))
        if not wt:
            lib.die(f"{a.worktree} is not a sprint worktree (no {lib.WORKTREE_MARKER}; open one with worktree.py)")
        marker, root = wt
        if Path(marker.get("project", "")).resolve() != proj:
            lib.die(f"{a.worktree} belongs to {marker.get('project')}, not {proj}")
        env = marker.get("env") or None
    if a.stage == "capability" and not a.capability:
        lib.die("--stage capability needs --capability CAP-xx")
    if a.lane_evidence and a.stage != "capability":
        lib.die("--lane-evidence is only for --stage capability")
    rep = run_gate(proj, a.stage, a.capability, save=not a.no_save, reuse=not a.no_reuse,
                   keep_going=a.keep_going, only_failed=a.only_failed, source=a.source,
                   lane_evidence=a.lane_evidence, root=root, env=env,
                   names=[x.strip() for x in a.checks.split(",") if x.strip()] if a.checks else None)
    print(json.dumps(rep, indent=2) if a.as_json else render(rep))
    return 0 if rep["result"] == "green" else 1


if __name__ == "__main__":
    sys.exit(main())
