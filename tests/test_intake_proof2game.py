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

    def working_snapshot(self, inspection):
        for name in ("main.tex", "claim.tex", "proof.tex"):
            (self.task / name).write_bytes((self.sealed / name).read_bytes())
        self.state.pop("verification")
        self.state.update(revision=17, snapshot=inspection,
                          explored_digest=inspection["snapshot_digest"], safe=inspection["cone"].copy(),
                          route=None)
        self.save()

    def test_pre_route_component_review_passes_without_final_receipt(self):
        self.working_snapshot(self.inspection)
        result = self.import_fixture()
        self.assertEqual(result["review_kind"], "component-review")
        self.assertIsNone(result["approval"])
        self.assertEqual(result["revision"], 17)
        self.assertEqual(result["targets"][0]["id"], "claim")

    def test_pre_route_rejects_incomplete_or_stale_math_review(self):
        self.working_snapshot(self.inspection)
        self.state["safe"].remove("claim-proof")
        self.save()
        with self.assertRaisesRegex(ValueError, "Not all components"):
            self.import_fixture()
        self.state["safe"].append("claim-proof")
        self.state["explored_digest"] = "f" * 64
        self.save()
        with self.assertRaisesRegex(ValueError, "reviewed dependency closure"):
            self.import_fixture()

    def test_pre_route_rejects_open_obligations_and_supplemental_review(self):
        self.working_snapshot(self.inspection)
        self.state["source_results"] = {"claim-proof": [[{"source": "A"}]]}
        self.save()
        with self.assertRaisesRegex(ValueError, "Supplemental"):
            self.import_fixture()
        self.state["external_theorem_results"] = {"claim-proof": []}
        self.inspection["open_obligations"] = ["claim-proof"]
        with self.assertRaisesRegex(ValueError, "obligations"):
            self.import_fixture()

    @unittest.skipUnless(os.environ.get("PROOF2GAME_TEST_PARSER"), "set PROOF2GAME_TEST_PARSER for upstream integration")
    def test_real_component_reviewed_intake_freezes_without_upstream_final_approval(self):
        self.working_snapshot(intake.inspect_script(self.parser, self.main, ["claim"]))
        (self.task / "unrelated-private-note.txt").write_text("not part of the assembly")
        repo, ledger = self.start_project("init-proof2game", "--task", self.task, "--parser", self.parser,
                                          "--target", "claim", "--confirmation", "scope confirmation-1")
        receipt = json.loads((repo / ledger["review"]["path"]).read_text())
        self.assertEqual(receipt["schema"], "proof2lean.component-review-intake.v1")
        self.assertEqual(receipt["upstream_revision"], 17)
        self.assertEqual(receipt["components"], self.state["safe"])
        self.assertNotIn("route_review", receipt)
        self.assertNotIn("verification", self.state)
        self.assertFalse((repo / ledger["input"]["root"] / "unrelated-private-note.txt").exists())
        (self.task / "proof.tex").write_text("Changed after the review.")
        with self.assertRaisesRegex(ValueError, "reviewed dependency closure"):
            intake.intake(self.task, self.parser)

    def start_project(self, *args):
        repo = self.task / "private-checkout"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        cli = [sys.executable, str(SCRIPTS / "project.py"), "--project", str(repo), *map(str, args)]
        run = subprocess.run(cli, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        view = json.loads(run.stdout)
        self.assertEqual(view["targets"], ["claim"])
        self.assertEqual(view["status"], "intake_pending")
        subprocess.run(["git", "add", "."], cwd=repo, check=True)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "commit", "-qm", "freeze verified input"], cwd=repo, check=True)
        ledger = project.read_state(repo)
        self.assertTrue(project.checkpoint(repo, ledger))
        self.assertNotIn(str(self.task), json.dumps(ledger))
        return repo, ledger

    def test_legacy_bundle_is_stored_privately_and_tampering_is_rejected(self):
        repo, ledger = self.start_project("init", "--input", self.main, "--input-root", self.sealed,
                                          "--target", "claim", "--confirmation", "scope confirmation-1")
        self.assertIsNone(ledger["review"])
        component = repo / ledger["input"]["root"] / "claim.tex"
        self.assertEqual(component.read_bytes(), (self.sealed / "claim.tex").read_bytes())
        component.write_text("All natural numbers equal zero.")
        with self.assertRaisesRegex(ValueError, "sealed input bundle changed"):
            project.checkpoint(repo, ledger)

    @unittest.skipUnless(os.environ.get("PROOF2GAME_TEST_PARSER"), "set PROOF2GAME_TEST_PARSER for upstream integration")
    def test_real_intake_starts_project_with_sealed_provenance_and_complete_sources(self):
        self.seal(intake.inspect_script(self.parser, self.main))
        repo, ledger = self.start_project("init-proof2game", "--task", self.task, "--parser", self.parser,
                                          "--target", "claim", "--confirmation", "scope confirmation-1")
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
