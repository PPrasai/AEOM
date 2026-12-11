#!/usr/bin/env python3
"""aeom_hook — deterministic enforcement of AEOM's hard rules via Claude Code hooks.

Implements AIP-aeom-core-006. Installed at the workspace root by
scripts/install_workspace.py; the settings point at THIS file, so any change here
applies to every project immediately (no copies).

    run.sh pre   (PreToolUse:  Edit|Write|MultiEdit|NotebookEdit|Bash)
    run.sh post  (PostToolUse: Edit|Write|MultiEdit|NotebookEdit)
    run.sh stop  (Stop)

PreToolUse — DENY:
  1. any write to a project or AEOM ledger.json (state moves only via check_transition.py);
  2. edits to an artifact whose state is frozen/implemented/verified/superseded/rejected
     (change goes through raise_change_request);
  3. edits that change an artifact's `state:` line (only check_transition.py moves state);
  4. edits to acceptance.json once its ACC has left draft/revise (verdicts via acceptance.py mark);
  5. writes to harness-written evidence (gate-*.json, acceptance_log.jsonl, build_session.json);
  6. during an ACTIVE build session: build.json#locked_paths, build.json itself,
     external_deps.json, and anything under aeom/ (methodology is not edited mid-build);
  7. Bash commands that visibly rewrite a ledger or an artifact's state (best-effort pattern match);
  8. (AIP-aeom-core-011) during an ACTIVE build session: `git commit --no-verify` / `-n` in the building project,
     so a pre-commit hook (lint of staged files) cannot be skipped.
  9. (live estate, 2026-12-07) in EVERY session: a shell command that would change something live (scripts/live_guard.py
     classify: a write over ssh to a live host, a GitHub secret/variable/workflow/merge on a live repository, a push to
     a deploy branch, stopping a protected process, a deploy command), unless the owner opened a window with
     `live_guard.py allow` from their own terminal; and any agent edit of the register or of the window file.

PostToolUse — feedback (blocks with the failure so the agent fixes it now):
  * artifact .md edited  -> lint_frontmatter;
  * code edited during an active session (build.json#fast_check_globs) -> build_gate --stage fast, or only the
    fast checks named in build.json#post_edit_checks when that is a list (AIP-aeom-core-011).

Stop — during an active session the agent may not end its turn while
build_gate --stage <build.json#stop_stage> is red (default fast since AIP-aeom-core-011; the full stage is proven
at capability close). After 3 consecutive blocks the stop
is allowed, the red result is written to evidence, and escalation is announced
(governance_rules.json#model_tiering: 3 failed attempts -> escalate).

Session binding (AIP-aeom-core-009) — the build belongs to the Claude session that runs
`build_session.py start|status|end` or `build_gate.py` for it (.aeom/build_owner.json). Another session in
the same workspace (a planner) is not held to that build's Stop gate or post-edit fast checks. The locks
in rule 6 still apply to every session.

Failure policy: hook errors FAIL OPEN (exit 0, logged to <workspace>/.claude/aeom-hook-errors.log)
so a broken hook never bricks a session; the same rules are re-checked by check_transition.py,
acceptance.py and build_gate.py, which do not depend on hooks.
No third-party imports here (pyyaml may be absent where hooks run).
"""
from __future__ import annotations

import datetime
import fnmatch
import json
import os
import re
import subprocess
import sys
import traceback
from pathlib import Path

