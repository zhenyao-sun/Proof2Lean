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

    def test_resume_requires_expiry_report_and_fresh_authorization(self):
        end = self.t + p.PERIOD
        self.assertEqual(self.cmd(end - dt.timedelta(seconds=1), "guard")["remaining_seconds"], 1)
        with self.assertRaises(p.ProjectError):
            self.cmd(end, "guard")
        with self.assertRaises(p.ProjectError):
            self.cmd(end, "resume", "--authorization", "message-2")
        self.cmd(end, "report", "--percent", "35", "--summary", "Main reduction formalized.")
        with self.assertRaises(p.ProjectError):
            self.cmd(end, "resume", "--authorization", "message-1")
        second = self.cmd(end + dt.timedelta(days=2), "resume", "--authorization", "message-2")
        self.assertEqual(second["cycle"], 2)
        self.assertEqual(second["remaining_seconds"], 7 * 3600)
        report = self.cmd(dt.datetime.fromisoformat(second["deadline"]), "report",
                          "--percent", "22", "--summary", "Remaining construction cost revised.")
        self.assertEqual(report["report"]["delta_percentage_points"], -13)

    def test_stall_persists_until_explicit_resume_and_target_edits_preserve_lease(self):
        self.cmd(self.t, "stall", "--reason", "No proof for the extension step.")
        later = self.t + dt.timedelta(days=7)
        self.assertEqual(self.cmd(later, "status")["status"], "stalled")
        changed = self.cmd(later, "targets", "--target", "new", "--decision", "message-2")
        self.assertEqual(changed["status"], "stalled")
        self.assertEqual(changed["target_revision"], 2)
        self.assertEqual(changed["deadline"], p.timestamp(self.t + p.PERIOD))
        self.assertEqual(self.cmd(later, "resume", "--authorization", "message-3")["targets"], ["new"])

    def test_owner_pause_preserves_deadline_scope_and_requires_report_and_fresh_renewal(self):
        at = self.t + dt.timedelta(minutes=30)
        with self.assertRaises(SystemExit):
            self.cmd(at, "pause", "--reason", "Short pilot")
        paused = self.cmd(at, "pause", "--decision", "pause-message", "--reason", "Short pilot")
        self.assertEqual(paused["status"], "paused")
        self.assertEqual(paused["pause"]["decision"], "pause-message")
        self.assertEqual(paused["pause"]["reason"], "Short pilot")
        self.assertEqual(paused["deadline"], p.timestamp(self.t + p.PERIOD))
        self.assertEqual(paused["targets"], ["main"])
        self.assertEqual(paused["remaining_seconds"], 0)
        with self.assertRaises(p.ProjectError):
            self.cmd(at, "guard")
        with self.assertRaises(p.ProjectError):
            self.cmd(at, "resume", "--authorization", "new-request")
        self.cmd(at, "report", "--percent", "3", "--summary", "Saved a checked foundation.")
        for old in ("message-1", "pause-message"):
            with self.assertRaises(p.ProjectError):
                self.cmd(at, "resume", "--authorization", old)
        resumed = self.cmd(at, "resume", "--authorization", "new-request")
        self.assertEqual(resumed["cycle"], 2)
        self.assertEqual(resumed["remaining_seconds"], 7 * 3600)
        self.assertEqual(p.read_state(self.repo)["cycles"][-1]["start_percent"], 3)

    def test_clear_does_not_certify_empty_scope_or_renew_a_lease(self):
        cleared = self.cmd(self.t, "targets", "--clear", "--decision", "user removed all")
        self.assertEqual(cleared["status"], "no_targets")
        with self.assertRaises(p.ProjectError):
            self.cmd(self.t, "complete")
        after = self.t + p.PERIOD
        changed = self.cmd(after, "targets", "--target", "new", "--decision", "new target")
        self.assertEqual(changed["status"], "awaiting_authorization")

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

    def test_real_subprocess_expires_before_marker_is_written(self):
        state = p.read_state(self.repo)
        state["cycles"][-1]["deadline"] = p.timestamp(p.now() + dt.timedelta(seconds=0.25))
        p.write_state(self.repo, state)
        marker = self.repo / "late"
        code = "from pathlib import Path; import time; time.sleep(4); Path('late').touch()"
        started = time.monotonic()
        result = subprocess.run([sys.executable, str(SCRIPTS / "project.py"), "--project",
                                 str(self.repo), "run", "--", sys.executable, "-c", code],
                                capture_output=True, timeout=8)
        self.assertNotEqual(result.returncode, 0)
        self.assertLess(time.monotonic() - started, 3.9)
        self.assertFalse(marker.exists())


if __name__ == "__main__":
    unittest.main()
