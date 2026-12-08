#!/usr/bin/env python3
"""Self-test for the owner board (board.py, findings escalate --default, the Stop hook's inbox reminder).

    python aeom/tests/test_board.py

The page itself lives on claude.ai and is reached only by the agent; this tests what the harness prepares for it.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

if os.name == "nt" and not sys.flags.utf8_mode:
    sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.argv]))
os.environ["PYTHONUTF8"] = "1"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_build_loop as t  # noqa: E402

S = t.S
check, hook = t.check, t.hook
sys.path.insert(0, str(S))
import aeom_lib as lib  # noqa: E402


def run(script: str, *args: str) -> subprocess.CompletedProcess:
    return t.run(str(S / script), *args)


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        ws = Path(td)
        proj = t.make_project(ws)
        cfg = ws / "board.json"
        os.environ["AEOM_BOARD_CONFIG"] = str(cfg)            # never the real workspace's board
        a = proj / ".aeom"
        (a / "build_session.json").write_text(json.dumps({"active": True, "started": "2026-12-06T00:00:00+00:00",
                                                          "session_count": 2, "paused_s": 3600,
                                                          "delegated": {"sprint": "3.4", "at": lib.utc_now(),
                                                                        "actor": "h", "hours": 6}}))
        lib.append_jsonl(lib.evidence_dir(proj) / "sessions.jsonl", {"session": 1, "hours": 2.5})
        import findings
        dt = (findings.decision_types() or ["scope_change"])[0]
        r = run("findings.py", "escalate", "--project", str(proj), "--decision-type", dt, "--question", "Ship X?",
                "--actor", "h", "--default", "build without X")
        check("escalate without --why is refused (the owner needs the context)", r.returncode != 0
              and "--why" in r.stdout + r.stderr, r.stdout + r.stderr)
        why = "X is in the design but not in the contract; shipping it means a contract change."
        run("findings.py", "escalate", "--project", str(proj), "--decision-type", dt, "--question", "Ship X?",
            "--why", why, "--actor", "h", "--default", "build without X")
        rows = lib.read_jsonl(a / "escalations.jsonl")
        check("escalate --default and --why are stored with the question", rows and rows[-1].get("default") ==
              "build without X" and rows[-1].get("why") == why, str(rows))
        newer = "X is on the design board only; the frozen contract has no command for it, so it needs your yes."
        r = run("findings.py", "context", "--project", str(proj), "--id", "ESC-001", "--why", newer, "--actor", "h")
        check("context replaces the why of an open escalation", r.returncode == 0
              and findings.escalations(proj)[0].get("why") == newer, r.stdout + r.stderr)
        lib.append_jsonl(a / "defects.jsonl", {"event": "open", "id": "DEF-001", "ts": "x", "severity": "major",
                                               "title": "Broken list"})
        r = run("board.py", "roadmap", "--project", str(proj), "--id", "S1", "--state", "now")
        check("roadmap: a new item needs a title", r.returncode != 0, r.stdout + r.stderr)
        run("board.py", "roadmap", "--project", str(proj), "--id", "S0", "--title", "Slice 0", "--state", "done")
        run("board.py", "roadmap", "--project", str(proj), "--id", "S1", "--title", "Slice 1", "--state", "now",
            "--pct", "40")
        r = run("board.py", "snapshot", "--project", str(proj), "--step", "sprint 3.4", "--pct", "55", "--eta", "2 d")
        try:
            d = json.loads(r.stdout)["data"]
        except (ValueError, KeyError):
            d = {}
        s = d.get("session", {})
        check("snapshot: session facts from the project (number, delegated sprint, hours less the pause)",
              s.get("number") == 2 and s.get("delegated_sprint") == "3.4" and s.get("build_hours_done") == 2.5
              and isinstance(s.get("elapsed_h"), float), r.stdout[-600:] + r.stderr)
        check("snapshot: the owner's questions with their default, the open majors, the roadmap",
              [w["id"] for w in d.get("waiting", [])] == ["ESC-001"] and d["waiting"][0]["default"] == "build without X"
              and d["waiting"][0]["why"] == newer and d["waiting"][0]["decision_type"] == dt
              and [b["id"] for b in d.get("blockers", [])] == ["DEF-001"]
              and [x["state"] for x in d.get("roadmap", [])] == ["done", "now"], json.dumps(d)[:600])
        r = run("board.py", "snapshot", "--project", str(proj))
        e = json.loads(r.stdout)["data"]["estimate"]
        check("snapshot: step, % and ETA are kept when not given", e.get("pct") == 55 and e.get("step") == "sprint 3.4",
              str(e))
        r = run("board.py", "snapshot", "--project", str(proj), "--pct", "140")
        check("snapshot: a % outside 0..100 is refused", r.returncode != 0)

        def snap(*extra: str) -> dict:
            return json.loads(run("board.py", "snapshot", "--project", str(proj), *extra).stdout)["data"]
        snap("--stage", "Slice 1")
        check("snapshot: the stage name is kept across snapshots", snap()["estimate"].get("stage") == "Slice 1")
        d = snap()
        check("project_pct: weight 1 each, S0 done = 100, S1 40 -> 70", d.get("project_pct") == 70.0, str(d.get("project_pct")))
        r = run("board.py", "roadmap", "--project", str(proj), "--id", "S1", "--weight", "-1")
        check("roadmap: a negative weight is refused", r.returncode != 0, r.stdout + r.stderr)
        run("board.py", "roadmap", "--project", str(proj), "--id", "S0", "--weight", "3")
        check("project_pct: weights count (3 x 100, 1 x 40 -> 85)", snap().get("project_pct") == 85.0)
        run("board.py", "roadmap", "--project", str(proj), "--id", "S0", "--weight", "0")
        check("project_pct: weight 0 is not counted (only S1 -> 40)", snap().get("project_pct") == 40.0)
        run("board.py", "roadmap", "--project", str(proj), "--id", "S1", "--weight", "0")
        check("project_pct: all weights 0 -> null", snap().get("project_pct") is None)
        run("board.py", "roadmap", "--project", str(proj), "--id", "S0", "--weight", "1")
        run("board.py", "roadmap", "--project", str(proj), "--id", "S1", "--weight", "1")

        r = run("board.py", "due", "--project", str(proj))
        check("due: no board configured, nothing is due", r.returncode == 0, r.stdout)
        cfg.write_text(json.dumps({"slug": "board-slug", "poll_minutes": 30}))
        r = run("board.py", "due", "--project", str(proj))
        check("due: a board whose inbox was never read is due", r.returncode == 1, r.stdout)
        h = hook("stop", {"cwd": str(proj)})
        check("Stop hook: reminds to read the board's inbox (and still defers to the delegated sprint)",
              "owner board" in str(h.get("systemMessage", "")) and "board-slug" in str(h.get("systemMessage", ""))
              and "deferred" in str(h.get("systemMessage", "")) and h.get("decision") != "block", str(h))
        r = run("board.py", "ack", "--project", str(proj), "--id", "iv1", "--said", "Do slice 4 first",
                "--action", "moved slice 4 ahead", "--actor", "orch", "--status", "done")
        trail = lib.read_jsonl(a / "board" / "interventions.jsonl")
        check("ack: the owner's words and the action stay in the project's trail",
              r.returncode == 0 and trail and trail[-1]["said"] == "Do slice 4 first" and trail[-1]["status"] == "done",
              str(trail))
        r = run("board.py", "due", "--project", str(proj))
        h = hook("stop", {"cwd": str(proj)})
        check("after reading the inbox: not due, and the Stop hook says nothing about the board",
              r.returncode == 0 and "owner board" not in str(h.get("systemMessage", "")), r.stdout + str(h))
        for cmd in ("snapshot", "roadmap", "ack", "polled", "due", "where"):
            r = run("board.py", cmd, "-h")
            check(f"{cmd} -h prints its help (a bare % in a help text crashed argparse)",
                  r.returncode == 0 and "usage:" in r.stdout, (r.stdout + r.stderr)[-300:])
        del os.environ["AEOM_BOARD_CONFIG"]
    failed =[n for n, ok, _ in t.RESULTS if not ok]
    print(f"\n{len(t.RESULTS) - len(failed)}/{len(t.RESULTS)} checks behaved as specified")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
