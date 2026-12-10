"""Pinned Lean 4.24 comparator and a Linux container boundary for its builds."""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
from urllib.parse import urlsplit
from urllib.request import urlopen


TOOLCHAIN = "leanprover/lean4:v4.24.0"
REVISION = "97ef939c9fe3f8abf93e4adb654517476da7a66f"
REPOSITORY = "https://github.com/leanprover/comparator"
ISOLATION = "legacy-docker"
IMAGE = ("docker.io/library/buildpack-deps@"
         "sha256:c1074fbc2283024832adb97a9dab3f7717bbbb49e606cd00ccbfcdcb4ca92c8d")
LANDRUN = "https://github.com/Zouuup/landrun/releases/download/v0.2.0/landrun-linux-amd64"
LANDRUN_DIGEST = "2738aa171a83246d98a24ef8afa756512b1f013b6ca7dcc95313276f8d41a8d6"

# Landrun's option parser otherwise consumes lean4export's own '--' separator.
# Container isolation is mandatory even on kernels without Landlock.
LANDRUN_LAUNCHER = """#!/bin/bash
set -eu
args=()
while (( $# )); do
  case "$1" in
    lake|lean4export) exec /verifier/landrun-real "${args[@]}" -- "$@" ;;
  esac
  args+=("$1")
  shift
done
exit 125
"""


def git_environment(home):
    home.mkdir(exist_ok=True)
    env = {
        "PATH": os.defpath, "HOME": str(home), "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0",
    }
    # Hosted runners may require a public outbound proxy. Forward only an
    # unauthenticated transport endpoint to the host-side Git download.
    for name in ("HTTPS_PROXY", "https_proxy"):
        value = os.environ.get(name, "")
        proxy = urlsplit(value)
        if (proxy.scheme in ("http", "https") and proxy.hostname
                and proxy.username is None and proxy.password is None
                and proxy.path in ("", "/") and not proxy.query and not proxy.fragment):
            env[name] = value
    return env


def clone_pin(path, url, revision, env, run):
    path.mkdir(parents=True)
    git = ["git", "-c", "core.hooksPath=/dev/null"]
    run([*git, "init", "--quiet"], path, env=env)
    run([*git, "remote", "add", "origin", url], path, env=env)
    run([*git, "fetch", "--quiet", "--depth=1", "origin", revision], path, env=env)
    run([*git, "checkout", "--quiet", "--detach", revision], path, env=env)
    actual = run([*git, "rev-parse", "HEAD"], path, capture=True, env=env)
    if actual != revision:
        raise ValueError("Pinned Git checkout did not resolve to the requested commit")


def stage_packages(project, env, run):
    manifest = json.loads((project / "lake-manifest.json").read_bytes())
    if not isinstance(manifest, dict) or manifest.get("packagesDir") != ".lake/packages":
        raise ValueError("Legacy verification requires the standard Lake packages directory")
    entries = manifest.get("packages")
    if not isinstance(entries, list):
        raise ValueError("Invalid legacy Lake dependency manifest")
    seen = set()
    for pkg in entries:
        if not isinstance(pkg, dict) or pkg.get("type") != "git":
            raise ValueError("Legacy verification supports pinned HTTPS Git dependencies")
        name, url, rev = (pkg.get(key) for key in ("name", "url", "rev"))
        if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", name)
                or name in seen or not isinstance(rev, str) or not re.fullmatch(r"[a-f0-9]{40}", rev)
                or not isinstance(url, str)):
            raise ValueError("Invalid legacy Lake dependency pin")
        parsed = urlsplit(url)
        if (parsed.scheme != "https" or parsed.hostname != "github.com" or parsed.port is not None
                or not re.fullmatch(r"/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", parsed.path)
                or parsed.username is not None
                or parsed.password is not None or parsed.query or parsed.fragment):
            raise ValueError("Legacy dependencies must use GitHub HTTPS repository URLs without credentials")
        clone_pin(project / ".lake/packages" / name, url, rev, env, run)
        seen.add(name)


