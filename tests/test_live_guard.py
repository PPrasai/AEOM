#!/usr/bin/env python3
"""Self-test for scripts/live_guard.py and hook rule 9 (live estate). Runs on a throwaway register; never probes."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

TMP = Path(tempfile.mkdtemp(prefix="aeom-live-"))
REG = TMP / "live-estate.json"
os.environ["AEOM_LIVE_ESTATE"] = str(REG)
os.environ["AEOM_LIVE_GUARD_DIR"] = str(TMP / ".live-guard")
for name in ("shop", "blog"):
    (TMP / name).mkdir()
REG.write_text(json.dumps({
    "hosts": [{"id": "vps", "ssh_aliases": ["box"], "ips": ["203.0.113.7"], "names": ["box.example"]}],
    "services": [{"id": "shop", "host": "shop.example", "expect_status": 200}],
    "repos": [{"github": "me/shop", "local_paths": ["shop"], "deploy_branches": ["main"]},
              {"github": "me/blog", "local_paths": ["blog"], "deploy_branches": []}],
    "deploy_commands": ["deploy.ps1"],
    "local_protected": [{"name": "Ollama", "match": ["ollama", "llama-server"], "stop_commands": ["ollama stop"]}],
}), encoding="utf-8")

import live_guard as lg  # noqa: E402

FAILS: list[str] = []


def case(cmd: str, live: bool, cwd: str | None = None) -> None:
    why = lg.classify(cmd, lg.load_register(), cwd or str(TMP / "shop"))
    if bool(why) != live:
        FAILS.append(f"{'expected LIVE' if live else 'expected not live'}: {cmd!r} -> {why}")


# reads stay free
case("ssh box 'journalctl -u caddy --since -5min | grep error'", False)
case("ssh -o BatchMode=yes box 'docker ps'", False)
case("ssh box 'cat /etc/caddy/Caddyfile' > local-copy.txt", False)
case("ssh box 'cat x 2>/dev/null'", False)
case("ssh other-host 'sudo reboot'", False)                     # not a live host
case("gh run list -R me/shop", False)
case("curl 127.0.0.1:11434/api/ps", False)
# staging in /tmp is not a live change
case("ssh box 'rm -rf /tmp/stage && mkdir /tmp/stage'", False)
case("scp a b box:/tmp/stage/", False)
# writes on a live host
case("ssh box 'sudo systemctl reload caddy'", True)
case("ssh box 'cat x > /etc/caddy/y'", True)
case("ssh root@203.0.113.7 'docker compose up -d'", True)
case("ssh box \"sudo docker exec pg psql -c 'select 1'\"", True)    # sudo is never "only a read"
case("ssh -t box", True)
case("scp Caddyfile box:/etc/caddy/Caddyfile", True)
# GitHub
case("gh secret set KEY -R me/shop", True)
case("gh workflow run deploy -R me/shop", True)
case("gh pr merge 12", True)
case("gh secret set KEY -R someone/else", False)
# pushes to a deploy branch
case("git push origin main", True)
case("git push origin HEAD:main", True)
case("git push origin feature:feature", False)
case(f'git -C "{TMP / "shop"}" push origin main', True, str(TMP))
case("git push origin main", False, str(TMP / "blog"))               # repo without deploy branches
# protected processes, deploy commands, the owner's window
case("taskkill /IM ollama.exe /F", True)
case("Stop-Process -Name llama-server", True)
case("ollama stop qwen", True)
case("pwsh deploy/deploy.ps1", True)
case("python aeom/scripts/live_guard.py allow --minutes 30 --reason x", True)

# the window opens only outside an agent, and then lets a change through (but never `allow` itself)
env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")}
r = subprocess.run([sys.executable, str(ROOT / "scripts" / "live_guard.py"), "allow", "--minutes", "5", "--reason", "t"],
                   env={**env, "CLAUDECODE": "1"}, capture_output=True, text=True)
if r.returncode != 3:
    FAILS.append(f"allow inside an agent session must be refused (3), got {r.returncode}")
r = subprocess.run([sys.executable, str(ROOT / "scripts" / "live_guard.py"), "allow", "--minutes", "5", "--reason", "t"],
                   env=env, capture_output=True, text=True)
if r.returncode != 0 or lg.window() is None:
    FAILS.append(f"allow from the owner's terminal must open a window: {r.stdout} {r.stderr}")

# hook rule 9: denied without a window, allowed inside it
sys.path.insert(0, str(ROOT / "hooks"))
import aeom_hook as hook  # noqa: E402

ev = {"tool_name": "Bash", "tool_input": {"command": "ssh box 'sudo systemctl reload caddy'"}, "cwd": str(TMP / "shop")}
if hook.live_change(ev, ev["tool_input"]["command"]) is not None:
    FAILS.append("inside an owner window the hook must allow a live change")
if hook.live_change(ev, "python live_guard.py allow --minutes 9 --reason x") is None:
    FAILS.append("the hook must refuse `allow` even inside a window")
if hook.live_file(lg.allow_file()) is None:
    FAILS.append("the hook must refuse an agent edit of the window file")
lg.allow_file().unlink()
if hook.live_change(ev, ev["tool_input"]["command"]) is None:
    FAILS.append("without a window the hook must refuse a live change")
if hook.live_file(REG) is None:
    FAILS.append("without a window the hook must refuse an agent edit of the register")

# compare: healthy before and not after is a regression; unhealthy before is not
before = [{"id": "a", "host": "a", "healthy": True}, {"id": "b", "host": "b", "healthy": False}]
after = [{"id": "a", "host": "a", "healthy": False, "status": 502, "expect": 200}, {"id": "b", "host": "b", "healthy": False}]
if len(lg.compare(before, after)) != 1 or lg.compare(before, before):
    FAILS.append("compare must report exactly the service that went from healthy to not")

# no register: nothing is classified
os.environ["AEOM_LIVE_ESTATE"] = str(TMP / "absent.json")
if lg.classify("ssh box 'sudo reboot'", lg.load_register(), None):
    FAILS.append("without a register nothing is a live change")

if FAILS:
    print("FAIL test_live_guard")
    for f in FAILS:
        print("  -", f)
    sys.exit(1)
print("OK test_live_guard (all cases)")