AEOM = Path(__file__).resolve().parent.parent
WORKSPACE = AEOM.parent
SCRIPTS = AEOM / "scripts"
IMMUTABLE = {"frozen", "implemented", "verified", "superseded", "rejected"}
SEALABLE = {"draft", "revise"}
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
SHELL_TOOLS = {"Bash", "PowerShell"}   # a command from either shell gets the same checks
MAX_STOP_BLOCKS = 3
OWNER_FILE = "build_owner.json"   # AIP-aeom-core-009: the Claude session that drives the build
BIND_CMD = re.compile(r"build_session\.py\b[^;&|\n]*\b(start|status|end)\b|build_gate\.py\b")
READINESS_CMD = re.compile(r"build_session\.py\b[^;&|\n]*\breadiness\b")
PROJECT_ARG = re.compile(r"""--project[ =]+("([^"]+)"|'([^']+)'|([^\s;&|]+))""")
HARNESS_SCRIPTS = re.compile(r"(check_transition|init_project|init_aeom_ledger|acceptance|build_session|"
                             r"build_gate|retrofit_project|report_metrics|build_knowledge_index|"
                             r"lint_frontmatter|check_fixtures|install_workspace|"
                             r"scope_matrix|cold_read|context_pack|findings|defects|knowledge|lane|"
                             r"knowledge_vcs|starter|check_baseline_coverage|stability)\.py")
# AIP-aeom-core-011: files only the harness scripts write (evidence cannot be hand-authored).
HARNESS_FILES = {"acceptance_log.jsonl", "build_session.json", OWNER_FILE, "check_timings.jsonl", "flaky_log.jsonl",
                 "sessions.jsonl", "defects.jsonl", "findings.jsonl", "escalations.jsonl", "scope_signoff.json",
                 # AIP-aeom-core-012: the CI loop's state (impact.py writes it; .aeom/impact/adapters/ too)
                 "misses.jsonl", "ci_state.json", "replays.json", "selections.jsonl", "verify_log.jsonl",
                 # parallel implementers: the worktree registry and each worktree's marker (worktree.py)
                 "worktrees.json"}
WORKTREE_MARKER = ".aeom-worktree.json"
# heavy.py run -- <cmd> waits its turn; stability.py takes the same lock around its run
HEAVY_WRAPPED = re.compile(r"heavy\.py[\"']?\s+run\b|stability\.py[\"']?\s")
# build bindings: frozen for the length of a build session
BINDINGS = (".aeom/build.json", ".aeom/external_deps.json", ".aeom/impact.json")
HARNESS_PREFIXES = ("gate-", "lane-", "toolchain-proof-", "cold-read-", "stability-")
COMMIT_VALUE_FLAGS = {"-m", "-F", "-C", "-c", "-t", "--message", "--file", "--reuse-message",
                      "--reedit-message", "--template", "--author", "--date", "--fixup", "--squash", "--cleanup"}
# A shell redirect is `>`/`>>` at the start of a word (after a space, `(`, or a fd number), never `->`, `=>`, `>=` or
# a comparison inside code (`x>1`): those made read-only Python one-liners look like writes (probation 2026-12-06).
# `open(` counts only with a write mode as its second argument, and `json.dump(` only as the call, never `json.dumps`.
WRITE_OPS = re.compile(r"((?:^|[\s(;&|])\d?>>?(?![=>&])|\btee\b|\bsed\s+(-[a-zA-Z]*i|--in-place)|\bperl\s+-[a-zA-Z]*i|"
                       r"\bmv\b|\bcp\b|\brm\b|\btruncate\b|Set-Content|Add-Content|Out-File|Clear-Content|New-Item|"
                       r"Copy-Item|Move-Item|Remove-Item|Rename-Item|WriteAll|"
                       r"open\([^,)]*,\s*(?:mode\s*=\s*)?['\"][^'\"]*[wax+]|write_text|write_bytes|json\.dump\()", re.I)
HARMLESS_REDIRECTS = re.compile(r"\d?>&\d|\d?>>?\s*(/dev/null|\$null|NUL)\b", re.I)
FM_STATE_RE = re.compile(r"^state:\s*['\"]?([a-z_]+)", re.M)
FM_ID_RE = re.compile(r"^artifact_id:\s*['\"]?([A-Z]+-[a-z0-9-]+-[0-9]{3,})", re.M)
FM_TYPE_RE = re.compile(r"^artifact_type:\s*['\"]?([a-z_]+)", re.M)