def build_tools(work, lake, env, run):
    source = work / "comparator-source"
    clone_pin(source, REPOSITORY, REVISION, env, run)
    if (source / "lean-toolchain").read_text().strip() != TOOLCHAIN:
        raise ValueError("Pinned standalone comparator toolchain mismatch")
    stage_packages(source, env, run)
    run([str(lake), "build", "comparator", "lean4export"], source,
        env={**env, "PATH": f"{lake.parent}:{env['PATH']}"})
    tools = work / "tools"
    tools.mkdir()
    shutil.copy2(source / ".lake/build/bin/comparator", tools / "comparator")
    shutil.copy2(source / ".lake/packages/lean4export/.lake/build/bin/lean4export",
                 tools / "lean4export")
    with urlopen(LANDRUN, timeout=60) as response:
        data = response.read(16 * 1024 * 1024)
    if hashlib.sha256(data).hexdigest() != LANDRUN_DIGEST:
        raise ValueError("Pinned Landrun binary failed its SHA-256 check")
    (tools / "landrun-real").write_bytes(data)
    (tools / "landrun").write_text(LANDRUN_LAUNCHER)
    for name in ("landrun", "landrun-real"):
        (tools / name).chmod(0o755)
    return tools


def docker_command(docker, snapshot, prefix, tools, config_path):
    user = f"{os.getuid()}:{os.getgid()}"
    command = [
        docker, "run", "--rm", "--pull", "never", "--platform", "linux/amd64",
        "--network", "none", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--read-only", "--user", user, "--workdir", "/project", "--tmpfs",
        "/tmp:rw,nosuid,nodev,mode=1777",
    ]
    for name, value in {
        "HOME": "/tmp", "PATH": "/verifier:/lean/bin:/usr/bin:/bin", "LEAN_ABORT_ON_PANIC": "1",
        **dict.fromkeys(("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
                         "http_proxy", "https_proxy", "all_proxy", "no_proxy"), ""),
    }.items():
        command.extend(["--env", f"{name}={value}"])
    for source, destination, readonly in (
        (snapshot, "/project", True), (snapshot / ".lake", "/project/.lake", False),
        (prefix, "/lean", True), (tools, "/verifier", True),
        (config_path, "/target-config.json", True),
    ):
        suffix = ",readonly" if readonly else ""
        command.extend(["--mount", f"type=bind,src={source},dst={destination}{suffix}"])
    # Only the verifier's exit status controls acceptance. Both the comparator and
    # default build run within the same mandatory boundary.
    return command + [
        "--entrypoint", "/bin/bash", IMAGE, "-ec",
        'LEAN_PATH="$(lake env /usr/bin/printenv LEAN_PATH)"\n'
        'test -n "$LEAN_PATH"\n'
        'export LEAN_PATH\n'
        '/verifier/comparator /target-config.json\n'
        'lake build',
    ]


def verify_legacy(snapshot, prefix, lake, config_path, run):
    if platform.system() != "Linux" or platform.machine() != "x86_64" or os.getuid() == 0:
        raise ValueError("Legacy Lean verification requires a non-root Linux x86-64 runner")
    docker = shutil.which("docker", path=f"{os.defpath}:/usr/local/bin")
    if not docker or not os.environ.get("DOCKER_HOST", "unix://").startswith("unix://"):
        raise ValueError("Legacy Lean verification requires a local Docker Unix socket")
    endpoint = run([docker, "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"],
                   snapshot.parent, capture=True)
    if not endpoint.startswith("unix://"):
        raise ValueError("Legacy Lean verification requires a local Docker Unix socket")
    run([docker, "pull", "--platform", "linux/amd64", IMAGE], snapshot.parent)
    env = git_environment(snapshot.parent / "git-home")
    tools = build_tools(snapshot.parent, lake, env, run)
    stage_packages(snapshot, env, run)
    (snapshot / ".lake").mkdir(exist_ok=True)
    run(docker_command(docker, snapshot, prefix, tools, config_path), snapshot.parent)
