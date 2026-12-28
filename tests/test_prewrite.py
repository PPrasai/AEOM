"""Exercise the CLI in a disposable repository."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/prewrite.py"


class Prewrite(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "repo"
        self.git("init", "-q", str(self.repo), cwd=self.root)
        self.git("commit", "-qm", "base", "--allow-empty")
        self.session = self.repo / ".aeom/build_session.json"
        self.session.parent.mkdir()
        self.data = dict(active=True, session_count=1, started="2026-01-01")
        self.save()

    def git(self, *args, cwd=None):
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        *args], cwd=cwd or self.repo, check=True)

    def save(self):
        self.session.write_text(json.dumps(self.data), encoding="utf-8")

    def check(self, code, *args):
        p = subprocess.run([sys.executable, str(SCRIPT), "--project", str(self.repo), *args],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, code, p.stderr + p.stdout)
        return json.loads(p.stdout)

    def test_states_and_no_writes(self):
        original = self.session.read_bytes()
        token = self.check(0)["context"]
        self.check(0, "--expect", token)
        self.assertEqual(self.session.read_bytes(), original)
        self.assertEqual(list(self.session.parent.iterdir()), [self.session])
        self.data.update(active=False, paused={"for": "ESC-1"})
        self.save()
        self.assertEqual(self.check(2)["state"], "paused")
        self.data.pop("paused")
        self.data["ended"] = "now"
        self.save()
        self.assertEqual(self.check(2)["state"], "ended")
        for invalid in ("{", "null", '{"active":"yes"}', '{"active":true}'):
            self.session.write_text(invalid, encoding="utf-8")
            self.assertEqual(self.check(2)["state"], "unknown")
        self.session.rename(self.session.with_suffix(".missing"))
        self.check(2)

    def test_context(self):
        token = self.check(0)["context"]
        self.git("checkout", "-qb", "new-branch")
        self.check(3, "--expect", token)
        token = self.check(0)["context"]
        self.session.with_name("build_owner.json").write_text('{"session_id":"private"}', encoding="utf-8")
        self.assertNotIn("private", str(self.check(3, "--expect", token)))
        self.data["delegated"] = {"sprint": "one"}
        self.save()
        self.check(4)

    def test_linked_only(self):
        other = self.root / "linked"
        self.git("worktree", "add", "-qb", "linked", str(other))
        self.check(0, "--checkout", str(other))
        foreign = self.root / "foreign"
        self.git("init", "-q", str(foreign))
        self.check(2, "--checkout", str(foreign))


if __name__ == "__main__":
    unittest.main()
