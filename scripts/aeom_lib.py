"""Shared helpers for AEOM deterministic tooling.

Design rule: same inputs -> same verdict. No network, no randomness, no reasoning.
Dependencies: pyyaml, jsonschema  (pip install pyyaml jsonschema)
"""
from __future__ import annotations

import datetime
import json
import re
import sys
from pathlib import Path

import yaml

# Windows consoles/pipes default to cp1252, which cannot encode some characters the
# harness prints (→, ✓). Never crash on output encoding. Output that goes to a pipe or a
# file is UTF-8: every reader of harness output (the hooks, build_session, agents' shell
# tools) decodes it as UTF-8, and cp1252 bytes such as 0x97 (an em dash) arrive as U+FFFD.
# A real console keeps its own encoding (Python writes it through the wide-char API).
for _s in (sys.stdout, sys.stderr):
    try:
        if _s.isatty():
            _s.reconfigure(errors="replace")
        else:
            _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass

FM_RE = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n", re.S)

TYPE_PREFIX = {
    "vision": "VIS",
    "product_overview": "PO",
    "feasibility_matrix": "FM",
    "architecture_spec": "AS",
    "specification": "SPEC",
    "contract": "CON",
    "trade_off_record": "TOR",
    "discovery": "DIS",
    "spike_report": "SPK",
    "aeom_improvement_proposal": "AIP",
    "acceptance_suite": "ACC",           # AIP-aeom-core-007
    "increment": "INC",                  # AIP-aeom-core-011
}

TEMPLATE_FOR_TYPE = {
    "vision": "VISION.md",
    "product_overview": "PRODUCT_OVERVIEW.md",
    "feasibility_matrix": "FEASIBILITY_MATRIX.md",
    "architecture_spec": "ARCHITECTURE_SPEC.md",
    "trade_off_record": "TRADE_OFF_RECORD.md",
    "discovery": "DISCOVERY_LOG.md",
    "spike_report": "SPIKE_REPORT.md",
    "contract": "CONTRACT.md",           # AIP-aeom-core-005
    "specification": "SPECIFICATION.md",  # AIP-aeom-core-005
    "acceptance_suite": "ACCEPTANCE_SUITE.md",  # AIP-aeom-core-007
    "increment": "INCREMENT.md",         # AIP-aeom-core-011
}

# States in which knowledge is settled (state-machine invariant 4).
SETTLED = {"frozen", "implemented", "verified"}
# States in which an artifact's text is immutable outside change_requested.
IMMUTABLE = {"frozen", "implemented", "verified", "superseded", "rejected"}

CAP_RE = re.compile(r"\bCAP-\d{2,}\b")


def aeom_root() -> Path:
    """The aeom/ workspace this script lives in."""
    return Path(__file__).resolve().parent.parent


def load_json(path: Path | str):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_state_machine():
    return load_json(aeom_root() / "schemas" / "artifact_state_machine.json")


def load_frontmatter_schema():
    return load_json(aeom_root() / "schemas" / "artifact_frontmatter.schema.json")


def load_ledger_schema():
    return load_json(aeom_root() / "schemas" / "state_ledger.schema.json")


def split_frontmatter(text: str):
    """Return (frontmatter_dict_or_None, raw_frontmatter_str, body)."""
    m = FM_RE.match(text)
    if not m:
        return None, "", text
    return yaml.safe_load(m.group(1)), m.group(1), text[m.end():]


def set_frontmatter_scalar(text: str, key: str, value: str) -> str:
    """Surgically replace a top-level scalar in the front-matter block,
    preserving comments and layout. Raises if the key line is absent."""
    m = FM_RE.match(text)
    if not m:
        raise ValueError("no front-matter block")
    fm_raw = m.group(1)
    pattern = re.compile(rf"^({re.escape(key)}:)([^\n#]*?)(\s*#.*)?$", re.M)
    if not pattern.search(fm_raw):
        raise ValueError(f"front-matter key not found: {key}")
    new_fm = pattern.sub(lambda mm: f"{mm.group(1)} {value}{mm.group(3) or ''}", fm_raw, count=1)
    return text[: m.start(1)] + new_fm + text[m.end(1):]


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def find_ledger(start: Path) -> Path | None:
    """Walk up from an artifact path to the project's .aeom/ledger.json."""
    p = start.resolve()
    for parent in [p] + list(p.parents):
        cand = parent / ".aeom" / "ledger.json"
        if cand.exists():
            return cand
        if parent.name == ".aeom" and (parent / "ledger.json").exists():
            return parent / "ledger.json"
    return None


