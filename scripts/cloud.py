#!/usr/bin/env python3
"""Prepare a Codex work contract, submit from Dot, and verify a worker assignment."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys

from final_report import repository_name
import project as ledger

TOOL = Path(__file__).resolve().parent.parent
BINDING = ".proof2lean/environment.json"
HASH = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")


def git(root, *args):
    result = subprocess.run(["git", *args], cwd=root, text=True, capture_output=True, timeout=40)
    if result.returncode:
        raise ValueError("Git could not verify the project checkpoint: " + " ".join(args[:2]))
    return result.stdout.strip()


def identity(root):
    if Path(git(root, "rev-parse", "--show-toplevel")).resolve() != root:
        raise ValueError("select the project checkout root")
    repo = repository_name(git(root, "remote", "get-url", "origin")).lower()
    if repo == "zhenyao-sun/proof2lean":
        raise ValueError("select the mathematics project repository for this task")
    return repo


def repo_digest(repo):
    return hashlib.sha256(repo.encode()).hexdigest()


def expected_binding(repo, environment):
    if not environment or environment.startswith("-") or any(c.isspace() for c in environment):
        raise ValueError("supply the specific environment ID selected in Dot")
    return {"repository": repo, "environment": environment}


def bind(root, environment):
    # Dot checks the actual repository in the host's environment settings first.
    binding = expected_binding(identity(root), environment)
    ledger.write_bytes(root / BINDING, (json.dumps(binding, indent=2) + "\n").encode())
    return binding


def bound_at(root, commit, repo, environment):
    actual = json.loads(git(root, "show", f"{commit}:{BINDING}"))
    if actual != expected_binding(repo, environment):
        raise ValueError("selected environment differs from the committed project binding")


def packet(root, branch, environment, assignment_file, *, intake=False):
    git(root, "check-ref-format", "--branch", branch)
    repo = identity(root)
    if git(root, "status", "--porcelain"):
        raise ValueError("commit and push project changes before dispatch")
    commit = git(root, "rev-parse", "HEAD")
    remote = git(root, "ls-remote", "--exit-code", "origin", "refs/heads/" + branch)
    if remote.split()[:1] != [commit]:
        raise ValueError("current checkout must match the published project coordination branch")
    bound_at(root, commit, repo, environment)
    # Never send an untracked local assignment, or its private contents, to another environment.
    rel = assignment_file.resolve().relative_to(root).as_posix()
    blob = git(root, "rev-parse", "--verify", f"{commit}:{rel}")
    if git(root, "cat-file", "-t", blob) != "blob" or not git(root, "cat-file", "blob", blob):
        raise ValueError("assignment must be a nonempty tracked text file")
    require_phase = ledger.require_intake if intake else ledger.require_running
    view = require_phase(ledger.read_state(root), ledger.now())
    tool_commit = git(TOOL, "rev-parse", "HEAD")
    if not HASH.fullmatch(tool_commit):
        raise ValueError("use a committed Proof2Lean tool checkout")
    check_args = ["--project", ".", "--branch", branch, "--environment", environment,
                  "--repository-hash", repo_digest(repo), "--checkpoint", commit,
                  "--cycle", str(view["cycle"]), "--revision", str(view["target_revision"])]
    if intake:
        check_args += ["--intake-attempt", str(view["intake"]["attempt"])]
        assignment_rules = ("Assess the confirmed targets for complete, mathematically sound proofs. "
                            "Attempt to repair gaps and return the proofs or remaining obligations to Dot. "
                            "This assignment ends with the intake assessment. Dot controls the transition to Lean.")
    else:
        assignment_rules = "Follow docs/formalization.md for Lean work and verification."
    prompt = f"""Carry out only the assignment delegated by your upstream Dot in this Codex Cloud checkout.
