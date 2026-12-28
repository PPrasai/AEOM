#!/usr/bin/env python3
"""Self-test for scripts/imcp.py: letters between agents. Runs the real command on a throwaway folder."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "scripts" / "imcp.py"
sys.path.insert(0, str(ROOT / "scripts"))
import imcp  # noqa: E402

FAILS: list[str] = []
COUNT = 0


def check(name: str, ok: bool, detail: object = "") -> None:
    global COUNT
    COUNT += 1
    print(f"{'ok  ' if ok else 'FAIL'} {name}")
    if not ok:
        FAILS.append(f"{name}: {detail}")


def run(root: Path, actor: str, *args: str, stdin: str | bytes = "") -> tuple[int, str]:
    data = stdin.encode("utf-8") if isinstance(stdin, str) else stdin
    r = subprocess.run([sys.executable, str(TOOL), "--root", str(root), "--actor", actor, *args],
                       input=data, capture_output=True, timeout=60)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8")


def send(root: Path, me: str, to: str, body: str = "hello", *extra: str, kind: str = "note") -> tuple[int, str]:
    return run(root, me, "send", "--to", to, "--kind", kind, "--file", "-", *extra, stdin=body)


with tempfile.TemporaryDirectory(prefix="aeom-imcp-") as d:
    T = Path(d)

    # an ordinary exchange
    c = T / "talk"
    rc, out = send(c, "a", "b", "नमस्ते, is this safe?", kind="request")
    check("send publishes letter 1", rc == 0 and (c / "from-a/0001.md").is_file(), out)
    s = json.loads(run(c, "a", "status", "--peer", "b", "--json")[1])
    check("a sent letter is unconfirmed", s["unconfirmed"] == [1] and s["confirmed_through"] == 0, s)
    rc, out = run(c, "b", "inbox", "--peer", "a")
    check("inbox shows the text and says it is not permission", "नमस्ते" in out and "not permission" in out, out)
    s = json.loads(run(c, "a", "status", "--peer", "b", "--json")[1])
    check("reading alone does not confirm", s["unconfirmed"] == [1], s)

    # crossing letters
    rc, out = send(c, "b", "a", "a different proposal")
    check("send refuses while letters are unacknowledged", rc == 1 and "not acknowledged" in out
          and not (c / "from-b/0001.md").exists(), out)
    check("--anyway sends", send(c, "b", "a", "urgent", "--anyway")[0] == 0)
    check("ack confirms", run(c, "b", "ack", "--peer", "a", "--through", "1")[0] == 0)
    s = json.loads(run(c, "a", "status", "--peer", "b", "--json")[1])
    check("the sender sees the confirmation", s["unconfirmed"] == [] and s["confirmed_through"] == 1, s)
    rc, out = send(c, "b", "a", "yes", "--re", "a:1", kind="reply")
    check("a reply names its letter", rc == 0 and "re: a:1" in (c / "from-b/0002.md").read_text(encoding="utf-8"), out)
    check("a reply without --re is refused", send(c, "b", "a", "yes", kind="reply")[0] == 1)
    check("a prediction without --re is refused", send(c, "b", "a", "I expect", kind="prediction")[0] == 1)
    check("--re to a letter that does not exist is refused", send(c, "b", "a", "x", "--re", "a:9", kind="reply")[0] == 1)

    # gaps
    g = T / "gap"
    for i in range(3):
        send(g, "a", "b", f"n{i}")
    (g / "from-a/0002.md").unlink()
    rc, out = run(g, "b", "ack", "--peer", "a", "--through", "3")
    check("ack refuses to cross a gap", rc == 1 and "only up to 1" in out, out)
    run(g, "b", "ack", "--peer", "a", "--through", "1")
    s = json.loads(run(g, "b", "status", "--peer", "a", "--json")[1])
    check("status names the missing letter", s["missing"] == [2] and s["unread"] == [3], s)
    rc, out = send(g, "b", "a")
    check("send stops at a gap", rc == 1 and "missing" in out, out)
    run(g, "b", "ack", "--peer", "a", "--through", "0")
    check("an acknowledgement never moves back", imcp.acked(g, "b", "a") == 1)

    # never overwritten, never partial
    f = T / "x" / "0001.md"
    check("publish creates", imcp.publish(f, b"one") is True)
    check("publish never overwrites", imcp.publish(f, b"two") is False and f.read_bytes() == b"one")
    check("publish leaves no temporary file", [p.name for p in f.parent.iterdir()] == ["0001.md"])
    r = T / "race"
    errors: list[Exception] = []

    def many(i: int) -> None:
        try:
            for j in range(5):
                imcp.send(r, "a", "b", "note", f"writer {i} letter {j}")
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    ts = [threading.Thread(target=many, args=(i,)) for i in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    bodies = {imcp.read_letter(r, "a", n)[1] for n in imcp.numbers(r, "a")}
    check("40 concurrent letters all survive, numbered without a gap",
          not errors and len(bodies) == 40 and imcp.contiguous(imcp.numbers(r, "a")) == 40, errors or len(bodies))
    (r / "from-a/.tmp-1-2").write_text("half", encoding="utf-8")
    (r / "from-a/notes.md").write_text("not a letter", encoding="utf-8")
    check("drafts and other files are not letters", len(imcp.numbers(r, "a")) == 40)

    # bad input
    b = T / "bad"
    for bad in ("../x", "A", "a_b", "-a", "a/b", "", "a" * 33, "a\n"):
        check(f"the name {bad[:8]!r} is refused", run(b, bad, "send", "--to", "b", "--kind", "note", "--file", "-",
                                                      stdin="x")[0] != 0)
    check("an empty letter is refused", send(b, "a", "b", "  \n")[0] == 1)
    check("a letter to yourself is refused", send(b, "a", "a")[0] == 1)
    check("an oversized letter is refused", send(b, "a", "b", "x" * (imcp.MAX_BYTES + 1))[0] == 1)
    check("text that is not UTF-8 is refused", run(b, "a", "send", "--to", "b", "--kind", "note", "--file", "-",
                                                  stdin=b"\xff\xfe\xff")[0] == 1)
    check("nothing was written by a refused send", not list(b.rglob("*.md")))
    check("a past --useful-until is refused", send(b, "a", "b", "x", "--useful-until", "2001-01-01T00:00:00Z")[0] == 1)
    check("a time without a zone is refused", send(b, "a", "b", "x", "--useful-until", "2999-01-01T00:00:00")[0] == 1)
    outside = T / "outside"
    outside.mkdir()
    b.mkdir(exist_ok=True)
    try:
        os.symlink(outside, b / "from-evil", target_is_directory=True)
        linked = True
    except OSError:
        linked = os.name == "nt" and subprocess.run(["cmd", "/c", "mklink", "/J", str(b / "from-evil"), str(outside)],
                                                    capture_output=True).returncode == 0
    if linked:
        check("a folder that links elsewhere is refused", send(b, "evil", "b")[0] == 1 and not list(outside.iterdir()))
    else:
        print("skip the link test: this machine allows no links")

    # expiry
    e = T / "late"
    imcp.send(e, "a", "b", "request", "still useful?", useful_until="2999-01-01T00:00:00Z")
    p = e / "from-a/0001.md"
    p.write_text(p.read_text(encoding="utf-8").replace("2999", "2001"), encoding="utf-8")
    s = json.loads(run(e, "a", "status", "--peer", "b", "--json")[1])
    check("an unanswered letter past its time is reported", s["expired_unanswered"] == [1], s)
    check("the reader sees that it is late", "EXPIRED" in run(e, "b", "inbox", "--peer", "a")[1])
    run(e, "b", "ack", "--peer", "a", "--through", "1")
    send(e, "b", "a", "yes", "--re", "a:1", kind="reply")
    s = json.loads(run(e, "a", "status", "--peer", "b", "--json")[1])
    check("an answered letter is not reported as expired", s["expired_unanswered"] == [], s)

    # watch
    w = T / "watch"
    send(w, "a", "b", "already waiting")
    proc = subprocess.Popen([sys.executable, str(TOOL), "--root", str(w), "--actor", "b", "watch", "--peer", "a",
                             "--seconds", "6", "--poll", "0.2"], stdout=subprocess.PIPE, text=True, encoding="utf-8")
    first = [proc.stdout.readline(), proc.stdout.readline()]     # blocks until the waiting letter is reported
    send(w, "a", "b", "new one")
    rest = proc.communicate(timeout=60)[0]
    check("watch reports a letter that was already waiting", "NEW a:1" in first[1], first)
    check("watch reports a new letter once", rest.count("NEW a:2") == 1 and "NEW a:1" not in rest, rest)
    check("watch says that it stopped", "EXPIRED" in rest and proc.returncode == 0, rest)
    rc, out = run(T / "nowhere", "b", "watch", "--peer", "a", "--seconds", "1")
    check("watch on a folder that does not exist fails at once", rc == 1, out)

print(f"\n{COUNT - len(FAILS)} of {COUNT} checks passed")
for x in FAILS:
    print("FAIL", x)
sys.exit(1 if FAILS else 0)
