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
        self.establish()

    def establish(self):
        view = self.cmd(self.t, "status")
        return self.cmd(self.t, "assess", "--cycle", view["cycle"], "--revision", view["target_revision"],
                        "--attempt", view["intake"]["attempt"], "--established", "--summary", "Proof checked.")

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
        self.assertEqual(changed["status"], "intake_pending")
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
        self.assertEqual(changed["status"], "intake_pending")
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

    def test_v2_projects_retain_existing_work_but_new_targets_need_intake(self):
        state = p.read_state(self.repo)
        state["schema"] = p.LEGACY_SCHEMA
        del state["scope"][0]["intake"]
        del state["additional_inputs"]
        p.write_state(self.repo, state)
        self.assertEqual(self.cmd(self.t, "guard")["status"], "running")
        changed = self.cmd(self.t, "targets", "--target", "main", "--target", "new", "--decision", "message-2")
        self.assertEqual(changed["status"], "intake_pending")
        upgraded = p.read_state(self.repo)
        self.assertEqual(upgraded["schema"], p.SCHEMA)
        self.assertEqual(upgraded["input"], state["input"])
        self.assertEqual(upgraded["review"], state["review"])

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
            self.assertEqual(changed["status"], "intake_pending")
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


class ResearchIntakeCLITests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "private"
        self.root.mkdir()
        self.note = self.root.parent / "arithmetic.notes"
        self.note.write_text("Claim: 0+n=n for every natural n. Induct on n. Base case is 0=0. Fill successor case.")
        self.init_args = ("init", "--input", self.note, "--target", "addition", "--confirmation", "scope-confirmed")

    def cli(self, *args, error=None):
        result = subprocess.run([sys.executable, str(SCRIPTS / "project.py"), "--project", str(self.root),
                                 *map(str, args)], capture_output=True, text=True)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_note_and_explicit_confirmation_are_required(self):
        self.cli("init", *self.init_args[3:], error="--input")
        self.cli(*self.init_args[:-2], error="--confirmation")
        self.note.write_text("")
        self.cli(*self.init_args, error="nonempty file")
        self.assertFalse((self.root / p.STATE).exists())

    def test_informal_note_with_repaired_gap_opens_lean_without_second_confirmation(self):
        view = self.cli(*self.init_args)
        self.assertEqual(view["status"], "intake_pending")
        self.assertIsNone(p.read_state(self.root)["review"])
        self.cli("guard", error="intake_pending")
        self.cli("run", "--", sys.executable, "-c", "raise RuntimeError()", error="intake_pending")
        result = self.cli("assess", "--cycle", 1, "--revision", 1, "--attempt", 1, "--established",
                          "--summary", "Successor repair: 0+(n+1)=(0+n)+1=n+1 by recursion and induction.")
        self.assertEqual(result["status"], "running")
        self.assertEqual(self.cli("guard")["status"], "running")

    def test_failed_repair_waits_and_stale_assessment_cannot_reopen_work(self):
        self.cli(*self.init_args)
        assess = ("assess", "--cycle", 1, "--revision", 1, "--attempt", 1,
                  "--summary", "The proposed induction lacks the needed recursion rule.")
        view = self.cli(*assess, "--obligation", "Establish the recursion identity in the stated model.")
        self.assertEqual(view["status"], "intake_waiting")
        self.assertEqual(view["intake"]["obligations"], ["Establish the recursion identity in the stated model."])
        self.cli("complete", error="intake_waiting")
        self.cli(*assess, "--established", error="intake_waiting")
        self.cli("resume", "--authorization", "new", error="explicit user pause")
        self.cli("retry-intake", "--decision", "scope-confirmed", error="fresh user decision")
        supplement = self.root.parent / "recursion.md"
        supplement.write_text("Addition recurses on the second argument.")
        retry = self.cli("retry-intake", "--decision", "user-provided-recursion", "--input", supplement)
        self.assertEqual(retry["intake"]["attempt"], 2)
        self.cli(*assess, "--established", error="assignment changed")
        state = p.read_state(self.root)
        self.assertEqual(state["scope"][0]["intake"][0]["outcome"], "waiting")
        self.assertEqual((self.root / state["additional_inputs"][0]["path"]).read_bytes(), supplement.read_bytes())


if __name__ == "__main__":
    unittest.main()
