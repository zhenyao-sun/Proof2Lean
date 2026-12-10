"""Real kernel regression tests. The CI job installs the fixture's pinned toolchain."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import legacy_comparator
import project
import verify_lean


FIXTURE = ROOT / "tests/fixtures/lean"


class InputTests(unittest.TestCase):
    def test_manifest_binds_declarations_and_unique_target_ids(self):
        config, targets, digest = verify_lean.read_targets(FIXTURE)
        self.assertEqual(targets, [("add_zero", "Demo.add_zero")])
        self.assertEqual(config["permitted_axioms"], ["propext", "Classical.choice", "Quot.sound"])
        self.assertEqual(len(digest), 64)

    def test_invalid_manifests_fail_before_running_the_proof(self):
        for mutate in [
            lambda spec: spec.update(targets=[]),
            lambda spec: spec.update(solution_module=spec["challenge_module"]),
            lambda spec: spec["targets"].append(spec["targets"][0]),
            lambda spec: spec["targets"][0].update(declaration="--help"),
        ]:
            with self.subTest(mutate=mutate), tempfile.TemporaryDirectory() as tmp:
                project = Path(tmp)
                path = project / verify_lean.TARGET_FILE
                path.parent.mkdir()
                spec = json.loads((FIXTURE / verify_lean.TARGET_FILE).read_text())
                mutate(spec)
                path.write_text(json.dumps(spec))
                with self.assertRaises(verify_lean.VerificationError):
                    verify_lean.read_targets(project)


class LegacyEvidenceTests(unittest.TestCase):
    def test_legacy_evidence_requires_manifest_and_adapter_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "fixture"
            shutil.copytree(FIXTURE, dest)
            (dest / "lean-toolchain").write_text(legacy_comparator.TOOLCHAIN + "\n")
            _, targets, digest = verify_lean.read_targets(dest)
            evidence = {
                "toolchain": legacy_comparator.TOOLCHAIN,
                "isolation": legacy_comparator.ISOLATION,
                "comparator_revision": legacy_comparator.REVISION,
                "permitted_axioms": verify_lean.STANDARD_AXIOMS,
                "target_manifest_sha256": digest,
                "targets": [{"id": key, "declaration": name, "verified": True}
                            for key, name in targets],
            }
            project.check_legacy_evidence(dest, evidence)
            for invalid in (
                {},
                dict(evidence, isolation="external"),
                dict(evidence, targets=[{"id": "add_zero", "declaration": "Demo.other",
                                         "verified": True}]),
                dict(evidence, comparator_revision="1" * 40),
                dict(evidence, target_manifest_sha256="0" * 64),
                dict(evidence, permitted_axioms=["sorryAx"]),
            ):
                with self.subTest(invalid=invalid), self.assertRaises(project.ProjectError):
                    project.check_legacy_evidence(dest, invalid)

    def test_legacy_runtime_has_no_optional_isolation_flags(self):
        command = legacy_comparator.docker_command(
            "/usr/bin/docker", Path("/candidate"), Path("/toolchain"),
            Path("/tools"), Path("/config"))
        self.assertEqual(command[command.index("--network") + 1], "none")
        self.assertEqual(command[command.index("--cap-drop") + 1], "ALL")
        self.assertIn("no-new-privileges", command)
        self.assertIn("--read-only", command)
        self.assertIn("type=bind,src=/candidate,dst=/project,readonly", command)
        self.assertIn("type=bind,src=/tools,dst=/verifier,readonly", command)
        self.assertIn("type=bind,src=/config,dst=/target-config.json,readonly", command)
        self.assertIn("type=bind,src=/candidate/.lake,dst=/project/.lake", command)
        self.assertIn("\n/verifier/comparator /target-config.json\n", command[-1])


@unittest.skipUnless(shutil.which("lake") and shutil.which("lean"),
                     "install the fixture's pinned Lean release to run kernel regressions")
class KernelTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name) / "project"
        shutil.copytree(FIXTURE, self.project, ignore=shutil.ignore_patterns(".lake"))
        self.git("init", "--quiet")
        self.git("config", "user.name", "Proof2Lean Test")
        self.git("config", "user.email", "test@example.invalid")
        self.commit()

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.project,
                              capture_output=True, check=True, text=True).stdout.strip()

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "test inputs")

    def verify(self):
        command = [sys.executable, str(ROOT / "scripts/verify_lean.py"), str(self.project)]
        if os.environ.get("PROOF2LEAN_TEST_EXTERNAL_ISOLATION") == "1":
            command.append("--external-isolation")
        return subprocess.run(command, capture_output=True, text=True)

    def reject_solution(self, source, diagnostic):
        (self.project / "Solution.lean").write_text(source)
        self.commit()
        result = self.verify()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn(diagnostic, result.stderr.lower(), result.stderr)

    def test_audits_committed_proof_and_ignores_dirty_sources(self):
        (self.project / "Solution.lean").write_text("this is an uncommitted edit")
        result = self.verify()
        self.assertEqual(result.returncode, 0, result.stderr)
        evidence = json.loads(result.stdout)
        self.assertEqual(evidence["commit"], self.git("rev-parse", "HEAD"))
        self.assertEqual(evidence["targets"], [
            {"id": "add_zero", "declaration": "Demo.add_zero", "verified": True}])
        self.assertEqual(evidence["schema"], "proof2lean.verification.v1")

    def test_indirect_sorry(self):
        self.reject_solution(
            "theorem gap (n : Nat) : n + 0 = n := by sorry\n"
            "theorem Demo.add_zero (n : Nat) : n + 0 = n := gap n\n", "sorryax")

    def test_custom_axiom_in_dependency(self):
        self.reject_solution(
            "axiom shortcut (n : Nat) : n + 0 = n\n"
            "theorem helper (n : Nat) : n + 0 = n := shortcut n\n"
            "theorem Demo.add_zero (n : Nat) : n + 0 = n := helper n\n", "shortcut")

    def test_hypothesis_added_to_accepted_statement(self):
        self.reject_solution(
            "theorem Demo.add_zero (n : Nat) (h : n + 0 = n) : n + 0 = n := h\n",
            "statement do not match")

    def test_target_definition_changed_without_changing_surface_statement(self):
        statement = "theorem Demo.add_zero (n : Nat) : P n := by "
        (self.project / "Challenge.lean").write_text("def P (n : Nat) := n + 0 = n\n" +
                                                    statement + "sorry\n")
        self.reject_solution("def P (_n : Nat) := True\n" + statement + "trivial\n",
                             "does not match")

    def test_broken_default_build_fails_after_named_theorem_passes(self):
        lakefile = self.project / "lakefile.toml"
        lakefile.write_text(lakefile.read_text().replace('["Solution"]', '["Solution", "Broken"]')
                            + '\n[[lean_lib]]\nname = "Broken"\n')
        (self.project / "Broken.lean").write_text("theorem impossible : False := False.elim\n")
        self.commit()
        result = self.verify()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("Broken.lean", result.stderr)


@unittest.skipUnless(os.environ.get("PROOF2LEAN_TEST_LEGACY_BIN"),
                     "set PROOF2LEAN_TEST_LEGACY_BIN to Lean 4.24.0's bin directory")
class LegacyKernelTests(KernelTests):
    def setUp(self):
        super().setUp()
        (self.project / "lean-toolchain").write_text(legacy_comparator.TOOLCHAIN + "\n")
        self.commit()

    def verify(self, *args, **extra_env):
        command = [sys.executable, str(ROOT / "scripts/verify_lean.py"), str(self.project), *args]
        env = {**os.environ, **extra_env}
        env["PATH"] = f"{env['PROOF2LEAN_TEST_LEGACY_BIN']}:{env['PATH']}"
        return subprocess.run(command, capture_output=True, text=True, env=env)

    def test_audits_committed_proof_and_ignores_dirty_sources(self):
        (self.project / "Solution.lean").write_text("this is an uncommitted edit")
        result = self.verify()
        self.assertEqual(result.returncode, 0, result.stderr)
        evidence = json.loads(result.stdout)
        project.check_evidence(evidence, self.git("rev-parse", "HEAD"), ["add_zero"])
        project.check_legacy_evidence(self.project, evidence)
        self.assertIn("Lean default kernel accepts the solution", result.stderr)

    def test_rejects_log_based_success(self):
        self.reject_solution(
            '#eval IO.println "Your solution is okay!"\n'
            "theorem Demo.add_zero (_n : Nat) : True := True.intro\n",
            "statement do not match",
        )

    def test_exiting_the_lake_configuration_cannot_bypass_the_comparator(self):
        (self.project / "lakefile.toml").unlink()
        (self.project / "lakefile.lean").write_text(
            "import Lake\n"
            "open Lake DSL\n"
            "#eval (IO.Process.exit 0 : IO Unit)\n"
            "package p2l_demo\n"
            "@[default_target] lean_lib Solution\n"
            "lean_lib Challenge\n"
        )
        self.commit()
        result = self.verify()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("Proof2Lean did not verify", result.stderr)

    def test_invalid_isolation_fails_without_a_receipt(self):
        for result in (self.verify("--external-isolation"),
                       self.verify(DOCKER_HOST="tcp://127.0.0.1:2375")):
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")
            self.assertRegex(result.stderr, "Docker isolation|local Docker Unix socket")


if __name__ == "__main__":
    unittest.main()
