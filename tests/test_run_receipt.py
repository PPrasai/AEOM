"""Direct-run evidence controls in isolated Git repositories."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/run_receipt.py"


class Receipt(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dest = self.root / ".aeom/evidence/run-receipts"
        self.git("init", "-q")
        (self.root / "input").write_bytes(b"a")
        self.git("add", "input")
        self.git("commit", "-qm", "initial")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        *args], cwd=self.root, check=True)

    def invoke(self, cmd, rc=0, marker=None):
        args = [sys.executable, str(SCRIPT), "--project", str(self.root)]
        if marker:
            args.extend(["--build-id-file", marker])
        p = subprocess.run(args + ["--"] + cmd, capture_output=True, text=True)
        self.assertEqual(p.returncode, rc, p.stderr)
        run = p.stderr.split("receipt ")[-1].split(":")[0]
        content = (self.dest / (run + ".json")).read_text(encoding="utf-8")
        self.assertNotIn("sensitive-sentinel", content)
        start = json.loads((self.dest / (run + ".start.json")).read_text(encoding="utf-8"))
        self.assertNotIn("exit_code", start)
        record = json.loads(content)
        self.assertEqual(start["start"], record["start"])
        self.assertFalse(record["gate_credit"])
        return record

    def test_controls(self):
        result = self.invoke([sys.executable, "-c", "print('sensitive-sentinel')"])
        self.assertEqual(result["assessment"], "source endpoints match, build unknown")
        self.assertEqual(self.invoke([sys.executable, "-c", "exit(7)"], 7)["exit_code"], 7)
        self.assertEqual(self.invoke(["missing-binary-for-receipt-test"], 127)["outcome"], "launch_failed")

    def test_command_script_on_path(self):
        """npx and npm are .cmd files on Windows: a bare name must still start them and keep their exit code."""
        with tempfile.TemporaryDirectory() as tools:
            tool = Path(tools) / ("fake-npx.cmd" if os.name == "nt" else "fake-npx")
            tool.write_text("@exit /b 5\n" if os.name == "nt" else "#!/bin/sh\nexit 5\n", encoding="utf-8")
            tool.chmod(0o755)
            old = os.environ["PATH"]
            os.environ["PATH"] = tools + os.pathsep + old
            try:
                self.assertEqual(self.invoke(["fake-npx", "test"], 5)["outcome"], "exited")
            finally:
                os.environ["PATH"] = old

    def test_build(self):
        marker = ".aeom/build-id"
        (self.root / ".aeom").mkdir()
        (self.root / marker).write_bytes(b"old")
        same = self.invoke([sys.executable, "-c", "pass"], marker=marker)
        self.assertIn("provenance unverified", same["assessment"])
        moved = self.invoke([sys.executable, "-c", "open('.aeom/build-id','w').write('new')"], marker=marker)
        self.assertIn("build changed", moved["assessment"])

    def test_revision(self):
        record = self.invoke(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                              "commit", "-qm", "other", "--allow-empty"])
        self.assertIn("revision changed", record["assessment"])

    def test_dirty(self):
        for name in ("input", "new file"):
            cmd = [sys.executable, "-c", f"open({name!r},'w').write('sensitive-sentinel')"]
            self.assertIn("inputs changed", self.invoke(cmd)["assessment"])
        self.assertIn("inputs changed", self.invoke(["git", "add", "input"])["assessment"])

    def test_no_git(self):
        self.root = self.root / "nested"
        self.root.mkdir()
        self.git("init", "-q")
        self.dest = self.root / ".aeom/evidence/run-receipts"
        self.assertEqual(self.invoke([sys.executable, "-c", "pass"])["assessment"], "source unknown")


if __name__ == "__main__":
    unittest.main()
