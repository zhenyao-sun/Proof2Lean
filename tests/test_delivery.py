"""Private project delivery tests using synthetic inputs and a real Lean process."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
from semantics import validate


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        base = Path(work.name)
        self.project = base / "math"
        shutil.copytree(ROOT / "tests/fixtures/lean", self.project)
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Release Test")
        self.git("remote", "add", "origin", "https://github.com/example/private-math.git")
        note = base / "arithmetic.md"
        note.write_text("For all natural n, n + 0 = n, by the base clause of recursion on the second addend.")
        self.cmd("init", "--input", str(note), "--target", "add_zero", "--confirmation", "synthetic-scope-confirmation")
        self.cmd("assess", "--cycle", "1", "--revision", "1", "--attempt", "1", "--established",
                 "--summary", "The base clause directly proves the target for arbitrary n.")
        self.commit("Commit synthetic source and reviewed scope")
        self.reviewed = self.git("rev-parse", "HEAD")
        self.review_path = self.project / ".proof2lean/review.json"
        review = {"reviewed_commit": self.reviewed, "targets": [{
            "id": "add_zero", "declaration": "Demo.add_zero", "source": "Synthetic example 1",
            "preserves_main_contribution": True, "difference": "No material difference."}]}
        self.review_path.write_text(json.dumps(review))
        self.commit("Record semantic review")

    def run_cmd(self, args):
        return subprocess.run(args, check=True, cwd=self.project, capture_output=True, text=True).stdout.strip()

    def git(self, *args):
        return self.run_cmd(["git", *args])

    def cmd(self, *args):
        return self.run_cmd([sys.executable, str(SCRIPTS / "project.py"), *args])

    def commit(self, message):
        self.git("add", ".")
        self.git("commit", "-qm", message)

    def test_review_invalidated_by_changed_source_or_scope(self):
        path = self.project / "Solution.lean"
        path.write_text(path.read_text() + "\n-- another version\n")
        self.commit("Change after review")
        with self.assertRaisesRegex(ValueError, "files changed"):
            validate(self.project, self.git("rev-parse", "HEAD"), ["add_zero"])
        self.git("revert", "--no-edit", "HEAD")
        self.cmd("targets", "--target", "add_zero", "--decision", "revised source reference")
        self.commit("Update scope while retaining a stable ID")
        with self.assertRaisesRegex(ValueError, "scope changed"):
            validate(self.project, self.git("rev-parse", "HEAD"), ["add_zero"])

    @unittest.skipUnless(shutil.which("lean") and shutil.which("lake"), "requires real Lean")
    def test_full_delivery_at_immutable_commit(self):
        verified_head = self.git("rev-parse", "HEAD")
        flags = ["--external-isolation"] if os.getenv("PROOF2LEAN_TEST_EXTERNAL_ISOLATION") == "1" else []
        outcome = json.loads(self.cmd("complete", *flags))
        self.assertEqual(outcome["status"], "complete")
        self.commit("Seal verification result")
        report = self.run_cmd([sys.executable, str(SCRIPTS / "final_report.py"), str(self.project)])
        self.assertIn("https://github.com/example/private-math/tree/" + verified_head, report)
        self.assertIn("Demo.add_zero", report)
        self.assertIn("No material difference.", report)
        self.cmd("targets", "--target", "new-id", "--decision", "new user scope")
        self.commit("Accept a new user target")
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_cmd([sys.executable, str(SCRIPTS / "final_report.py"), str(self.project)])
