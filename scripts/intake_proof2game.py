#!/usr/bin/env python3
"""Check optional Idea2Proof (Proof2Game v0.12.1) review evidence and list its upstream targets."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


# SHA-256 of the official manuscript.py at Proof2Game commit e1eef9c6937963a39fbbdc6a9aea8523ff46b121.
# Its inspect command parses the assembly and resources with the Python standard library.
PARSER_SHA256 = "d484e21aaf1246ec9660f0ca48b0fa363f5bdf39f7a0ec0f802bd1afb6d489b8"


def read_object(path):
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return value


def task_file(task, name):
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        raise ValueError("A task-relative path is required")
    path = (task / name).resolve(strict=True)
    if not path.is_relative_to(task) or not path.is_file():
        raise ValueError(f"Expected a regular file inside the Proof2Game task: {name}")
    return path


def parser_command(parser, command, script, *, targets=None, output=None):
    if hashlib.sha256(parser.read_bytes()).hexdigest() != PARSER_SHA256:
        raise ValueError("Use the pinned official Proof2Game v0.12.1 manuscript.py for this adapter")
    args = [sys.executable, "-I", str(parser.resolve()), command, str(script)]
    if output is not None:
        args += ["--output", str(output)]
    if targets:
        if any(not isinstance(target, str) or not target or target.startswith("-") for target in targets):
            raise ValueError("Invalid confirmed target ID")
        args += ["--targets", *targets]
    run = subprocess.run(args, capture_output=True, text=True)
    if run.returncode:
        raise ValueError(f"Upstream could not {command} the assembly: {run.stderr.strip()}")
    return json.loads(run.stdout)


def inspect_script(parser, script, targets=None):
    return parser_command(parser, "inspect", script, targets=targets)


def reviewed_working_snapshot(task, parser, state, output=None):
    if state.get("withdrawal"):
        raise ValueError("A withdrawn Proof2Game task has no current review evidence to import")
    if not isinstance(state.get("revision"), int) or state["revision"] < 0:
        raise ValueError("Expected a recorded upstream ledger revision")
    ids = [row["id"] for row in state["scope"]["targets"]]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("Expected distinct confirmed targets")
    main = task_file(task, "main.tex")
    snap = inspect_script(parser, main, ids)
    recorded = state.get("snapshot") or {}
    digest = snap["snapshot_digest"]
    cone = snap["cone"]
    if (not cone or snap["open_obligations"]
            or recorded.get("open_obligations") != []
            or recorded.get("snapshot_digest") != digest
            or recorded.get("cone") != cone
            or recorded.get("targets") != snap["targets"]
            or state.get("explored_digest") != digest):
        raise ValueError("The exact reviewed dependency closure does not match, or proof obligations remain open")
    safe = state.get("safe")
    if not isinstance(safe, list) or not set(cone) <= set(safe):
        raise ValueError("Not all components in this snapshot have passed mathematical review")
    if state.get("entry") != "refactor":
        external = state.get("external_theorem_results", {})
        source_results = state.get("source_results", {})
        if any(cid not in external and next(iter(source_results.get(cid, [])), []) for cid in cone):
            raise ValueError("Supplemental external theorem review is still pending")
    receipt = {
        "schema": "proof2lean.component-review-intake.v1", "math_review": "pass",
        "proof_obligations": "closed", "working_snapshot_digest": digest,
        "upstream_revision": state["revision"], "components": cone, "targets": ids,
    }
    receipt_path = None
    if output is not None:
        # Ask the pinned parser to copy only the reviewed assembly and rendering resources.
        parser_command(parser, "snapshot", main, targets=ids, output=output)
        sealed = (output / "main.tex").resolve(strict=True)
        filtered = inspect_script(parser, sealed, ids)
        original = {c["id"]: c["digest"] for c in snap["components"] if c["id"] in cone}
        copied = {c["id"]: c["digest"] for c in filtered["components"] if c["id"] in cone}
        if (filtered["cone"] != cone or copied != original or filtered["open_obligations"]
                or (task / "state.pending.json").exists()
                or read_object(task_file(task, "state.json")) != state
                or inspect_script(parser, main, ids)["snapshot_digest"] != digest):
            raise ValueError("Upstream review or reviewed content changed while preparing the snapshot")
        main, snap = sealed, filtered
        receipt_path = output / "proof2lean-component-review.json"
        receipt["snapshot_digest"] = snap["snapshot_digest"]
        with receipt_path.open("x", encoding="utf-8") as stream:
            json.dump(receipt, stream, indent=2)
            stream.write("\n")
    return report(state, snap, ids, main, receipt_path, "component-review",
                  working_digest=digest, revision=state["revision"])


def intake(task, parser, output=None):
    task = task.resolve(strict=True)
    if (task / "state.pending.json").exists():
        raise ValueError("Finish the interrupted Proof2Game transaction before importing this snapshot")
    state = read_object(task_file(task, "state.json"))
    verification = state.get("verification") or {}
    if (state.get("delivery") or {}).get("pending_theorem_review"):
        raise ValueError("The approval is awaiting supplemental theorem review")
    if not verification:
        return reviewed_working_snapshot(task, parser, state, output)
    if verification.get("outcome") != "verified":
        raise ValueError("The current Proof2Game ledger has no successful verification and records a non-passing outcome")
    approval_path = task_file(task, verification["approval_path"])
    approval = read_object(approval_path)
    if approval != verification.get("approval") or "revoked" in approval:
        raise ValueError("The on-disk approval differs from the current verification or was revoked")
    required = {"math_review": "pass", "proof_obligations": "closed"}
    if any(approval.get(key) != value for key, value in required.items()):
        raise ValueError("The approval does not record completed mathematical review and closed obligations")

    sealed_main = task_file(task, str((approval_path.parent / "main.tex").relative_to(task)))
    snapshot = inspect_script(parser, sealed_main)
    digest = snapshot["snapshot_digest"]
    if (
        verification.get("snapshot_digest") != digest
        or approval.get("snapshot_digest") != digest
        or approval.get("components") != snapshot["cone"]
        or snapshot["open_obligations"]
    ):
        raise ValueError("The assembled TeX or its dependency closure differs from the verified snapshot")

    return report(state, snapshot, approval.get("targets"), sealed_main, approval_path, "final-approval")


def report(state, snapshot, target_ids, sealed_main, approval_path, kind, **provenance):
    scope = state["scope"]["targets"]
    rows = {row["id"]: row for row in scope}
    if (
        not isinstance(target_ids, list) or not target_ids
        or len(set(target_ids)) != len(target_ids) or len(rows) != len(scope)
        or set(target_ids) != set(rows) or not set(target_ids) <= set(snapshot["targets"])
    ):
        raise ValueError("The confirmed target list does not match the sealed approval")
    components = {entry["id"]: entry for entry in snapshot["components"]}
    targets = []
    for target_id in target_ids:
        row = rows[target_id]
        if not all(isinstance(row[key], str) and row[key].strip() for key in ("id", "number", "statement")):
            raise ValueError("A confirmed target is missing its stable ID, source locator or statement")
        targets.append({"id": target_id, "number": row["number"], "statement": row["statement"],
                        "component": components[target_id]["path"]})
    return {"script": str(sealed_main), "approval": str(approval_path) if approval_path else None,
            "snapshot_digest": snapshot["snapshot_digest"], "targets": targets,
            "review_kind": kind, **provenance}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--task", required=True, type=Path, help="Proof2Game target-version directory")
    cli.add_argument("--parser", required=True, type=Path, help="Official v0.12.1 manuscript.py")
    cli.add_argument("--snapshot-output", type=Path, help="empty output directory for a component-reviewed handoff")
    args = cli.parse_args()
    try:
        result = intake(args.task, args.parser, args.snapshot_output)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        cli.exit(1, f"Upstream evidence check failed: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
