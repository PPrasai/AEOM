#!/usr/bin/env python3
"""live_guard — what is live, and proof that a change left it as it was (AIP live estate, 2026-12-07).

Every AEOM project shares one live estate with the projects before it: a VPS, its web server config, a shared
database server, DNS zones, deploy pipelines, and processes on the owner's PC. A change made for one project must
never harm another project's live service. This script and the hook rule built on it carry that guarantee.

The register is PRIVATE: <workspace>/live-estate.json (outside the public methodology repo; AEOM_LIVE_ESTATE
overrides the path). Its shape is templates/live-estate.example.json. Without a register this script says so and
the hook rule does nothing.

    python live_guard.py status                      what is live and what is shared (read it at session start)
    python live_guard.py snapshot                    probe every live service; saves .live-guard/latest.json
    python live_guard.py check [--against FILE]      probe again; exit 1 when a service that was healthy is not
    python live_guard.py classify -- <command>       would the hook treat this command as a live change? (debug)
    python live_guard.py allow --minutes N --reason "<change>"   OWNER ONLY, from their own terminal
    python live_guard.py revoke                      close the window early

A probe asks each service for its page over HTTPS (on the server itself when the register names `probe.via`,
since a TLS-inspecting antivirus on the PC replaces certificates) and records the status code and the
certificate's issuer and expiry, verified against the system's trust store. Healthy means the expected status and
a valid certificate. `check` compares with the snapshot taken before the change: healthy then and not now is a
regression, printed with the shared resource's restore command when the register has one.

The hook (hooks/aeom_hook.py) refuses an agent's shell command that `classify` calls a live change (a write over
ssh to a live host, an upload outside /tmp, a GitHub secret, variable, workflow run or merge on a live repository,
a push to a branch that deploys, stopping a protected local process, a named deploy command) unless the owner
opened a window with `allow`. An agent may never run `allow`: the hook refuses it, so the window is the owner's.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parent.parent.parent
UTC = dt.timezone.utc


def register_path() -> Path:
    p = os.environ.get("AEOM_LIVE_ESTATE")
    return Path(p) if p else WORKSPACE / "live-estate.json"


def state_dir() -> Path:
    d = os.environ.get("AEOM_LIVE_GUARD_DIR")
    return Path(d) if d else WORKSPACE / ".live-guard"


def load_register() -> dict | None:
    p = register_path()
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def now() -> dt.datetime:
    return dt.datetime.now(UTC)


# --------------------------------------------------------------------------- the owner's window

def allow_file() -> Path:
    return state_dir() / "allow.json"


def window() -> dict | None:
    """The open window, or None. A window is the owner's: written only by `allow` run outside an agent."""
    try:
        w = json.loads(allow_file().read_text(encoding="utf-8"))
        return w if dt.datetime.fromisoformat(w["until"]) > now() else None
    except (OSError, ValueError, KeyError):
        return None


# --------------------------------------------------------------------------- classify (the hook's rule)

REMOTE_WRITE = re.compile(
    r"\bsudo\b|\bsu\b|\bsystemctl\s+(?!status|is-active|is-enabled|list-units|show|cat)\w|\bservice\s+\S+\s+(start|stop|restart|reload)|"
    r"\bdocker\s+(?!ps\b|logs\b|inspect\b|images\b|version\b|info\b|stats\b|top\b)\w|\bdocker-compose\b|\bcompose\s+(up|down|rm|restart|stop|pull)|"
    r"\brm\b|\brmdir\b|\bmv\b|\bcp\b|\bln\b|\binstall\b|\bmkdir\b|\btouch\b|\btee\b|\bdd\b|\btruncate\b|\bchmod\b|\bchown\b|"
    r"\bsed\s+-[a-zA-Z]*i|\bperl\s+-[a-zA-Z]*i|(?:^|[\s(;&|])\d?>>?(?![=>&])|"
    r"\bkill\b|\bpkill\b|\bkillall\b|\breboot\b|\bshutdown\b|\bcrontab\s+(?!-l)|\bapt(-get)?\b|\bsnap\b|\bufw\b|\biptables\b|"
    r"\bcaddy\s+(reload|run|start|stop|adapt\s+.*--overwrite|fmt\s+.*--overwrite)|\bnginx\s+-s|"
    r"\b(insert|update|delete|alter|drop|create|truncate|grant|revoke)\b\s", re.I)
