import contextlib
import datetime as dt
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import project as p


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.repo = self.base / "checkout"
        self.repo.mkdir()
        self.input = self.base / "main.tex"
        self.review = self.base / "approval.json"
        self.input.write_text("sealed script", encoding="utf-8")
        self.review.write_text("{}", encoding="utf-8")
        self.t = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
        self.cmd(self.t, "init", "--input", self.input, "--review", self.review,
                 "--target", "main", "--authorization", "message-1")

    def cmd(self, at, *args):
        out = io.StringIO()
        with patch.object(p, "now", return_value=at), contextlib.redirect_stdout(out):
            self.assertEqual(p.main(["--project", str(self.repo), *map(str, args)]), 0)
        return json.loads(out.getvalue())

    def test_no_limit_or_periodic_renewal(self):
        far_future = self.t + dt.timedelta(days=365)
        view = self.cmd(far_future, "guard")
        self.assertEqual(view["status"], "running")
        for key in ("deadline", "remaining_seconds"):
            self.assertNotIn(key, view)
        self.assertEqual(view["cycle"], 1)
        with self.assertRaisesRegex(p.ProjectError, "explicit user pause"):
            self.cmd(far_future, "resume", "--authorization", "unnecessary")
        report = self.cmd(far_future, "report", "--percent", "12", "--summary", "Progress on request.")
        self.assertEqual(report["status"], "running")

    def test_blocker_does_not_pause_or_renew(self):
        result = self.cmd(self.t, "blocker", "--reason", "No proof for the extension step.")
        self.assertEqual(result["status"], "running")
        self.assertEqual(result["blocker"]["reason"], "No proof for the extension step.")
        later = self.t + dt.timedelta(days=7)
        self.assertEqual(self.cmd(later, "guard")["cycle"], 1)
        changed = self.cmd(later, "targets", "--target", "new", "--decision", "message-2")
        self.assertEqual(changed["status"], "running")
        self.assertEqual(changed["target_revision"], 2)

    def test_owner_pause_and_fresh_resume_without_mandatory_reporting(self):
        at = self.t + dt.timedelta(minutes=30)
        with self.assertRaises(SystemExit):
            self.cmd(at, "pause", "--reason", "Short pilot")
        paused = self.cmd(at, "pause", "--decision", "pause-message", "--reason", "Short pilot")
        self.assertEqual(paused["status"], "paused")
        self.assertEqual(paused["pause"]["decision"], "pause-message")
        self.assertEqual(paused["targets"], ["main"])
        with self.assertRaises(p.ProjectError):
            self.cmd(at + dt.timedelta(days=100), "guard")
        for old in ("message-1", "pause-message"):
            with self.assertRaises(p.ProjectError):
                self.cmd(at, "resume", "--authorization", old)
        resumed = self.cmd(at, "resume", "--authorization", "new-request")
        self.assertEqual(resumed["cycle"], 2)
        self.assertEqual(resumed["status"], "running")

    def test_empty_scope_is_not_completion_and_user_pause_survives_target_edits(self):
        cleared = self.cmd(self.t, "targets", "--clear", "--decision", "user removed all")
        self.assertEqual(cleared["status"], "no_targets")
        with self.assertRaises(p.ProjectError):
            self.cmd(self.t, "complete")
        after = self.t + dt.timedelta(days=10)
        changed = self.cmd(after, "targets", "--target", "new", "--decision", "new target")
        self.assertEqual(changed["status"], "running")
        self.cmd(after, "pause", "--decision", "stop-message", "--reason", "User asks to stop")
        self.cmd(after, "targets", "--clear", "--decision", "change scope")
        changed = self.cmd(after, "targets", "--target", "newer", "--decision", "add another target")
        self.assertEqual(changed["status"], "paused")

    def test_legacy_ledger_is_never_silently_adopted(self):
        state = p.read_state(self.repo)
        state["schema"] = "proof2lean.project.v1"
        p.write_state(self.repo, state)
        with self.assertRaisesRegex(p.ProjectError, "original tool pin"):
            self.cmd(self.t, "guard")

    def test_snapshot_and_validation(self):
        state = p.read_state(self.repo)
        self.input.write_text("changed original", encoding="utf-8")
        self.assertEqual((self.repo / state["input"]["path"]).read_text(), "sealed script")
        self.assertTrue((self.repo / state["review"]["path"]).is_file())
        with self.assertRaises(p.ProjectError):
            self.cmd(self.t, "targets", "--target", "x", "--target", "x", "--decision", "duplicate")

    def test_certification_requires_all_current_targets_for_same_commit(self):
        certified = {"id": "main", "declaration": "Solution.result", "verified": True}
        evidence = {"schema": "proof2lean.verification.v1", "commit": "abc", "targets": [certified]}
        p.check_evidence(evidence, "abc", ["main"])
        for invalid in (dict(evidence, commit="xyz"), dict(evidence, targets=[]),
                        dict(evidence, targets=[dict(certified, verified=False)]),
                        dict(evidence, targets=[certified, certified])):
            with self.subTest(invalid=invalid), self.assertRaises(p.ProjectError):
                p.check_evidence(invalid, "abc", ["main"])

    def test_complete_rejects_failed_semantics_and_preserves_review_on_success(self):
        head = "ab" * 20
        evidence = {"schema": "proof2lean.verification.v1", "commit": head,
                    "targets": [{"id": "main", "declaration": "T", "verified": True}]}

        def verify(_project, _command, output, expected):
            output.write(json.dumps(evidence).encode())
            return 0

        review = types.ModuleType("semantics")
        with patch.object(p, "checkpoint", return_value=head), patch.object(
            p, "run_authorized", side_effect=verify
        ), patch.dict(sys.modules, semantics=review):
            def reject(*_args):
                raise ValueError("changed main conclusion")
            review.validate = reject
            with self.assertRaises(ValueError):
                self.cmd(self.t, "complete")
            self.assertIsNone(p.read_state(self.repo)["verification"])
            review.validate = lambda *_args: [{"id": "main", "differences": "none"}]
            self.assertEqual(self.cmd(self.t, "complete")["status"], "complete")
            self.assertEqual(p.read_state(self.repo)["verification"]["evidence"]["commit"], head)
            changed = self.cmd(self.t, "targets", "--target", "new", "--decision", "message-2")
            self.assertEqual(changed["status"], "running")
            self.assertEqual(len(p.read_state(self.repo)["previous_verifications"]), 1)

    def test_real_subprocess_observes_owner_pause(self):
        command = [sys.executable, str(SCRIPTS / "project.py"), "--project",
                   str(self.repo), "run", "--", sys.executable, "-c",
                   "from pathlib import Path; import time; Path('started').touch(); time.sleep(8); Path('late').touch()"]
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
            try:
                cutoff = time.monotonic() + 5
                while not (self.repo / "started").exists() and time.monotonic() < cutoff:
                    time.sleep(0.02)
                self.assertTrue((self.repo / "started").exists())
                self.cmd(self.t, "pause", "--decision", "stop-now", "--reason", "User request")
                _, err = proc.communicate(timeout=4)
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn(b"(paused)", err)
                self.assertFalse((self.repo / "late").exists())
            finally:
                if proc.poll() is None:
                    proc.terminate()


if __name__ == "__main__":
    unittest.main()
