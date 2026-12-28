"""Read Dot's mathematical review at the exact Git revision being certified."""

import json
import re
import subprocess
from pathlib import Path


REVIEW = ".proof2lean/review.json"
MANIFEST = ".proof2lean/targets.json"
LEDGER = ".proof2lean/project.json"
REVIEWED_LEDGER_FIELDS = ("input", "additional_inputs", "review", "scope")


def git(project, *args):
    result = subprocess.run(["git", *args], cwd=project, text=True, capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.strip() or "Git could not read the requested revision")
    return result.stdout.strip()


def read_at(project, commit, name):
    return json.loads(git(project, "show", f"{commit}:{name}"))


def validate(project: Path, commit: str, target_ids: list[str]) -> list[dict]:
    review = read_at(project, commit, REVIEW)
    baseline = review.get("reviewed_commit")
    if not isinstance(baseline, str) or not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", baseline):
        raise ValueError("semantic review requires the full reviewed commit ID")
    git(project, "merge-base", "--is-ancestor", baseline, commit)
    changed = git(project, "diff", "--name-only", baseline, commit, "--", ".",
                  f":(exclude){REVIEW}", f":(exclude){LEDGER}")
    if changed:
        raise ValueError("project files changed after semantic review: " + changed)
    ledger = read_at(project, commit, LEDGER)
    previous = read_at(project, baseline, LEDGER)
    for key in REVIEWED_LEDGER_FIELDS:
        if ledger.get(key) != previous.get(key):
            raise ValueError("source or target scope changed after semantic review")
    manifest = read_at(project, commit, MANIFEST)
    declarations = {item["id"]: item["declaration"] for item in manifest["targets"]}
    rows = review.get("targets")
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("semantic review requires target entries")
    if sorted(str(row.get("id")) for row in rows) != sorted(target_ids):
        raise ValueError("semantic review must cover exactly the current targets")
    for row in rows:
        if (row.get("preserves_main_contribution") is not True
                or row.get("declaration") != declarations.get(row["id"])
                or not all(isinstance(row.get(key), str) and row[key].strip()
                           for key in ("source", "declaration", "difference"))):
            raise ValueError(f'incomplete or unsuccessful mathematical review for {row["id"]}')
    return rows
