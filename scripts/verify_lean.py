#!/usr/bin/env python3
"""Build a committed project and check its exact named targets using Lean's comparator.

Run the trusted copy from the Proof2Lean tool checkout on a Linux Cloud runner.
The challenge, its dependencies, the corresponding scope and the Lake configuration
must have been reviewed. A positive result concerns those statements at this commit.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit, urlunsplit

import legacy_comparator


STANDARD_AXIOMS = ["propext", "Classical.choice", "Quot.sound"]
TARGET_FILE = ".proof2lean/targets.json"


class VerificationError(Exception):
    pass


def run(args, cwd, *, capture=False, env=None):
    print("+ " + " ".join(str(value) for value in args), file=sys.stderr)
    result = subprocess.run(
        args, cwd=cwd, stdout=subprocess.PIPE if capture else sys.stderr,
        text=True, check=True, env=env,
    )
    return result.stdout.strip() if capture else None


def lean_name(value):
    # Give the adapter named public declarations. Unicode Lean names and primes are fine.
    return isinstance(value, str) and all(
        part and part.replace("'", "_").isidentifier() for part in value.split(".")
    )


def read_targets(snapshot):
    data = (snapshot / TARGET_FILE).read_bytes()
    manifest = json.loads(data)
    if not isinstance(manifest, dict):
        raise VerificationError(f"{TARGET_FILE} must be a JSON object")
    challenge = manifest.get("challenge_module")
    solution = manifest.get("solution_module")
    if not lean_name(challenge) or not lean_name(solution) or challenge == solution:
        raise VerificationError("Give distinct named challenge and solution modules")
    targets = manifest.get("targets")
    if not isinstance(targets, list) or not targets:
        raise VerificationError("The manifest must contain at least one target")
    ids, names = [], []
    for target in targets:
        if not isinstance(target, dict):
            raise VerificationError("Each target must be an object")
        key, name = target.get("id"), target.get("declaration")
        if not isinstance(key, str) or not key.strip() or not lean_name(name):
            raise VerificationError("Each target needs a nonempty id and a Lean declaration name")
        if key in ids or name in names:
            raise VerificationError("Duplicate target id or declaration")
        ids.append(key)
        names.append(name)
    config = {"challenge_module": challenge, "solution_module": solution,
              "theorem_names": names, "permitted_axioms": STANDARD_AXIOMS}
    return config, list(zip(ids, names)), hashlib.sha256(data).hexdigest()


def clean_checkout(project, snapshot, commit, *, legacy=False):
    # Read-only borrowing of objects avoids duplicating the project's history. Checkout
    # only committed inputs, including any pinned submodules; ignore editor/build caches.
    git = ["git", "-c", "core.hooksPath=/dev/null"]
    env = legacy_comparator.git_environment(snapshot.parent / "git-home") if legacy else None
    run([*git, "clone", "--quiet", "--local", "--shared", "--no-checkout",
         "--", str(project), str(snapshot)], project, env=env)
    run([*git, "checkout", "--quiet", "--detach", commit], snapshot, env=env)
    if (snapshot / ".gitmodules").is_file():
        if legacy:
            raise VerificationError("Legacy verification does not support Git submodules")
        origin = subprocess.run(["git", "remote", "get-url", "origin"], cwd=project,
                                capture_output=True, text=True)
        if origin.returncode == 0:
            remote = origin.stdout.strip()
            url = urlsplit(remote)
            if url.scheme in {"http", "https"}:
                remote = urlunsplit((url.scheme, url.netloc.rsplit("@", 1)[-1],
                                     url.path, "", ""))
            # Relative submodule URLs need the project origin rather than this
            # local clone's path. Keep authentication data out of the audit log.
            subprocess.run([*git, "remote", "set-url", "origin", remote], cwd=snapshot, check=True)
        run([*git, "submodule", "update", "--init", "--recursive"], snapshot)
    if os.path.lexists(snapshot / ".lake"):
        raise VerificationError("Remove committed .lake cache files from the project")
    if not (snapshot / "lake-manifest.json").is_file():
        raise VerificationError("Commit the lake-manifest.json produced by Lake")
    if any(snapshot.rglob("*.olean")):
        raise VerificationError("The source checkout contains precompiled .olean inputs")


def toolchain(snapshot):
    pin = (snapshot / "lean-toolchain").read_text().strip()
    version = re.fullmatch(r"leanprover/lean4:v(4\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?)", pin)
    if not version:
        raise VerificationError("Pin an official numbered Lean 4 release in lean-toolchain")
    prefix = Path(run(["lean", "--print-prefix"], snapshot, capture=True)).resolve()
    lake = prefix / "bin/lake"
    reported = run([str(lake), "--version"], snapshot, capture=True)
    if f"(Lean version {version[1]})" not in reported:
        raise VerificationError(f"Toolchain mismatch: expected {pin}, received {reported}")
    return prefix, lake, pin


def build_deliverable(snapshot, prefix, lake, external_isolation):
    # The comparator built both named modules from a clean checkout. Also exercise all
    # of the delivered project's default build targets using the same pinned packages.
    if external_isolation:
        run([str(lake), "build"], snapshot)
        return
    bwrap = shutil.which("bwrap")
    if not bwrap:
        raise VerificationError("bubblewrap is required for Linux sandbox mode")
    cmd = [bwrap, "--ro-bind", "/", "/", "--tmpfs", "/home", "--tmpfs", "/root",
           "--tmpfs", "/tmp", "--tmpfs", "/run", "--dev", "/dev", "--proc", "/proc",
           "--ro-bind", str(prefix), str(prefix), "--ro-bind", str(snapshot), str(snapshot),
           "--bind", str(snapshot / ".lake"), str(snapshot / ".lake"),
           "--clearenv", "--setenv", "PATH", f"{prefix}/bin:/usr/bin:/bin",
           "--setenv", "HOME", "/tmp", "--chdir", str(snapshot), "--unshare-all",
           "--die-with-parent", "--new-session", "--", str(lake), "build"]
    run(cmd, snapshot)


def verify(project, external_isolation=False, scratch=None):
    project = project.resolve()
    if project != Path(run(["git", "rev-parse", "--show-toplevel"], project,
                           capture=True)).resolve():
        raise VerificationError("Pass the project repository root")
    commit = run(["git", "rev-parse", "--verify", "HEAD^{commit}"], project, capture=True)
    legacy = run(["git", "show", f"{commit}:lean-toolchain"], project,
                 capture=True) == legacy_comparator.TOOLCHAIN
    if legacy and external_isolation:
        raise VerificationError("Legacy verification requires its own Docker isolation")
    with tempfile.TemporaryDirectory(prefix="proof2lean-check-", dir=scratch or project.parent) as tmp:
        directory = Path(tmp).resolve() if legacy else Path(tmp)
        snapshot = directory / "source"
        clean_checkout(project, snapshot, commit, legacy=legacy)
        if legacy:
            for relative in ("lean-toolchain", "lake-manifest.json", TARGET_FILE):
                path = snapshot / relative
                if path.resolve() != path:
                    raise VerificationError("Legacy verification inputs must be regular files in the commit")
        config, targets, digest = read_targets(snapshot)
        prefix, lake, pin = toolchain(snapshot)
        config_path = directory / "comparator.json"
        if legacy:
            if prefix.is_relative_to(project) or prefix.is_relative_to(snapshot):
                raise VerificationError("Legacy verification requires a toolchain outside the project")
            config_path.write_text(json.dumps({**config, "enable_nanoda": False}), encoding="utf-8")
            legacy_comparator.verify_legacy(snapshot, prefix, lake, config_path, run)
        else:
            config_path.write_text(json.dumps(config), encoding="utf-8")
            command = [str(lake), "comparator", f"--config={config_path}"]
            if external_isolation:
                command.append("--inadvisably-no-sandbox")
            run(command, snapshot)
            build_deliverable(snapshot, prefix, lake, external_isolation)
    evidence = {
        "schema": "proof2lean.verification.v1", "commit": commit,
        "targets": [{"id": key, "declaration": name, "verified": True} for key, name in targets],
        "target_manifest_sha256": digest, "toolchain": pin,
        "isolation": "external" if external_isolation else "lake-bwrap",
        "permitted_axioms": STANDARD_AXIOMS,
    }
    if legacy:
        evidence.update(isolation=legacy_comparator.ISOLATION,
                        comparator_revision=legacy_comparator.REVISION)
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="private project repository root")
    parser.add_argument("--scratch", type=Path, help="directory with room for a clean build")
    parser.add_argument("--external-isolation", action="store_true", help=(
        "only for trusted build inputs inside a separately isolated, disposable runner "
        "without credentials; disables Lake's inner sandbox"))
    args = parser.parse_args()
    try:
        result = verify(args.project, args.external_isolation, args.scratch)
    except (VerificationError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Proof2Lean did not verify this project: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