The repository https://github.com/zhenyao-sun/Proof2Lean at revision {tool_commit}
is your work contract with Dot, not a skill to install or run as project manager.
Read its docs/codex-contract.md. From the mathematics project root,
run the pinned tool's scripts/cloud.py check {shlex.join(check_args)}.
Stop on failure. After success, read the assignment with git cat-file blob {blob}.
{assignment_rules}
Recheck the remote assignment before new work, after interruptions, and before
handing off results. Checkpoint privately and return evidence or concrete blockers
to Dot. Do not launch independent Codex Cloud sessions or decide to pause or finish
the project; Dot coordinates those decisions and recovers interrupted assignments.
Honor direct user stop or scope instructions and relay them promptly to Dot."""
    return {"environment": environment, "repository": repo, "branch": branch, "commit": commit,
            "cycle": view["cycle"], "revision": view["target_revision"],
            "intake_attempt": view["intake"]["attempt"] if intake else None,
            "prompt": prompt}


def check(root, args):
    repo = identity(root)
    if repo_digest(repo) != args.repository_hash:
        raise ValueError("task was opened in the wrong repository")
    if not HASH.fullmatch(args.checkpoint):
        raise ValueError("invalid dispatched checkpoint")
    git(root, "check-ref-format", "--branch", args.branch)
    # Isolate the scratch ref from branch checkouts and concurrent unqualified FETCH_HEAD users.
    ref = "refs/proof2lean/guards/" + hashlib.sha256(args.branch.encode()).hexdigest()
    git(root, "fetch", "--no-tags", "--no-write-fetch-head", "origin",
        "+refs/heads/" + args.branch + ":" + ref)
    tip = git(root, "rev-parse", ref)
    git(root, "merge-base", "--is-ancestor", args.checkpoint, tip)
    git(root, "merge-base", "--is-ancestor", args.checkpoint, "HEAD")
    bound_at(root, tip, repo, args.environment)
    state = json.loads(git(root, "show", f"{tip}:{ledger.STATE.as_posix()}"))
    ledger.validate_schema(state)
    attempt = getattr(args, "intake_attempt", None)
    if attempt is not None:
        view = ledger.require_intake(state, ledger.now())
        if ledger.intake_key(view) != (args.cycle, args.revision, attempt):
            raise ValueError("queued mathematical intake assignment has changed")
        return view
    view = ledger.require_running(state, ledger.now())
    if (view["cycle"], view["target_revision"]) != (args.cycle, args.revision):
        raise ValueError("queued task's run generation or target scope has changed")
    return view


def dispatch(root, args):
    if not (args.supervision_ref and args.supervision_ref.strip()):
        raise ValueError("dispatch requires Dot's active follow-up and cancellation supervision reference")
    intake = getattr(args, "intake", False)
    task = packet(root, args.branch, args.environment, args.assignment_file, intake=intake)
    # Only Dot submits; this timeout covers the submission call, not project execution.
    # If it fires, reconcile with the host before retrying.
    state = ledger.read_state(root)
    view = ledger.require_intake(state, ledger.now()) if intake else ledger.require_running(state, ledger.now())
    if (ledger.assignment_key(view) != (task["cycle"], task["revision"])
            or (intake and view["intake"]["attempt"] != task["intake_attempt"])):
        raise ValueError("run generation or target scope changed before submission")
    print(json.dumps({"cycle": task["cycle"],
                      "supervision_ref": args.supervision_ref}), file=sys.stderr)
    return subprocess.run(["codex", "cloud", "exec", "--env", task["environment"],
                           "--branch", task["branch"], task["prompt"]], cwd=root, timeout=120).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("bind", "packet", "dispatch", "check"):
        op = actions.add_parser(action)
        op.add_argument("--project", required=True, type=Path)
        op.add_argument("--environment", required=True, help="ID bound to this project's Cloud environment")
        if action != "bind":
            op.add_argument("--branch", required=True, help="pushed coordination branch")
        if action in ("packet", "dispatch"):
            op.add_argument("--intake", action="store_true", help="assign the pending mathematical intake instead of Lean work")
            op.add_argument("--assignment-file", required=True, type=Path,
                            help="committed assignment in the private project")
        if action == "dispatch":
            op.add_argument("--supervision-ref", required=True,
                            help="Dot host reference for durable follow-up and cancellation")
        if action == "check":
            op.add_argument("--repository-hash", required=True)
            op.add_argument("--checkpoint", required=True)
            op.add_argument("--cycle", required=True, type=int)
            op.add_argument("--revision", required=True, type=int)
            op.add_argument("--intake-attempt", type=int, help="attempt number from a mathematical intake packet")
    args = parser.parse_args()
    root = args.project.resolve()
    if args.action == "dispatch":
        return dispatch(root, args)
    if args.action == "bind":
        result = bind(root, args.environment)
    elif args.action == "check":
        result = check(root, args)
    else:
        result = packet(root, args.branch, args.environment, args.assignment_file, intake=args.intake)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ledger.ProjectError, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
        sys.exit(f"proof2lean: {exc}")
