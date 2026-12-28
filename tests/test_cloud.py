import argparse
import contextlib
import datetime as dt
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cloud
import project


class CloudTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "private"
        self.remote = self.base / "upstream.git"
        self.root.mkdir()
        self.git(self.base, "init", "--bare", "--initial-branch=main", str(self.remote))
        self.git(self.root, "init", "--initial-branch=main")
        self.git(self.root, "config", "user.name", "Test")
        self.git(self.root, "config", "user.email", "test@localhost")
        self.git(self.root, "remote", "add", "origin", "https://github.com/test-owner/private-project.git")
        self.task = self.root / "assignment.md"
        self.task.write_text("PRIVATE proof work: classify secret exceptional points.")
        self.env = "env-example"
        project.write_state(self.root, {"schema": project.SCHEMA, "cycles": [
            project.cycle(1, "first user message", project.now(), 0)],
            "scope": [{"targets": ["private-theorem-name"], "decision": "scope confirmed",
                       "intake": [{"outcome": "established"}]}], "verification": None})
        cloud.bind(self.root, self.env)
        self.publish("intake")
        # Keep Git identity checks intact while sending every transport to a local bare repo.
        real_git = cloud.git

        def offline_git(cwd, *args):
            if args[0] in ("ls-remote", "fetch"):
                self.assertIn("origin", args)
                args = [str(self.remote) if arg == "origin" else arg for arg in args]
            return real_git(cwd, *args)
        transport = patch.object(cloud, "git", side_effect=offline_git)
        transport.start()
        self.addCleanup(transport.stop)
        tool = patch.object(cloud, "TOOL", self.root)
        tool.start()
        self.addCleanup(tool.stop)

    def git(self, cwd, *args):
        result = subprocess.run(["git", *args], cwd=cwd, text=True, capture_output=True, check=True)
        return result.stdout.strip()

    def publish(self, msg):
        self.git(self.root, "add", ".")
        self.git(self.root, "commit", "-m", msg)
        self.git(self.root, "push", str(self.remote), "HEAD:refs/heads/main")

    def packet(self):
        return cloud.packet(self.root, "main", self.env, self.task)

    def args(self, task):
        return argparse.Namespace(branch=task["branch"], checkpoint=task["commit"], cycle=task["cycle"],
                                  revision=task["revision"], environment=self.env,
                                  repository_hash=cloud.repo_digest(task["repository"]),
                                  intake_attempt=task["intake_attempt"])

    def old_worker(self, name="worker"):
        worker = self.base / name
        self.git(self.base, "clone", str(self.remote), str(worker))
        self.git(worker, "remote", "set-url", "origin", "git@github.com:Test-Owner/Private-Project.git")
        return worker

    def test_packet_contains_only_assignment_reference_and_actual_binding(self):
        task = self.packet()
        self.assertEqual(task["environment"], self.env)
        self.assertNotIn("deadline", task)
        self.assertIn("docs/codex-contract.md", task["prompt"])
        self.assertIn("Do not launch independent Codex Cloud sessions", task["prompt"])
        self.assertNotIn("secret exceptional points", task["prompt"])
        self.assertNotIn("private-theorem-name", task["prompt"])
        self.assertNotIn(task["repository"], task["prompt"])
        blob = self.git(self.root, "rev-parse", "HEAD:assignment.md")
        self.assertIn(blob, task["prompt"])
        self.assertEqual(cloud.check(self.old_worker(), self.args(task))["status"], "running")
        with self.assertRaisesRegex(ValueError, "binding"):
            cloud.packet(self.root, "main", "env-other", self.task)

    def test_reopened_scope_rejects_stale_queued_task_using_remote_ledger(self):
        task = self.packet()
        worker = self.old_worker()
        state = project.read_state(self.root)
        state["verification"] = {"previous": "audit"}
        project.write_state(self.root, state)
        self.publish("complete")
        with self.assertRaisesRegex(project.ProjectError, "complete"):
            cloud.check(worker, self.args(task))
        project.amend(state, argparse.Namespace(action="targets", target=["replacement"], input=None, input_root=None,
                                                 decision="user target revision"), project.now())
        project.write_state(self.root, state)
        self.publish("changed after completion")
        with self.assertRaisesRegex(project.ProjectError, "intake_pending"):
            cloud.check(worker, self.args(task))

    def test_cloud_assigns_intake_then_allows_lean_only_after_success(self):
        state = project.read_state(self.root)
        scope = state["scope"][0]
        scope["intake"] = [{}]
        project.write_state(self.root, state)
        self.publish("pending mathematical assessment")
        with self.assertRaisesRegex(project.ProjectError, "intake_pending"):
            self.packet()
        task = cloud.packet(self.root, "main", self.env, self.task, intake=True)
        worker = self.old_worker()
        self.assertEqual(cloud.check(worker, self.args(task))["status"], "intake_pending")
        self.assertIn("Attempt to repair gaps", task["prompt"])
        scope["intake"][0]["outcome"] = "waiting"
        project.write_state(self.root, state)
        self.publish("unsuccessful mathematical repair")
        with self.assertRaisesRegex(project.ProjectError, "intake_waiting"):
            cloud.check(worker, self.args(task))
        with self.assertRaisesRegex(project.ProjectError, "intake_waiting"):
            self.packet()
        scope["intake"].append({"decision": "user supplied a repair"})
        project.write_state(self.root, state)
        self.publish("reopened mathematical intake")
        with self.assertRaisesRegex(ValueError, "intake assignment has changed"):
            cloud.check(worker, self.args(task))
        scope["intake"][1]["outcome"] = "established"
        project.write_state(self.root, state)
        self.publish("complete mathematical proofs")
        proof_task = self.packet()
        self.assertEqual(cloud.check(self.old_worker("proof-worker"), self.args(proof_task))["status"], "running")

    def test_explicit_resume_does_not_reenable_an_old_assignment(self):
        task = self.packet()
        worker = self.old_worker()
        state = project.read_state(self.root)
        future = project.now() + dt.timedelta(days=20)
        project.amend(state, argparse.Namespace(action="pause", decision="stop", reason="User request"), future)
        project.amend(state, argparse.Namespace(action="resume", authorization="new decision"), future)
        project.write_state(self.root, state)
        self.publish("resumed by user")
        with patch.object(project, "now", return_value=future), self.assertRaisesRegex(ValueError, "run generation"):
            cloud.check(worker, self.args(task))

    def test_replacement_worker_can_start_from_checkpoint_days_later(self):
        task = self.packet()
        worker = self.old_worker()
        future = project.now() + dt.timedelta(days=30)
        with patch.object(project, "now", return_value=future):
            self.assertEqual(cloud.check(worker, self.args(task))["status"], "running")
            replacement = self.packet()
            self.assertEqual(cloud.check(worker, self.args(replacement))["status"], "running")

    def test_owner_pause_blocks_a_queued_worker_at_the_remote_guard(self):
        task = self.packet()
        worker = self.old_worker()
        state = project.read_state(self.root)
        project.amend(state, argparse.Namespace(action="pause", decision="owner-pause",
                                                 reason="End the pilot early"), project.now())
        project.write_state(self.root, state)
        self.publish("owner pause")
        with self.assertRaisesRegex(project.ProjectError, r"\(paused\)"):
            cloud.check(worker, self.args(task))

    def test_wrong_checkout_and_rebound_environment(self):
        task = self.packet()
        worker = self.old_worker()
        self.git(worker, "remote", "set-url", "origin", "https://github.com/test-owner/elsewhere")
        with self.assertRaisesRegex(ValueError, "wrong repository"):
            cloud.check(worker, self.args(task))
        self.git(worker, "remote", "set-url", "origin", "https://github.com/test-owner/private-project")
        cloud.bind(self.root, "env-new")
        self.publish("replace environment")
        with self.assertRaisesRegex(ValueError, "binding"):
            cloud.check(worker, self.args(task))

    def test_dirty_unpublished_and_external_assignment_rejected(self):
        self.task.write_text("changed")
        with self.assertRaisesRegex(ValueError, "commit"):
            self.packet()
        self.git(self.root, "commit", "-am", "local only")
        with self.assertRaisesRegex(ValueError, "published"):
            self.packet()
        self.git(self.root, "push", str(self.remote), "HEAD:refs/heads/main")
        outsider = self.base / "outside.md"
        outsider.write_text("private")
        with self.assertRaises(ValueError):
            cloud.packet(self.root, "main", self.env, outsider)

    def test_dispatch_requires_armed_supervision_and_uses_verified_env(self):
        args = argparse.Namespace(branch="main", environment=self.env, assignment_file=self.task,
                                  supervision_ref=None)
        with self.assertRaisesRegex(ValueError, "supervision"):
            cloud.dispatch(self.root, args)
        args.supervision_ref = "durable-dot-watch-1"
        native = subprocess.run
        calls = []

        def mocked_run(cmd, *a, **kw):
            if cmd[:3] == ["codex", "cloud", "exec"]:
                calls.append(cmd)
                return subprocess.CompletedProcess(cmd, 0)
            return native(cmd, *a, **kw)
        with patch.object(cloud.subprocess, "run", side_effect=mocked_run), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cloud.dispatch(self.root, args), 0)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][3:7], ["--env", self.env, "--branch", "main"])


if __name__ == "__main__":
    unittest.main()