HARMLESS_REDIRECT = re.compile(r"\d?>&\d|\d?>>?\s*/dev/null\b")
GH_WRITE = re.compile(r"\bgh\s+(secret\s+(set|delete|remove)|variable\s+(set|delete)|workflow\s+(run|enable|disable)|"
                      r"run\s+(rerun|cancel)|pr\s+merge|release\s+(create|delete|edit)|repo\s+(edit|delete|archive|rename)|"
                      r"api\s+.*(-X|--method)\s*(POST|PUT|PATCH|DELETE))", re.I)
KILL = re.compile(r"\b(kill|pkill|killall|taskkill|Stop-Process|Stop-Service|Restart-Service)\b", re.I)


def _hosts(reg: dict) -> list[dict]:
    return reg.get("hosts") or []


def _host_names(reg: dict) -> set[str]:
    out: set[str] = set()
    for h in _hosts(reg):
        for k in ("ssh_aliases", "ips", "names"):
            out.update(x.lower() for x in h.get(k) or [])
    return out


def _segments(cmd: str) -> list[str]:
    return [s for s in re.split(r"&&|\|\||;|\n", cmd) if s.strip()]


def _ssh_target(toks: list[str]) -> tuple[str | None, list[str]]:
    """The destination of an ssh command and the remote command words after it."""
    takes_value = set("bcDEeFIiJLlmOopQRSWw")
    i = 1
    while i < len(toks):
        t = toks[i]
        if t.startswith("-") and len(t) > 1:
            if t[-1] in takes_value and len(t) == 2:
                i += 2
                continue
            i += 1
            continue
        return t, toks[i + 1:]
    return None, []


def _host_of(dest: str) -> str:
    dest = dest.split("@")[-1]
    return dest.split(":")[0].strip("[]").lower()


def _repo_flag(toks: list[str]) -> str | None:
    for i, t in enumerate(toks):
        if t in ("-R", "--repo") and i + 1 < len(toks):
            return toks[i + 1].lower()
        if t.startswith("--repo="):
            return t.split("=", 1)[1].lower()
    return None


def _project_of_cwd(reg: dict, cwd: str | None) -> dict | None:
    if not cwd:
        return None
    c = Path(cwd).resolve()
    for r in reg.get("repos") or []:
        for local in r.get("local_paths") or []:
            lp = Path(local)
            lp = lp if lp.is_absolute() else register_path().parent / lp   # relative to the register's folder
            try:
                c.relative_to(lp.resolve())
                return r
            except ValueError:
                continue
    return None


def _repo_named(reg: dict, name: str | None) -> dict | None:
    if not name:
        return None
    for r in reg.get("repos") or []:
        if r.get("github", "").lower() == name.lower():
            return r
    return None


def _push_targets(toks: list[str]) -> list[str]:
    """The remote branches a `git push` names (refspec destinations); empty means 'the current branch'."""
    args = [t for t in toks[toks.index("push") + 1:] if not t.startswith("-")]
    out = []
    for spec in args[1:]:
        dst = spec.split(":")[-1].lstrip("+")
        out.append(dst.removeprefix("refs/heads/"))
    return out