def bump(version: str, part: str) -> str:
    major, minor, patch = (int(x) for x in version.split("."))
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def report(results: list[dict], as_json: bool) -> int:
    """Print results; return exit code (0 iff no FAIL)."""
    failed = [r for r in results if r["level"] == "FAIL"]
    if as_json:
        print(json.dumps({"pass": not failed, "results": results}, indent=2))
    else:
        for r in results:
            print(f"{r['level']}: {r['msg']}")
        print("RESULT:", "PASS" if not failed else f"FAIL ({len(failed)} finding(s))")
    return 0 if not failed else 1


def die(msg: str) -> "NoReturn":
    print(f"FAIL: {msg}", file=sys.stderr)
    sys.exit(1)


# ---------------------------------------------------------------------------
# Build-loop helpers (AIP-aeom-core-006/007/008). Still deterministic: no
# network, no randomness. (check_fixtures.py capture is the one networked
# command and lives outside this module.)
# ---------------------------------------------------------------------------

def find_project_dir(start: Path) -> Path | None:
    """Walk up from any path to the product project root (dir holding .aeom/project.json)."""
    p = Path(start).resolve()
    for parent in [p] + list(p.parents):
        if (parent / ".aeom" / "project.json").exists():
            return parent
    return None


WORKTREE_MARKER = ".aeom-worktree.json"   # at the root of a sprint worktree (worktree.py), pointing at its project


def worktree_of(start: Path) -> tuple[dict, Path] | None:
    """(marker, worktree root) when start lies in a sprint worktree that worktree.py opened, else None. A worktree
    has no .aeom/ of its own (it is git-ignored): the marker names the project whose rules apply there."""
    p = Path(start).resolve()
    for parent in [p] + list(p.parents):
        m = parent / WORKTREE_MARKER
        if m.is_file():
            try:
                return json.loads(m.read_text(encoding="utf-8")), parent
            except ValueError:
                return None
    return None


