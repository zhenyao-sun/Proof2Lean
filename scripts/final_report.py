#!/usr/bin/env python3
"""Render the three requested report items from the verified private project."""

import argparse
import re
import sys
from pathlib import Path

from semantics import LEDGER, REVIEWED_LEDGER_FIELDS, git, read_at, validate


def repository_name(remote):
    match = re.fullmatch(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
                         r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?", remote)
    if not match:
        raise ValueError("expected a GitHub project remote without embedded credentials")
    return match[1]


def markdown_field(value):
    return " ".join(value.splitlines()).replace("|", r"\|")


def render(project):
    head = git(project, "rev-parse", "HEAD")
    ledger = read_at(project, head, LEDGER)
    verified = ledger.get("verification")
    if not verified:
        raise ValueError("commit a completed project before generating its final report")
    evidence = verified["evidence"]
    commit = evidence["commit"]
    git(project, "merge-base", "--is-ancestor", commit, head)
    # Subsequent reporting commits may touch the ledger. Changed mathematics needs fresh verification.
    changed = git(project, "diff", "--name-only", commit, head, "--", ".", f":(exclude){LEDGER}")
    if changed:
        raise ValueError("project files changed since verification")
    scope = ledger["scope"]
    audited = read_at(project, commit, LEDGER)
    if (verified["scope_revision"] != len(scope)
            or any(ledger.get(key) != audited.get(key) for key in REVIEWED_LEDGER_FIELDS)):
        raise ValueError("current research input or targets differ from the verified project")
    rows = validate(project, commit, scope[-1]["targets"])
    checks = {(r["id"], r["declaration"]) for r in evidence["targets"] if r["verified"] is True}
    if checks != {(r["id"], r["declaration"]) for r in rows}:
        raise ValueError("mechanical and semantic verification cover different targets")
    repo = repository_name(git(project, "remote", "get-url", "origin"))
    lines = ["# Lean verification", "", f"[Buildable project](https://github.com/{repo}/tree/{commit})",
             "", "| Target | Unconditional Lean verification | Material mathematical differences |",
             "| --- | --- | --- |"]
    for r in rows:
        label = markdown_field(f'{r["id"]} ({r["source"]})')
        lines.append(f'| {label} | Passed: {markdown_field(r["declaration"])} | {markdown_field(r["difference"])} |')
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    args = parser.parse_args()
    try:
        print(render(args.project.resolve()))
    except (ValueError, KeyError, OSError, TypeError) as exc:
        sys.exit(f"proof2lean: {exc}")