# --------------------------------------------------------------------------- utils

def out(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj))
    sys.stdout.flush()


def deny(reason: str) -> None:
    out({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                "permissionDecisionReason": f"AEOM: {reason}"}})


def frontmatter(text: str) -> str | None:
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    return text[3:end] if end != -1 else None


def artifact_info(path: Path) -> tuple[str | None, str | None, str | None]:
    """(artifact_id, artifact_type, state) without yaml."""
    try:
        fm = frontmatter(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None, None, None
    if not fm:
        return None, None, None
    i, t, s = FM_ID_RE.search(fm), FM_TYPE_RE.search(fm), FM_STATE_RE.search(fm)
    return (i.group(1) if i else None, t.group(1) if t else None, s.group(1) if s else None)


def find_project(p: Path) -> Path | None:
    p = p.resolve()
    for parent in [p] + list(p.parents):
        if (parent / ".aeom" / "project.json").exists():
            return parent
    return None


def worktree_of(p: Path) -> tuple[dict, Path] | None:
    """(marker, worktree root) when p lies in a sprint worktree (worktree.py open). A worktree has no .aeom/ of its
    own; its marker names the project whose rules apply there."""
    p = p.resolve()
    for parent in [p] + list(p.parents):
        m = parent / WORKTREE_MARKER
        if m.is_file():
            try:
                return json.loads(m.read_text(encoding="utf-8")), parent
            except Exception:
                return None
    return None


def locate(p: Path) -> tuple[Path | None, Path | None, dict | None]:
    """(project, root that paths are relative to, worktree marker or None)."""
    wt = worktree_of(p)
    if wt:
        marker, root = wt
        proj = Path(marker.get("project") or "")
        return (proj if (proj / ".aeom" / "project.json").exists() else None), root, marker
    proj = find_project(p)
    return proj, proj, None


def owned_by_other(proj: Path, marker: dict, rel: str) -> str | None:
    """The other open sprint that owns rel (worktree.py --owns), if any."""
    try:
        reg = load_json(proj / ".aeom" / "worktrees.json").get("open", {})
    except Exception:
        return None
    for sprint, w in reg.items():
        if sprint != marker.get("sprint") and w.get("owns") and matches(rel, w["owns"]):
            return sprint
    return None


def load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def session(proj: Path) -> dict | None:
    sp = proj / ".aeom" / "build_session.json"
    try:
        s = load_json(sp)
        return s if s.get("active") else None
    except Exception:
        return None


def build_cfg(proj: Path) -> dict:
    try:
        return load_json(proj / ".aeom" / "build.json")
    except Exception:
        return {}


def rel_to(path: Path, base: Path) -> str | None:
    try:
        return str(path.resolve().relative_to(base.resolve())).replace("\\", "/")
    except ValueError:
        return None


def matches(rel: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(rel, pat.rstrip("/*") + "/*")
               or rel == pat.rstrip("/*") for pat in patterns)


def target_path(event: dict) -> Path | None:
    ti = event.get("tool_input") or {}
    raw = ti.get("file_path") or ti.get("notebook_path") or ti.get("path")
    if not raw:
        return None
    p = Path(raw)
    if not p.is_absolute():
        p = Path(event.get("cwd") or ".") / p
    return p


def proposed_texts(event: dict) -> list[tuple[str, str]]:
    """(old, new) fragments the tool is about to write."""
    tool, ti = event.get("tool_name"), event.get("tool_input") or {}
    if tool == "Edit":
        return [(ti.get("old_string", ""), ti.get("new_string", ""))]
    if tool == "MultiEdit":
        return [(e.get("old_string", ""), e.get("new_string", "")) for e in ti.get("edits", [])]
    if tool == "Write":
        return [("", ti.get("content", ""))]
    return []


def log_error(where: str) -> None:
    try:
        d = WORKSPACE / ".claude"
        d.mkdir(exist_ok=True)
        with (d / "aeom-hook-errors.log").open("a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.datetime.now().isoformat()}] {where}\n{traceback.format_exc()}")
    except Exception:
        pass


def run_script(args: list[str], timeout: int) -> tuple[int, str]:
    try:
        p = subprocess.run([sys.executable, *args], capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
        return p.returncode, ((p.stdout or "") + (p.stderr or "")).strip()
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout}s"


# --------------------------------------------------------------------------- PreToolUse

def live_guard():
    """scripts/live_guard.py (standard library only), or None when it cannot be loaded (fail open, logged)."""
    try:
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        import live_guard as lg   # noqa: PLC0415
        return lg
    except Exception:
        log_error("live_guard import")
        return None


def live_change(event: dict, cmd: str) -> str | None:
    """Rule 9: the reason to refuse a shell command that changes something live, or None."""
    lg = live_guard()
    if lg is None:
        return None
    reg = lg.load_register()
    why = lg.classify(cmd, reg, event.get("cwd"))
    if not why:
        return None
    if "owner opens" not in why and lg.window():
        return None
    return (f"this would change something LIVE: {why}. Live services belong to the owner (playbooks/live_change.md). "
            f"Take `python aeom/scripts/live_guard.py snapshot` first, then ask the owner to open a window from their "
            f"own terminal (`python aeom/scripts/live_guard.py allow --minutes 30 --reason \"...\"`) or to run the "
            f"command themselves; after the change run `live_guard.py check`. If this is only a read, rephrase it.")


def live_file(path: Path) -> str | None:
    """Rule 9: the register and the window file are not edited by an agent outside an owner window."""
    lg = live_guard()
    if lg is None:
        return None
    try:
        rp, wf = lg.register_path().resolve(), lg.allow_file().resolve()
        p = path.resolve()
    except OSError:
        return None
    if p == wf:
        return "the live-change window is opened only by the owner (`live_guard.py allow` in their own terminal)"
    if p == rp and not lg.window():
        return ("the live-estate register is what keeps live services safe: an agent changes it only inside an owner "
                "window. Propose the change to the owner instead.")
    return None


def pre(event: dict) -> None:
    tool = event.get("tool_name")
    if tool in SHELL_TOOLS:
        return pre_bash(event)
    if tool not in EDIT_TOOLS:
        return
    path = target_path(event)
    if path is None:
        return
    why = live_file(path)
    if why:
        return deny(why)
    name = path.name
    parts = [x.lower() for x in path.parts]

    # 1. ledgers
    if name == "ledger.json" and ".aeom" in parts:
        return deny("ledger.json is written only by check_transition.py / init tooling. "
                    "Move state with `python aeom/scripts/check_transition.py --artifact … --trigger …`.")
    if name == WORKTREE_MARKER:
        return deny(f"{name} is written only by worktree.py (it tells the hooks which project's rules apply).")
    # 5. harness-written evidence
    if ".aeom" in parts and (name in HARNESS_FILES or is_adapter_snapshot(parts)
                             or (name.startswith(HARNESS_PREFIXES) and name.endswith(".json"))):
        return deny(f"{name} is written only by the harness scripts (acceptance.py, build_gate.py, "
                    f"build_session.py, defects.py, findings.py, cold_read.py, scope_matrix.py, lane.py). "
                    f"Evidence cannot be hand-authored.")

    existing = path.exists()
    # 2'. new artifacts are born in draft
    if not existing and path.suffix == ".md" and tool == "Write":
        content = (event.get("tool_input") or {}).get("content", "")
        fm = frontmatter(content) or ""
        s, i = FM_STATE_RE.search(fm), FM_ID_RE.search(fm)
        if i and s and s.group(1) != "draft":
            return deny(f"new artifact {i.group(1)} must be created in state 'draft' (got '{s.group(1)}'); "
                        f"it advances only through check_transition.py.")
    # 2/3. artifacts
    if existing and path.suffix == ".md":
        aid, atype, state = artifact_info(path)
        if aid and state in IMMUTABLE:
            return deny(f"{aid} is '{state}'. Frozen knowledge is changed only via "
                        f"`check_transition.py --trigger raise_change_request` with a Discovery as evidence.")
        if aid:
            for old, new in proposed_texts(event):
                ns, os_ = FM_STATE_RE.search(new), FM_STATE_RE.search(old)
                if tool == "Write":
                    if ns and state and ns.group(1) != state:
                        return deny(f"{aid}: changing `state:` by hand ({state} -> {ns.group(1)}). "
                                    f"Only check_transition.py moves state.")
                elif ns and (not os_ or ns.group(1) != os_.group(1)):
                    return deny(f"{aid}: editing the `state:` line by hand. Only check_transition.py moves state.")
    # 4. acceptance data
    if name == "acceptance.json" and ".aeom" in parts:
        for md in path.parent.glob("*.md"):
            aid, atype, state = artifact_info(md)
            if atype == "acceptance_suite" and state and state not in SEALABLE:
                return deny(f"acceptance.json belongs to {aid} which is '{state}'. Items are frozen; "
                            f"verdicts go through `acceptance.py mark`; changing items needs raise_change_request.")

    # 6. build-session locks
    if rel_to(path, AEOM) is not None and active_projects(event):
        return deny("an implementation session is active: the AEOM methodology (aeom/) is not edited "
                    "mid-build. Log a Discovery; methodology changes go through an AIP in a planning session.")
    proj, root, marker = locate(path if existing else path.parent)
    if proj and session(proj):
        rel = rel_to(path, root) or ""
        if marker:
            other = owned_by_other(proj, marker, rel)
            if other:
                return deny(f"{rel} belongs to sprint {other} (worktree.py --owns). Ask the orchestrator: it "
                            f"sequences the change or moves the file to this sprint.")
        if rel in BINDINGS:
            return deny(f"{rel} is the frozen build binding; changing gates or external contracts mid-build "
                        f"needs a Discovery and a governed change, not an edit.")
        locked = build_cfg(proj).get("locked_paths") or []
        if rel and matches(rel, locked):
            return deny(f"{rel} is a locked path (build.json#locked_paths: acceptance tests / real fixtures). "
                        f"The build agent makes tests pass by changing the product, never the tests. "
                        f"If the test is wrong, log a Discovery.")


def is_adapter_snapshot(parts: list[str]) -> bool:
    """.aeom/impact/adapters/*: the adapter a miss was recorded with, written by impact.py only."""
    return any(parts[i:i + 3] == [".aeom", "impact", "adapters"] for i in range(len(parts)))


def shell_writes_protected(event: dict, cmd: str) -> str | None:
    """Best effort: a shell command that writes a harness-written file, or (during a build session) a build binding
    or a locked path. Returns the reason to deny. Commands that run the harness scripts are not checked."""
    w = HARMLESS_REDIRECTS.sub(" ", cmd)
    if not WRITE_OPS.search(w):
        return None
    norm = w.replace("\\", "/")
    for f in sorted(HARNESS_FILES - {"build_session.json", OWNER_FILE}):
        if f in norm:
            return f"this command appears to write {f}, which only the harness scripts write"
    if ".aeom/impact/adapters" in norm:
        return "this command appears to write an adapter snapshot (.aeom/impact/adapters/), which only impact.py writes"
    for proj in active_projects(event):
        for b in BINDINGS:
            if b in norm or (proj.name + "/" + b) in norm:
                return f"an implementation session is active: {b} is a frozen build binding"
        for pat in build_cfg(proj).get("locked_paths") or []:
            lit = re.split(r"[*?\[]", pat)[0].rstrip("/")
            if len(lit) >= 4 and lit in norm:
                return (f"an implementation session is active: this command appears to write under the locked path "
                        f"{pat} (build.json#locked_paths)")
    return None


def heavy_unwrapped(event: dict, cmd: str) -> str | None:
    """A heavy command (build.json#heavy.patterns) not run through heavy.py, while the project's build is active:
    two at once run the machine out of memory."""
    for proj in active_projects(event):
        pats = (build_cfg(proj).get("heavy") or {}).get("patterns") or []
        hit = next((p for p in pats if p and p in cmd), None)
        if hit and not HEAVY_WRAPPED.search(cmd):
            return (f"`{hit}` is a heavy run (build.json#heavy.patterns): one at a time on this machine. Run it as "
                    f"`python <aeom>/scripts/heavy.py run --label <what> -- <command>`; it waits its turn.")
    return None


def bind_owner(event: dict, cmd: str) -> None:
    """Tie a project's build to the Claude session that drives it (AIP-aeom-core-009), so a planning session working
    in the same workspace at the same time is not held to the build's Stop gate or its post-edit checks. The session
    that runs `build_session.py start|status|end` or `build_gate.py` for a project becomes its owner (re-binding
    after a /clear or a resumed session); `build_session.py readiness` never binds."""
    sid = event.get("session_id")
    if not sid or not BIND_CMD.search(cmd) or READINESS_CMD.search(cmd):
        return
    m = PROJECT_ARG.search(cmd)
    if not m:
        return
    p = Path(m.group(2) or m.group(3) or m.group(4))
    if not p.is_absolute():
        p = Path(event.get("cwd") or ".") / p
    proj = find_project(p) if p.exists() else None
    if proj:
        (proj / ".aeom" / OWNER_FILE).write_text(json.dumps(
            {"session_id": sid, "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
             "cmd": cmd[:200]}, indent=2), encoding="utf-8")


def owned_elsewhere(proj: Path, event: dict) -> bool:
    """True when the project's build belongs to another Claude session (see bind_owner). Without a session id in
    the event or an owner on file, the build applies to every session, as before AIP-009."""
    sid = event.get("session_id")
    if not sid:
        return False
    try:
        owner = load_json(proj / ".aeom" / OWNER_FILE).get("session_id")
    except Exception:
        return False
    return bool(owner) and owner != sid


def commit_skips_hooks(cmd: str) -> bool:
    """True when the command runs `git commit` with --no-verify or -n (AIP-aeom-core-011). The words of a commit
    message are never read as flags."""
    import shlex
    for seg in re.split(r"&&|\|\||;|\n|\|", cmd):
        if not re.search(r"\bgit\b.*\bcommit\b", seg):
            continue
        try:
            toks, strict = shlex.split(seg, posix=True), True
        except ValueError:                      # an open quote (a heredoc message): read up to the message only
            toks, strict = seg.split(), False
        if "commit" not in toks:
            continue
        rest, skip = toks[toks.index("commit") + 1:], False
        for t in rest:
            if skip:
                skip = False
                continue
            if t in COMMIT_VALUE_FLAGS:
                if not strict:
                    break
                skip = True
                continue
            if t == "--no-verify" or (re.fullmatch(r"-[a-zA-Z]+", t) and "n" in t[1:]):
                return True
            if t == "--":
                break
    return False


def pre_bash(event: dict) -> None:
    cmd = (event.get("tool_input") or {}).get("command", "")
    if cmd:
        live = live_change(event, cmd)
        if live:
            return deny(live)
        bind_owner(event, cmd)
    if cmd and "commit" in cmd and commit_skips_hooks(cmd):
        cwd = Path(event.get("cwd") or ".")
        here = locate(cwd)[0]
        norm = cmd.replace("\\", "/").lower()
        for proj in active_projects(event):
            if (here is not None and here.resolve() == proj.resolve()) or proj.name.lower() in norm:
                return deny(f"an implementation session is active for {proj.name}: `git commit --no-verify` / `-n` "
                            f"skips the pre-commit checks. Commit without it and fix what the hook reports.")
    if not cmd or HARNESS_SCRIPTS.search(cmd):
        return
    heavy = heavy_unwrapped(event, cmd)
    if heavy:
        return deny(heavy)
    why = shell_writes_protected(event, cmd)
    if why:
        return deny(why + " (best-effort match; rephrase if this is a read).")
    w = HARMLESS_REDIRECTS.sub(" ", cmd)      # `2>/dev/null` and `2>&1` write nothing
    if "ledger.json" in cmd and WRITE_OPS.search(w):
        return deny("this command appears to write a ledger.json. Ledgers change only through "
                    "check_transition.py (best-effort match; rephrase if this is a read).")
    if re.search(r"\.aeom", cmd) and re.search(r"state:", cmd) and WRITE_OPS.search(w):
        return deny("this command appears to rewrite an artifact's `state:`. Only check_transition.py moves state.")
    if re.search(r"acceptance\.json", cmd) and WRITE_OPS.search(w):
        return deny("this command appears to write acceptance.json. Use `acceptance.py mark` for verdicts.")


# --------------------------------------------------------------------------- PostToolUse

def post(event: dict) -> None:
    if event.get("tool_name") in SHELL_TOOLS:     # re-bind after the command: `build_session.py start` resets
        cmd = (event.get("tool_input") or {}).get("command", "")
        if cmd:
            bind_owner(event, cmd)
        return
    if event.get("tool_name") not in EDIT_TOOLS:
        return
    path = target_path(event)
    if path is None or not path.exists():
        return
    parts = [x.lower() for x in path.parts]
    if path.suffix == ".md" and ".aeom" in parts:
        aid, _, _ = artifact_info(path)
        if aid:
            code, txt = run_script([str(SCRIPTS / "lint_frontmatter.py"), str(path)], 60)
            if code != 0:
                return out({"decision": "block",
                            "reason": f"AEOM: front-matter lint failed for {aid} — fix before continuing:\n{txt[-2000:]}"})
        return
    proj, root, marker = locate(path)
    if not proj or not session(proj) or owned_elsewhere(proj, event):
        return
    cfg = build_cfg(proj)
    mode = cfg.get("post_edit_checks", "fast")
    if mode == "none" or (isinstance(mode, list) and not mode):
        return
    rel = rel_to(path, root) or ""
    globs = cfg.get("fast_check_globs") or ["src/**", "apps/**", "packages/**"]
    if not matches(rel, globs):
        return
    only = ["--checks", ",".join(str(x) for x in mode)] if isinstance(mode, list) else []
    wt = ["--worktree", str(root)] if marker else []          # a sprint worktree checks its own tree
    code, txt = run_script([str(SCRIPTS / "build_gate.py"), "--project", str(proj),
                            "--stage", "fast", "--no-save", "--source", "post-edit", *only, *wt], 300)
    if code != 0:
        out({"decision": "block",
             "reason": f"AEOM fast checks are RED after editing {rel}. Fix now, before the next edit:\n{txt[-3000:]}"})


# --------------------------------------------------------------------------- Stop

def active_projects(event: dict) -> list[Path]:
    cwd = Path(event.get("cwd") or ".")
    found = []
    p = locate(cwd)[0]
    if p:
        found.append(p)
    else:
        for sp in sorted(cwd.glob("*/.aeom/build_session.json")):
            found.append(sp.parent.parent)
    return [p for p in found if session(p)]


def board_poll_due(proj: Path) -> str | None:
    """A reminder when this workspace has an owner board and the project's inbox was not read lately (board.py)."""
    env = os.environ.get("AEOM_BOARD_CONFIG")
    cfg_p = Path(env) if env else AEOM.parent / ".aeom-board.json"
    if not cfg_p.exists():
        return None
    if not env:                                # only the workspace's own projects report to its board
        try:
            proj.resolve().relative_to(AEOM.parent.resolve())
        except ValueError:
            return None
    cfg = load_json(cfg_p)
    lp = proj / ".aeom" / "board" / "last_poll"
    try:
        last = datetime.datetime.fromisoformat(lp.read_text(encoding="utf-8").strip())
        mins = (datetime.datetime.now(datetime.timezone.utc) - last).total_seconds() / 60
    except (OSError, ValueError):
        mins = None
    limit = float(cfg.get("poll_minutes", 30))
    if mins is not None and mins < limit:
        return None
    return (f"AEOM: owner board for {proj.name}: the inbox was "
            f"{'never read' if mins is None else f'last read {mins:.0f} min ago'}. Read the open interventions "
            f"(db_query interventions, board {cfg.get('slug')}), act on them, then `board.py ack` or `board.py polled`, "
            f"and publish `board.py snapshot` (playbooks/owner_board.md).")


def stop(event: dict) -> None:
    notes: list[str] = []
    for proj in active_projects(event):
        if owned_elsewhere(proj, event):       # a planning session beside the build is not held to its gate
            continue
        due = board_poll_due(proj)
        if due:
            notes.append(due)
        sp = proj / ".aeom" / "build_session.json"
        sess = load_json(sp)
        d = sess.get("delegated")
        if d:                                  # a background implementer is mid-edit: the tree is red on purpose
            try:
                since = datetime.datetime.fromisoformat(d["at"])
                age_h = (datetime.datetime.now(datetime.timezone.utc) - since).total_seconds() / 3600
            except (KeyError, ValueError, TypeError):
                age_h = 0.0
            if age_h < float(d.get("hours", 6)):
                notes.append(f"AEOM: Stop gate deferred for {proj.name}: sprint {d.get('sprint')} is delegated "
                             f"({age_h:.1f} h of {d.get('hours', 6)}). `build_session.py collect` when it returns; "
                             f"the gate applies again then.")
                continue
        stage = build_cfg(proj).get("stop_stage", "fast")
        code, txt = run_script([str(SCRIPTS / "build_gate.py"), "--project", str(proj), "--stage", stage,
                                "--source", "stop"], 1700)
        if code == 0:
            if sess.get("stop_blocks"):
                sess["stop_blocks"] = 0
                sp.write_text(json.dumps(sess, indent=2), encoding="utf-8")
            continue
        sess["stop_blocks"] = int(sess.get("stop_blocks", 0)) + 1
        sp.write_text(json.dumps(sess, indent=2), encoding="utf-8")
        if sess["stop_blocks"] <= MAX_STOP_BLOCKS:
            return out({"decision": "block", "reason":
                        f"AEOM Stop gate ({stage}) is RED for {proj.name} — you may not finish with a broken "
                        f"build (attempt {sess['stop_blocks']}/{MAX_STOP_BLOCKS}). Fix it, or if the failure "
                        f"reflects missing/wrong knowledge, log a Discovery and pause the capability.\n{txt[-3000:]}"
                        + ("\n" + "\n".join(notes) if notes else "")})
        ev = proj / ".aeom" / "evidence"
        ev.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        (ev / f"stop-gate-red-{stamp}.json").write_text(json.dumps(
            {"project": proj.name, "stage": stage, "stop_blocks": sess["stop_blocks"], "output_tail": txt[-4000:]},
            indent=2), encoding="utf-8")
        return out({"systemMessage":
                    f"AEOM: {proj.name}'s build gate is still RED after {MAX_STOP_BLOCKS} fix attempts. "
                    f"Stopping is allowed only so this can be ESCALATED (governance_rules.json#model_tiering). "
                    f"Evidence: .aeom/evidence/stop-gate-red-{stamp}.json"})
    if notes:
        out({"systemMessage": "\n".join(notes)})


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        raw = sys.stdin.read()
        event = json.loads(raw) if raw.strip() else {}
        {"pre": pre, "post": post, "stop": stop}.get(mode, lambda e: None)(event)
    except Exception:  # fail open, loudly
        log_error(f"mode={mode}")
        sys.stderr.write("AEOM hook error (failing open); see .claude/aeom-hook-errors.log\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