def pid_alive(pid: int) -> bool:
    """True when a process with this id runs. Never signals it (os.kill on Windows would end it)."""
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, int(pid))        # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259              # STILL_ACTIVE
    import os
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class file_lock:
    """Exclusive lock beside path (path.lock), for the read-then-append of an id in an append-only log: two
    agents adding at once must not get the same id. A lock whose holder is gone, or older than stale_s, is
    taken over."""

    def __init__(self, path: Path, timeout_s: float = 120, stale_s: float = 300):
        self.lock = Path(str(path) + ".lock")
        self.timeout_s, self.stale_s = timeout_s, stale_s

    def __enter__(self):
        import os
        import time
        self.lock.parent.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        while True:
            try:
                fd = os.open(self.lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                return self
            except FileExistsError:
                try:
                    holder = int(self.lock.read_text() or 0)
                    age = time.time() - self.lock.stat().st_mtime
                except (OSError, ValueError):
                    holder, age = 0, 0.0
                if (holder and not pid_alive(holder)) or age > self.stale_s:
                    self.lock.unlink(missing_ok=True)
                    continue
                if time.time() - t0 > self.timeout_s:
                    die(f"could not lock {self.lock} within {self.timeout_s:.0f}s (held by pid {holder})")
                time.sleep(0.05)

    def __exit__(self, *exc):
        self.lock.unlink(missing_ok=True)
        return False


def latest_states(entries: list[dict]) -> dict[str, str]:
    out: dict[str, str] = {}
    for e in entries:
        out[e["artifact_id"]] = e["to_state"]
    return out


def project_ledger(proj: Path) -> dict:
    return load_json(proj / ".aeom" / "ledger.json")


def iter_artifacts(proj: Path):
    """Yield (path, frontmatter) for every artifact .md under <proj>/.aeom."""
    for md in sorted((proj / ".aeom").rglob("*.md")):
        try:
            fm, _, _ = split_frontmatter(md.read_text(encoding="utf-8"))
        except Exception:
            continue
        if fm and isinstance(fm, dict) and fm.get("artifact_id"):
            yield md, fm


def artifacts_by_type(proj: Path, atype: str) -> list[tuple[Path, dict]]:
    return [(p, fm) for p, fm in iter_artifacts(proj) if fm.get("artifact_type") == atype]


def live_artifacts(proj: Path, atype: str) -> list[tuple[Path, dict]]:
    """One (path, front-matter) per live artifact of a type: superseded and rejected ones are left out, and when
    several files carry one artifact_id (version snapshots) the file named exactly <id>.md is the live one."""
    by_id: dict[str, tuple[Path, dict]] = {}
    for p, fm in artifacts_by_type(proj, atype):
        if fm.get("state") in {"superseded", "rejected"}:
            continue
        aid = fm["artifact_id"]
        if aid not in by_id or p.name == f"{aid}.md":
            by_id[aid] = (p, fm)
    return [by_id[k] for k in sorted(by_id)]


def canonical_hash(obj) -> str:
    import hashlib
    data = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def build_config_path(proj: Path) -> Path:
    return proj / ".aeom" / "build.json"


def load_build_config(proj: Path) -> dict | None:
    p = build_config_path(proj)
    return load_json(p) if p.exists() else None


def evidence_dir(proj: Path) -> Path:
    d = proj / ".aeom" / "evidence"
    d.mkdir(parents=True, exist_ok=True)
    return d


def stamp() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def validate_against(schema_name: str, instance) -> list[str]:
    """Validate instance against aeom/schemas/<schema_name>; return error strings."""
    import jsonschema
    schema = load_json(aeom_root() / "schemas" / schema_name)
    # Our $id values are repo-relative labels, not URLs; drop them so local "#/…" refs
    # resolve in-document on every jsonschema version (3.x tries to fetch them).
    schema.pop("$id", None)
    # validator_for picks the newest draft the installed jsonschema supports (older
    # installs lack Draft202012Validator; our schemas only use draft-7 keywords).
    cls = jsonschema.validators.validator_for(schema, default=jsonschema.Draft7Validator)
    v = cls(schema)
    return [f"{'/'.join(str(x) for x in e.absolute_path) or '<root>'}: {e.message}"
            for e in sorted(v.iter_errors(instance), key=lambda e: list(e.absolute_path))]


# ---------------------------------------------------------------------------
# AIP-aeom-core-011 helpers: rule pinning, append-only logs, tree fingerprints.
# ---------------------------------------------------------------------------

RULES_011 = 11   # project.json#aeom_rules >= 11: the planning gates of AIP-aeom-core-011 are enforced


def project_config(proj: Path) -> dict:
    p = Path(proj) / ".aeom" / "project.json"
    try:
        return load_json(p)
    except Exception:  # noqa: BLE001
        return {}


def rules_level(proj: Path) -> int:
    """The harness rule level a project is pinned to (project.json#aeom_rules, written by init_project).
    A project planned before a rule existed is not held to it: it adopts the rule at its next planning cycle
    by raising the pin (the same idea as project.json#ui.baseline, AIP-aeom-core-010)."""
    try:
        return int(project_config(proj).get("aeom_rules") or 0)
    except (TypeError, ValueError):
        return 0


def append_jsonl(path: Path, rec: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    out: list[dict] = []
    if not Path(path).exists():
        return out
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def write_json_atomic(path: Path, obj) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def git(cwd: Path, *args: str, timeout: int = 120) -> str | None:
    """stdout of a git command, or None when git fails or cwd is not in a repository."""
    import subprocess
    try:
        p = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
    except Exception:  # noqa: BLE001
        return None
    return p.stdout if p.returncode == 0 else None


_LEAD_BASH = re.compile(r"(^|&&|\|\||;|\|)(\s*)bash(?=\s)")
_BASH_CACHE: list[str | None] = []


def windows_bash() -> str | None:
    """Git Bash on Windows, or None. Never System32\\bash.exe or the WindowsApps alias: both start WSL, a Linux
    distro with its own PATH, node and pnpm, so a project command fails there (`execvpe(/bin/bash) failed`).
    AEOM_BASH overrides the search."""
    import os
    import subprocess
    if _BASH_CACHE:
        return _BASH_CACHE[0]
    cands: list[Path] = []
    if os.environ.get("AEOM_BASH"):
        cands.append(Path(os.environ["AEOM_BASH"]))
    try:
        ep = subprocess.run(["git", "--exec-path"], capture_output=True, text=True, timeout=10).stdout.strip()
        if ep:                                   # <git>/mingw64/libexec/git-core -> <git>/bin/bash.exe
            cands += [Path(ep).parents[2] / "bin" / "bash.exe", Path(ep).parents[2] / "usr" / "bin" / "bash.exe"]
    except Exception:  # noqa: BLE001
        pass
    for base in (os.environ.get("ProgramW6432"), os.environ.get("ProgramFiles"),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
        if base:
            cands.append(Path(base) / "Git" / "bin" / "bash.exe")
    found = next((str(c) for c in cands if c.is_file() and "system32" not in str(c).lower()
                  and "windowsapps" not in str(c).lower()), None)
    _BASH_CACHE.append(found)
    return found


def shell_cmd(cmd: str) -> str:
    """A build.json command made safe for `subprocess.run(..., shell=True)`. On Windows, shell=True runs cmd.exe,
    whose PATH finds WSL's bash before Git Bash, so `bash scripts/x.sh` behaves differently from PowerShell than from
    Git Bash. Every `bash` that starts a command (or follows &&, ||, ; or |) is pointed at Git Bash. Elsewhere the
    command is returned unchanged."""
    import os
    if os.name != "nt" or "bash" not in cmd:
        return cmd
    b = windows_bash()
    return _LEAD_BASH.sub(lambda m: f'{m.group(1)}{m.group(2)}"{b}"', cmd) if b else cmd


# A timing race in a test (env_timing, test_race) is fixed by waiting for proof that the app has settled: an animation's
# `finished`, the save's own response, the stored value read back. A sleep, a retry or a longer timeout only makes
# the race rarer, so a fix commit that adds one is refused (PetCare DEF-013 / DEF-014, 2026-12-06).
TIMING_BANNED = [
    (re.compile(r"\bwaitForTimeout\s*\("), "waitForTimeout() is a fixed sleep"),
    (re.compile(r"setTimeout\s*\(\s*(?:r|res|resolve|done|ok)\s*,"), "a setTimeout promise is a fixed sleep"),
    (re.compile(r"\b(?:time\.)?sleep\s*\("), "sleep() is a fixed sleep"),
    (re.compile(r"\bretries\s*[:=]\s*[1-9]"), "retries hide the race instead of removing it"),
    (re.compile(r"\btest\.slow\s*\("), "test.slow() lengthens every timeout"),
    (re.compile(r"\b(?:test|page|context)\.set(?:Default)?(?:Navigation)?Timeout\s*\("), "a longer timeout"),
]
TIMING_SIGNALS = re.compile(r"getAnimations|\.finished\b|waitForResponse|waitForRequest|waitForFunction|"
                            r"waitForEvent|waitForLoadState|expect\.poll|reducedMotion|emulateMedia|"
                            r"toHaveCount|toHaveAttribute|toHaveText|toBeVisible|toBeHidden|indexedDB|IndexedDB")
_TIMEOUT_NUM = re.compile(r"\btimeout\s*[:=]\s*(\d[\d_]*)", re.I)


def timing_fix_problems(repo: Path, commit: str) -> tuple[list[str], list[str]]:
    """(problems, notes) for a commit that claims to fix a timing race. Problems refuse the fix: a sleep, a retry,
    test.slow, a longer default timeout, or a `timeout:` raised above the value the commit removed. A note says when
    no known signal-wait appears, so the reviewer looks at what the fix waits on."""
    diff = git(repo, "show", "--format=", "--unified=0", "--no-color", commit)
    if diff is None:
        return [f"{commit} is not a commit in {repo}"], []
    added: list[tuple[str, str]] = []
    removed_timeouts: dict[str, list[int]] = {}
    f = ""
    for line in diff.splitlines():
        if line.startswith("+++ "):
            f = line[6:] if line.startswith("+++ b/") else line[4:]
        elif line.startswith("+") and not line.startswith("+++"):
            added.append((f, line[1:]))
        elif line.startswith("-") and not line.startswith("---"):
            removed_timeouts.setdefault(f, []).extend(int(n.replace("_", "")) for n in _TIMEOUT_NUM.findall(line))
    if not added:
        return [f"{commit} adds no line: nothing waits on anything new"], []
    problems: list[str] = []
    for path, text in added:
        for rx, why in TIMING_BANNED:
            if rx.search(text):
                problems.append(f"{path}: {why}: {text.strip()[:120]}")
        for n in _TIMEOUT_NUM.findall(text):
            old = removed_timeouts.get(path) or []
            if old and int(n.replace("_", "")) > max(old):
                problems.append(f"{path}: timeout raised from {max(old)} to {n}: {text.strip()[:120]}")
    notes = [] if any(TIMING_SIGNALS.search(t) for _, t in added) else [
        "no known signal-wait in the added lines (animations finished, a response, a stored value read back): "
        "the reviewer checks what the fix waits on"]
    return problems, notes


# Evidence a document names (a screenshot, a recording, a capture under evidence/) must exist: PetCare's spec §5.9.9
# named four PNGs nobody had captured until the evaluator did (2026-12-06).
_EVIDENCE_REF = re.compile(r"(?<![\w/.:*{}\[\]-])((?:[\w.-]+/)*\w[\w.-]*\.(?:png|jpe?g|webp|gif|webm|mp4|har|zip|pdf|"
                           r"trace)|(?:[\w.-]+/)*evidence/[\w./-]+\.(?:json|jsonl|md|log|txt|html))(?![\w*{}])", re.I)


_EXT = r"(?:png|jpe?g|webp|gif|webm|mp4|har|zip|pdf|trace|json|jsonl|md|log|txt|html)"
_BRACED = re.compile(r"(?<![\w/.:*{}\[\]-])((?:[\w.,/{}-]*\{[^{}\s]*,[^{}\s]*\}[\w.,/{}-]*)\." + _EXT + r")(?![\w*{}])",
                     re.I)
MAX_EXPANSION = 200


def expand_braces(pattern: str) -> list[str]:
    """`a-{x,y}-{1,2}.png` -> the four file names it names (shell-style brace lists, nested left to right)."""
    m = re.search(r"\{([^{}]*)\}", pattern)
    if not m:
        return [pattern]
    out: list[str] = []
    for alt in m.group(1).split(","):
        out.extend(expand_braces(pattern[:m.start()] + alt + pattern[m.end():]))
        if len(out) > MAX_EXPANSION:
            break
    return out[:MAX_EXPANSION]


def evidence_refs(text: str) -> list[str]:
    """File names a document cites as evidence: media and captures anywhere, other files only under evidence/.
    A brace list (`pr1-{news,strip}-{390,1280}.png`) names every combination. URLs and wildcard patterns
    (`shot-*.png`) are not file names and are skipped."""
    out: list[str] = []

    def add(ref: str, start: int) -> None:
        if "://" in text[max(0, start - 8):start] or ref in out:
            return
        if "*" in ref or "?" in ref:
            return
        out.append(ref)

    for m in _BRACED.finditer(text):
        for ref in expand_braces(m.group(1)):
            if _EVIDENCE_REF.fullmatch(ref):
                add(ref, m.start())
    plain = _BRACED.sub(lambda m: " " * len(m.group(0)), text)
    for m in _EVIDENCE_REF.finditer(plain):
        add(m.group(1), m.start())
    return out


def markdown_section(text: str, needle: str) -> str | None:
    """The part of a markdown document under the first heading that contains `needle`, up to the next heading
    of the same or a higher level. None when no heading contains it."""
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        h = re.match(r"(#{1,6})\s", line)
        if h and needle.lower() in line.lower():
            level, body = len(h.group(1)), [line]
            for nxt in lines[i + 1:]:
                h2 = re.match(r"(#{1,6})\s", nxt)
                if h2 and len(h2.group(1)) <= level:
                    break
                body.append(nxt)
            return "".join(body)
    return None


def missing_evidence(text: str, bases: list[Path]) -> list[str]:
    """The refs in `text` found under none of `bases` (tried as given, then by file name under each base)."""
    missing = []
    for ref in evidence_refs(text):
        p = Path(ref)
        if p.is_absolute() and p.exists():
            continue
        if any((b / ref).exists() or (b / p.name).exists() for b in bases):
            continue
        missing.append(ref)
    return missing


def _sha(data: bytes) -> str:
    import hashlib
    return hashlib.sha256(data).hexdigest()


def _is_harness_path(rel: str) -> bool:
    return ("/" + rel).find("/.aeom/") != -1


def list_files(root: Path) -> list[str]:
    """Product files under root, posix-relative: tracked plus untracked-not-ignored when root is in git,
    else a walk that skips the usual dependency and build folders. The harness folder .aeom/ is never product."""
    out = git(root, "ls-files", "-c", "-o", "--exclude-standard", "-z", "--", ".")
    if out is not None:
        files = [f for f in out.split("\0") if f]
    else:
        import os
        skip = {".git", "node_modules", ".next", "dist", "build", "__pycache__", ".venv", "venv", "coverage"}
        files = []
        for d, dirs, names in os.walk(root):
            dirs[:] = [x for x in dirs if x not in skip]
            for n in names:
                files.append(str((Path(d) / n).relative_to(root)).replace("\\", "/"))
    return sorted({f for f in files if not _is_harness_path(f)})


def inputs_fingerprint(root: Path, globs: list[str]) -> str:
    """Hash of the content of every product file under root that matches one of the globs."""
    import fnmatch
    import hashlib
    h = hashlib.sha256()
    for f in list_files(root):
        if any(fnmatch.fnmatch(f, g) or fnmatch.fnmatch(f, g.rstrip("/*") + "/*") for g in globs):
            p = root / f
            try:
                h.update(f.encode("utf-8") + b"\0" + _sha(p.read_bytes()).encode() + b"\n")
            except OSError:
                h.update(f.encode("utf-8") + b"\0gone\n")
    return "in:" + h.hexdigest()


def _files_digest(root: Path) -> str | None:
    """content_tree outside git: a digest of every file under root, skipping dot folders (.aeom, .git, …),
    node_modules and __pycache__."""
    import hashlib
    import os
    if not root.is_dir():
        return None
    h = hashlib.sha256()
    for d, dirs, files in os.walk(root):
        dirs[:] = sorted(x for x in dirs if not x.startswith(".") and x not in ("node_modules", "__pycache__"))
        for f in sorted(files):
            fp = Path(d) / f
            try:
                h.update(str(fp.relative_to(root)).replace("\\", "/").encode() + b"\0"
                         + _sha(fp.read_bytes()).encode() + b"\n")
            except OSError:
                continue
    return "files:" + h.hexdigest()


def content_tree(root: Path) -> str | None:
    """What the product tree holds, as the git tree id the working tree would commit as (tracked and untracked
    files, .gitignore honoured, .aeom left out). Unlike tree_fingerprint it stays the same when that content is
    committed. Gate evidence is bound to it. None outside git."""
    import os
    import shutil
    import subprocess
    import tempfile
    top = git(root, "rev-parse", "--show-toplevel")
    idx = git(root, "rev-parse", "--git-path", "index")
    if not top or idx is None:
        return _files_digest(Path(root))
    top_p = Path(top.strip())
    idx_p = Path(idx.strip())
    if not idx_p.is_absolute():
        idx_p = Path(root) / idx_p
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d) / "index"
        if idx_p.exists():
            shutil.copyfile(idx_p, tmp)          # keeps stat data: only changed files are hashed again
        env = {**os.environ, "GIT_INDEX_FILE": str(tmp)}

        def g(*a: str):
            return subprocess.run(["git", "-C", str(top_p), *a], env=env, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=600)
        try:
            # an exclude pathspec naming an ignored .aeom makes `git add` exit 1: add all, then drop .aeom
            if g("add", "-A", "--", ".").returncode != 0:
                return None
            if g("rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", ".aeom",
                 ":(glob)**/.aeom/**").returncode != 0:
                return None
            r = g("write-tree")
        except Exception:  # noqa: BLE001
            return None
        return "content:" + r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None


def tree_fingerprint(root: Path) -> str | None:
    """Identity of the product tree at root: HEAD + the uncommitted diff + untracked files. None outside git
    (no fingerprint, so nothing is ever reused there). Two runs with the same fingerprint saw the same code."""
    import hashlib
    top = git(root, "rev-parse", "--show-toplevel")
    head = git(root, "rev-parse", "HEAD")
    if not top or not head:
        return None
    top_p = Path(top.strip())
    h = hashlib.sha256(head.strip().encode())
    diff = git(top_p, "diff", "HEAD", "--binary", "--no-renames", "--", ".", ":(exclude).aeom",
               ":(exclude)**/.aeom/**")
    if diff is None:
        return None
    h.update(diff.encode("utf-8", errors="replace"))
    others = git(top_p, "ls-files", "-o", "--exclude-standard", "-z", "--", ".")
    for f in sorted(x for x in (others or "").split("\0") if x and not _is_harness_path(x)):
        try:
            h.update(f.encode("utf-8") + b"\0" + _sha((top_p / f).read_bytes()).encode() + b"\n")
        except OSError:
            h.update(f.encode("utf-8") + b"\0gone\n")
    return "tree:" + h.hexdigest()