def _current_branch(cwd: str | None) -> str | None:
    try:
        r = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=cwd or None, capture_output=True,
                           text=True, timeout=5)
        return r.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def classify(cmd: str, reg: dict | None, cwd: str | None = None) -> str | None:
    """Why this command would change something live, or None. Best effort, biased to say yes."""
    if not reg or not cmd.strip():
        return None
    names = _host_names(reg)
    for seg in _segments(cmd):
        try:
            toks = shlex.split(seg, posix=True)
        except ValueError:
            toks = seg.split()
        if not toks:
            continue
        low = seg.lower()
        # 0. the owner's window is opened only by the owner
        if re.search(r"live_guard\.py[\"']?\s+allow\b", seg):
            return "only the owner opens a live-change window (`live_guard.py allow`), from their own terminal"
        # 1. ssh to a live host: a write, or an interactive shell
        for i, t in enumerate(toks):
            if Path(t).name.lower() in ("ssh", "ssh.exe"):
                dest, rest = _ssh_target(toks[i:])
                rest = _drop_local_redirects(rest)
                if dest and _host_of(dest) in names:
                    remote = " ".join(rest)
                    if not rest:
                        return f"an interactive shell on live host {_host_of(dest)}"
                    if REMOTE_WRITE.search(HARMLESS_REDIRECT.sub(" ", remote)) and not _only_tmp(remote):
                        return f"a write on live host {_host_of(dest)}: {remote[:120]}"
                break
        # 2. uploads to a live host outside /tmp
        if toks and Path(toks[0]).name.lower() in ("scp", "rsync", "scp.exe"):
            for t in toks[1:]:
                if ":" in t and not t.startswith("-") and _host_of(t) in names:
                    path = t.split(":", 1)[1]
                    if t is toks[-1] and not path.startswith("/tmp/"):
                        return f"an upload to live host {_host_of(t)} outside /tmp: {t}"
        # 3. GitHub writes on a live repository
        if GH_WRITE.search(seg):
            repo = _repo_named(reg, _repo_flag(toks)) or (None if _repo_flag(toks) else _project_of_cwd(reg, cwd))
            if repo is not None or _repo_flag(toks) is None and not cwd:
                return f"a GitHub change on live repository {repo.get('github') if repo else '(this one)'}: {seg.strip()[:120]}"
        # 4. a push to a branch that deploys
        if "git" in toks and "push" in toks:
            repo = _project_of_cwd(reg, cwd)
            m = re.search(r"git\s+-C\s+(\"[^\"]+\"|'[^']+'|\S+)", seg)
            if m:
                repo = _project_of_cwd(reg, m.group(1).strip("\"'")) or repo
            if repo is not None:
                deploy = set(repo.get("deploy_branches") or [])
                targets = _push_targets(toks) or [_current_branch(cwd) or "?"]
                hit = [b for b in targets if b in deploy or b == "?"]
                if hit or "--mirror" in toks or "--all" in toks:
                    return f"a push to {repo.get('github')} branch {', '.join(hit) or 'all'}: that deploys to live"
        # 5. protected processes on this PC
        if KILL.search(seg):
            for p in reg.get("local_protected") or []:
                if any(n.lower() in low for n in p.get("match") or []):
                    return f"stopping {p.get('name')}, which the owner keeps running ({p.get('why', '')})"
        for p in reg.get("local_protected") or []:
            for stop in p.get("stop_commands") or []:
                if stop.lower() in low:
                    return f"stopping {p.get('name')}, which the owner keeps running"
        # 6. named deploy commands
        for d in reg.get("deploy_commands") or []:
            if d.lower() in low:
                return f"a deploy command ({d})"
    return None


def _drop_local_redirects(words: list[str]) -> list[str]:
    """`ssh host 'cmd' > file` redirects on THIS machine: shlex leaves `>` and its target as separate words, while a
    redirect inside the quoted remote command stays inside one word."""
    out, skip = [], False
    for w in words:
        if skip:
            skip = False
            continue
        if re.fullmatch(r"\d?>>?|\d?>&\d|&>", w):
            skip = not w.endswith(("&1", "&2"))
            continue
        if re.match(r"\d?>>?\S", w):
            continue
        out.append(w)
    return out


def _only_tmp(remote: str) -> bool:
    """True when every path the remote command writes is under /tmp (staging an upload is not a live change).
    Any sudo, service, container or database word makes it a live change whatever the paths."""
    if re.search(r"\bsudo\b|\bsu\b|systemctl|docker|compose|psql|caddy|kill|crontab|apt|reboot|shutdown", remote, re.I):
        return False
    paths = re.findall(r"(?<![\w.-])(/[^\s'\";&|]+|~[^\s'\";&|]*)", remote)
    return bool(paths) and all(p.startswith("/tmp/") or p == "/tmp" or p.startswith("/dev/null") for p in paths)


# --------------------------------------------------------------------------- probes

