"""Synthetic interoperability fixtures for the Proof2Game reader. No mathematical review is implied."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import intake_proof2game as intake
import project


class Proof2GameIntakeTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.task = Path(work.name)
        self.sealed = self.task / "deliveries" / "verified" / "example"
        self.sealed.mkdir(parents=True)
        self.main = self.sealed / "main.tex"
        self.main.write_text(r"""\begin{document}
\section{Main Results}
\MScomponent{claim}{statement}{claim.tex}{claim-proof}{Theorem}{Reflexivity}
\section{Detailed Proofs}
\MSnode{claim}{0}
\MScomponent{claim-proof}{proof}{proof.tex}{claim}{}{}
\MSendnode
\end{document}
""", encoding="utf-8")
        (self.sealed / "claim.tex").write_text(r"For every natural number \(n\), \(n=n\).")
        (self.sealed / "proof.tex").write_text("Equality is reflexive.")
        self.parser = Path(os.environ.get("PROOF2GAME_TEST_PARSER", "unused"))
        self.inspection = {
            "snapshot_digest": "1" * 64, "targets": ["claim", "dependency"],
            "components": [{"id": "claim", "path": "claim.tex"}],
            "cone": ["claim", "claim-proof"], "open_obligations": [],
        }
        self.seal(self.inspection)

    def seal(self, inspection):
        self.approval = {
            "math_review": "pass", "route_review": "pass", "proof_obligations": "closed",
            "snapshot_digest": inspection["snapshot_digest"], "components": inspection["cone"],
            "targets": ["claim"],
        }
        self.state = {
            "scope": {"targets": [{"id": "claim", "number": "1", "statement": "Reflexivity"}]},
            "verification": {
                "outcome": "verified", "approval": self.approval.copy(),
                "snapshot_digest": inspection["snapshot_digest"],
                "approval_path": str((self.sealed / "approval.json").relative_to(self.task)),
            },
        }
        self.save()

    def save(self):
        (self.sealed / "approval.json").write_text(json.dumps(self.approval))
        (self.task / "state.json").write_text(json.dumps(self.state))

    def import_fixture(self):
        with patch.object(intake, "inspect_script", return_value=self.inspection):
            return intake.intake(self.task, self.parser)

    def test_only_the_confirmed_target_is_returned(self):
        record = self.import_fixture()
        self.assertEqual(record["script"], str(self.main))
        self.assertEqual(record["targets"], [
            {"id": "claim", "component": "claim.tex", "number": "1", "statement": "Reflexivity"},
        ])

    def test_invalidated_approval_is_rejected(self):
        self.approval["math_review"] = "invalidated"
        self.save()
        with self.assertRaisesRegex(ValueError, "differs"):
            self.import_fixture()

    def test_scope_mismatch_cannot_silently_drop_a_target(self):
        self.state["scope"]["targets"].append({"id": "another", "number": "2", "statement": "A result"})
        self.save()
        with self.assertRaisesRegex(ValueError, "target list"):
            self.import_fixture()

    def test_withdrawal_is_not_input(self):
        self.state["verification"] = {"outcome": "withdrawn"}
        self.save()
        with self.assertRaisesRegex(ValueError, "successful verification"):
            self.import_fixture()

    def test_untrusted_parser_is_not_executed(self):
        wrong = self.task / "parser.py"
        wrong.write_text("raise RuntimeError('should never execute')\n")
        with self.assertRaisesRegex(ValueError, "pinned official"):
            intake.inspect_script(wrong, self.main)

    def test_pending_supplement_blocks_acceptance(self):
        self.state["delivery"] = {"pending_theorem_review": True}
        self.save()
        with self.assertRaisesRegex(ValueError, "supplemental"):
            self.import_fixture()

    def test_assembled_digest_is_compared(self):
        self.inspection["snapshot_digest"] = "2" * 64
        with self.assertRaisesRegex(ValueError, "verified snapshot"):
            self.import_fixture()

    def start_project(self, *args):
        repo = self.task / "private-checkout"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        cli = [sys.executable, str(SCRIPTS / "project.py"), "--project", str(repo), *map(str, args)]
        run = subprocess.run(cli, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout)["targets"], ["claim"])
        subprocess.run(["git", "add", "."], cwd=repo, check=True)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "commit", "-qm", "freeze verified input"], cwd=repo, check=True)
        ledger = project.read_state(repo)
        self.assertTrue(project.checkpoint(repo, ledger))
        self.assertNotIn(str(self.task), json.dumps(ledger))
        return repo, ledger

    def test_legacy_bundle_is_stored_privately_and_tampering_is_rejected(self):
        repo, ledger = self.start_project("init", "--input", self.main, "--input-root", self.sealed,
                                          "--review-ref", "upstream message-1", "--target", "claim",
                                          "--authorization", "start request-1")
        component = repo / ledger["input"]["root"] / "claim.tex"
        self.assertEqual(component.read_bytes(), (self.sealed / "claim.tex").read_bytes())
        component.write_text("All natural numbers equal zero.")
        with self.assertRaisesRegex(ValueError, "sealed input bundle changed"):
            project.checkpoint(repo, ledger)

    @unittest.skipUnless(os.environ.get("PROOF2GAME_TEST_PARSER"), "set PROOF2GAME_TEST_PARSER for upstream integration")
    def test_real_intake_starts_project_with_sealed_provenance_and_complete_sources(self):
        self.seal(intake.inspect_script(self.parser, self.main))
        repo, ledger = self.start_project("init-proof2game", "--task", self.task, "--parser", self.parser,
                                          "--authorization", "start request-1")
        self.assertEqual(ledger["input"]["proof2game"]["snapshot_digest"], self.approval["snapshot_digest"])
        self.assertEqual(ledger["input"]["proof2game"]["targets"][0]["component"], "claim.tex")
        self.assertEqual((repo / ledger["input"]["root"] / "proof.tex").read_text(), "Equality is reflexive.")
        self.assertEqual((repo / ledger["input"]["path"]).read_bytes(), self.main.read_bytes())

    @unittest.skipUnless(os.environ.get("PROOF2GAME_TEST_PARSER"), "set PROOF2GAME_TEST_PARSER for upstream integration")
    def test_real_parser_rejects_an_edit_in_a_separate_component(self):
        self.seal(intake.inspect_script(self.parser, self.main))
        self.assertEqual(intake.intake(self.task, self.parser)["targets"][0]["id"], "claim")
        (self.sealed / "claim.tex").write_text("Every natural number equals zero.")
        with self.assertRaisesRegex(ValueError, "verified snapshot"):
            intake.intake(self.task, self.parser)


if __name__ == "__main__":
    unittest.main()
