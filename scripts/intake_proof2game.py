#!/usr/bin/env python3
"""Read a Proof2Game v0.12.1 verified task and identify its sealed target statements."""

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


def inspect_script(parser, script):
    if hashlib.sha256(parser.read_bytes()).hexdigest() != PARSER_SHA256:
        raise ValueError("Use the pinned official Proof2Game v0.12.1 manuscript.py for this adapter")
    run = subprocess.run(
        [sys.executable, "-I", str(parser.resolve()), "inspect", str(script)],
        capture_output=True, text=True,
    )
    if run.returncode:
        raise ValueError(f"Upstream could not inspect the sealed assembly: {run.stderr.strip()}")
    return json.loads(run.stdout)


def intake(task, parser):
    task = task.resolve(strict=True)
    if (task / "state.pending.json").exists():
        raise ValueError("Finish the interrupted Proof2Game transaction before importing this snapshot")
    state = read_object(task_file(task, "state.json"))
    verification = state.get("verification") or {}
    if verification.get("outcome") != "verified":
        raise ValueError("The current Proof2Game ledger has no successful verification")
    if (state.get("delivery") or {}).get("pending_theorem_review"):
        raise ValueError("The approval is awaiting supplemental theorem review")
    approval_path = task_file(task, verification["approval_path"])
    approval = read_object(approval_path)
    if approval != verification.get("approval") or "revoked" in approval:
        raise ValueError("The on-disk approval differs from the current verification or was revoked")
    required = {"math_review": "pass", "route_review": "pass", "proof_obligations": "closed"}
    if any(approval.get(key) != value for key, value in required.items()):
        raise ValueError("The approval does not record completed mathematical and route reviews")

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

    target_ids = approval.get("targets")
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
    return {"script": str(sealed_main), "approval": str(approval_path),
            "snapshot_digest": digest, "targets": targets}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--task", required=True, type=Path, help="Proof2Game target-version directory")
    cli.add_argument("--parser", required=True, type=Path, help="Official v0.12.1 manuscript.py")
    args = cli.parse_args()
    try:
        report = intake(args.task, args.parser)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        cli.exit(1, f"Intake failed: {exc}\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