# Runs where the services are (python3, standard library only). One TLS connection per service with SNI = the host:
# verified against the trust store first; when that fails, again unverified, only to read the status code.
PROBE = r'''
import json, socket, ssl, sys
def get(ip, host, path, ctx):
    with socket.create_connection((ip, 443), timeout=15) as raw:
        with ctx.wrap_socket(raw, server_hostname=host) as tls:
            cert = tls.getpeercert()
            tls.sendall(("GET %s HTTP/1.1\r\nHost: %s\r\nUser-Agent: aeom-live-guard\r\nConnection: close\r\n\r\n" % (path, host)).encode())
            first = tls.recv(64).split(b"\r\n", 1)[0].split()
            return cert, int(first[1]) if len(first) > 1 else None
out = []
for s in json.load(sys.stdin):
    host, path, ip = s["host"], s.get("path", "/"), s.get("connect", "127.0.0.1")
    r = {"id": s["id"], "host": host, "path": path}
    try:
        cert, r["status"] = get(ip, host, path, ssl.create_default_context())
        r["issuer"] = dict(x[0] for x in cert.get("issuer", ())).get("organizationName", "?")
        r["not_after"] = cert.get("notAfter")
        r["cert_ok"] = True
    except Exception as e:
        r["cert_ok"], r["cert_error"] = False, (type(e).__name__ + ": " + str(e))[:200]
        try:
            ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
            r["status"] = get(ip, host, path, ctx)[1]
        except Exception as e2:
            r["status"], r["status_error"] = None, (type(e2).__name__ + ": " + str(e2))[:200]
    out.append(r)
print(json.dumps(out))
'''


def probe(reg: dict) -> list[dict]:
    services = reg.get("services") or []
    by_via: dict[str, list[dict]] = {}
    for s in services:
        by_via.setdefault(s.get("probe_via") or reg.get("probe", {}).get("via") or "", []).append(s)
    results: list[dict] = []
    for via, group in by_via.items():
        payload = json.dumps([{"id": s["id"], "host": s["host"], "path": s.get("path", "/"),
                               "connect": s.get("connect", "127.0.0.1" if via else s["host"])} for s in group])
        if via:
            args = shlex.split(via) + ["-o", "BatchMode=yes", "python3", "-c", shlex.quote(PROBE)]
        else:
            args = [sys.executable, "-c", PROBE]
        try:
            r = subprocess.run(args, input=payload, capture_output=True, text=True, timeout=300)
            results.extend(json.loads(r.stdout.strip().splitlines()[-1]))
        except (OSError, subprocess.SubprocessError, ValueError, IndexError) as e:
            results.extend({"id": s["id"], "host": s["host"], "status": None, "cert_ok": False,
                            "status_error": f"probe failed via {via or 'local'}: {e}"} for s in group)
    want = {s["id"]: s for s in services}
    for r in results:
        s = want.get(r["id"], {})
        r["expect"] = s.get("expect_status", 200)
        r["healthy"] = r.get("status") == r["expect"] and (r.get("cert_ok") or s.get("cert") == "none")
    return results


def save(results: list[dict], label: str = "") -> Path:
    d = state_dir()
    d.mkdir(parents=True, exist_ok=True)
    stamp = now().strftime("%Y%m%dT%H%M%SZ")
    doc = {"at": now().isoformat(timespec="seconds"), "label": label, "services": results}
    p = d / f"snapshot-{stamp}.json"
    text = json.dumps(doc, indent=2)
    p.write_text(text, encoding="utf-8")
    (d / "latest.json").write_text(text, encoding="utf-8")
    return p


def compare(before: list[dict], after: list[dict]) -> list[str]:
    """Regressions: healthy before, not healthy after (or gone)."""
    b = {r["id"]: r for r in before}
    a = {r["id"]: r for r in after}
    bad = []
    for sid, r in b.items():
        if not r.get("healthy"):
            continue
        n = a.get(sid)
        if n is None:
            bad.append(f"{sid}: no longer probed")
        elif not n.get("healthy"):
            why = n.get("cert_error") or n.get("status_error") or f"status {n.get('status')} (expected {n.get('expect')})"
            bad.append(f"{sid} ({n['host']}{n.get('path', '/')}): {why}")
    return bad


def line(r: dict) -> str:
    mark = "OK  " if r.get("healthy") else "BAD "
    cert = r.get("issuer", "-") if r.get("cert_ok") else f"no valid cert ({(r.get('cert_error') or '')[:60]})"
    return f"  {mark}{r['id']:<22} {r['host'] + r.get('path', '/'):<40} {str(r.get('status')):<5} {cert}"


# --------------------------------------------------------------------------- commands

def cmd_status(reg: dict) -> int:
    print(f"live estate ({register_path()}), updated {reg.get('updated', '?')}")
    for h in _hosts(reg):
        print(f"- host {h.get('id')}: {', '.join(h.get('ssh_aliases') or [])} {', '.join(h.get('ips') or [])}  {h.get('note', '')}")
    print("services:")
    for s in reg.get("services") or []:
        print(f"  {s['id']:<22} https://{s['host']}{s.get('path', '/')}  expect {s.get('expect_status', 200)}  owner {s.get('project', '?')}")
    print("shared resources (a change here can break another project):")
    for r in reg.get("shared") or []:
        print(f"  {r['id']:<22} {r.get('what', '')}  owners: {', '.join(r.get('owners') or [])}")
    print("repositories that deploy:")
    for r in reg.get("repos") or []:
        print(f"  {r.get('github'):<28} deploys from {', '.join(r.get('deploy_branches') or []) or '(manual only)'}  {r.get('note', '')}")
    for p in reg.get("local_protected") or []:
        print(f"protected on this PC: {p.get('name')}: {p.get('why', '')}")
    w = window()
    print(f"live-change window: {'OPEN until ' + w['until'] + ' for: ' + w.get('reason', '') if w else 'closed'}")
    print("rules: playbooks/live_change.md. Before a change: snapshot. After: check. A regression: restore, stop, tell the owner.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sp = sub.add_parser("snapshot")
    sp.add_argument("--label", default="")
    ck = sub.add_parser("check")
    ck.add_argument("--against", help="a snapshot file (default .live-guard/latest.json)")
    cl = sub.add_parser("classify")
    cl.add_argument("--cwd")
    cl.add_argument("command", nargs=argparse.REMAINDER)
    al = sub.add_parser("allow")
    al.add_argument("--minutes", type=int, required=True)
    al.add_argument("--reason", required=True)
    sub.add_parser("revoke")
    a = ap.parse_args()

    reg = load_register()
    if reg is None:
        print(f"no live-estate register at {register_path()}: nothing is protected. Create it from "
              f"templates/live-estate.example.json (playbooks/live_change.md).")
        return 0 if a.cmd in ("status", "classify") else 2

    if a.cmd == "status":
        return cmd_status(reg)
    if a.cmd == "classify":
        words = [w for w in a.command if w != "--"]
        why = classify(" ".join(words), reg, a.cwd or os.getcwd())
        print(f"LIVE CHANGE: {why}" if why else "not a live change")
        return 1 if why else 0
    if a.cmd == "allow":
        if os.environ.get("CLAUDECODE") or os.environ.get("CLAUDE_CODE_ENTRYPOINT"):
            print("refused: an agent session cannot open a live-change window; the owner runs this in their own terminal")
            return 3
        if not 1 <= a.minutes <= 240:
            print("--minutes is 1 to 240")
            return 2
        state_dir().mkdir(parents=True, exist_ok=True)
        until = (now() + dt.timedelta(minutes=a.minutes)).isoformat(timespec="seconds")
        allow_file().write_text(json.dumps({"until": until, "reason": a.reason, "opened": now().isoformat(timespec="seconds")}),
                                encoding="utf-8")
        print(f"live-change window open until {until} for: {a.reason}")
        return 0
    if a.cmd == "revoke":
        try:
            allow_file().unlink()
        except FileNotFoundError:
            pass
        print("live-change window closed")
        return 0
    if a.cmd == "snapshot":
        res = probe(reg)
        p = save(res, a.label)
        for r in res:
            print(line(r))
        print(f"snapshot: {p}")
        return 0
    if a.cmd == "check":
        src = Path(a.against) if a.against else state_dir() / "latest.json"
        if not src.exists():
            print(f"no snapshot at {src}: take one BEFORE the change (live_guard.py snapshot)")
            return 2
        before = json.loads(src.read_text(encoding="utf-8"))["services"]
        after = probe(reg)
        for r in after:
            print(line(r))
        bad = compare(before, after)
        if bad:
            print("\nREGRESSION: these were healthy before the change and are not now:")
            for b in bad:
                print(f"  - {b}")
            for s in reg.get("shared") or []:
                if s.get("restore"):
                    print(f"  restore {s['id']}: {s['restore']}")
            print("Restore, stop, and tell the owner (playbooks/live_change.md).")
            return 1
        print(f"\nno regression against {src.name} ({len(before)} services)")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
