#!/usr/bin/env python3
"""Dot's private-project ledger and execution guard (POSIX)."""

import argparse
import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile


STATE = Path(".proof2lean/project.json")
SCHEMA = "proof2lean.project.v3"
LEGACY_SCHEMA = "proof2lean.project.v2"


class ProjectError(Exception):
    pass


def now():
    return dt.datetime.now(dt.timezone.utc)


def timestamp(value):
    return value.isoformat(timespec="microseconds")


def nonempty(text):
    if not text or not text.strip():
        raise argparse.ArgumentTypeError("value must be nonempty")
    return text.strip()


def percent(text):
    try:
        value = float(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected a percentage") from exc
    if not math.isfinite(value) or not 0 <= value <= 100:
        raise argparse.ArgumentTypeError("percentage must be between 0 and 100")
    return value


@contextlib.contextmanager
def lock(project):
    # Lock the checkout directory itself, so no lock file can enter Git.
    fd = os.open(project, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def write_bytes(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def read_state(project):
    path = project / STATE
    if not path.is_file():
        raise ProjectError("initialize the project first")
    state = json.loads(path.read_text(encoding="utf-8"))
    validate_schema(state)
    return state


def validate_schema(state):
    if state.get("schema") not in {SCHEMA, LEGACY_SCHEMA}:
        raise ProjectError("unsupported project ledger; keep its original tool pin unless Dot explicitly migrates it")


def write_state(project, state):
    data = json.dumps(state, ensure_ascii=False, indent=2) + "\n"
    write_bytes(project / STATE, data.encode("utf-8"))


def snapshot(project, source):
    data = Path(source).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    path = Path(".proof2lean/input") / digest / Path(source).name
    write_bytes(project / path, data)
    return {"path": path.as_posix(), "sha256": digest}


def target_ids(values):
    if len(set(values)) != len(values):
        raise ProjectError("target IDs must be distinct")
    return list(values)


def cycle(number, authorization, start, baseline):
    return {"number": number, "authorization": authorization,
            "started_at": timestamp(start), "start_percent": baseline,
            "pause": None, "report": None, "blocker": None}


def status(state, at):
    current = state["cycles"][-1]
    scope = state["scope"][-1]
    attempts = scope["intake"] if state["schema"] == SCHEMA else []
    intake = {"attempt": len(attempts), **attempts[-1]} if attempts else None
    if state.get("verification") is not None:
        phase = "complete"
    elif current["pause"] is not None:
        phase = "paused"
    elif not scope["targets"]:
        phase = "no_targets"
    elif state["schema"] == SCHEMA and not intake:
        raise ProjectError("missing mathematical intake for current targets")
    elif intake and "outcome" not in intake:
        phase = "intake_pending"
    elif intake and intake["outcome"] == "waiting":
        phase = "intake_waiting"
    elif intake and intake["outcome"] != "established":
        raise ProjectError("invalid mathematical intake outcome")
    else:
        phase = "running"
    return {"status": phase, "cycle": current["number"],
            "target_revision": len(state["scope"]), "targets": scope["targets"], "intake": intake,
            "pause": current["pause"], "report": current["report"], "blocker": current["blocker"]}


def require_running(state, at):
    view = status(state, at)
    if view["status"] != "running":
        raise ProjectError(f'work is paused or finished ({view["status"]})')
    return view


def require_intake(state, at):
    view = status(state, at)
    if view["status"] != "intake_pending":
        raise ProjectError(f'mathematical intake is not pending ({view["status"]})')
    return view


def research_sources(project, args):
    paths = args.input or []
    if any(not path.is_file() or not path.stat().st_size for path in paths):
        raise ProjectError("Each research note must be a nonempty file")
    if args.input_root:
        import input_snapshot
        if len(paths) != 1:
            raise ProjectError("Supply one entry file for --input-root; include all its research notes in the directory")
        return [input_snapshot.freeze(project, args.input_root, paths[0])]
    return [snapshot(project, path) for path in paths]


def init(project, args, at):
    if (project / STATE).exists():
        raise ProjectError("project already initialized")
    if args.action == "init-proof2game":
        import intake_proof2game
        with tempfile.TemporaryDirectory(prefix="proof2lean-reviewed-") as tmp:
            upstream = intake_proof2game.intake(args.task, args.parser, Path(tmp) / "snapshot")
            if not set(args.target) <= {row["id"] for row in upstream["targets"]}:
                raise ProjectError("Confirmed target IDs must appear in the reviewed handoff; use init for other notes or targets")
            args.input = [Path(upstream["script"])]
            args.input_root = args.input[0].parent
            args.review = Path(upstream["approval"])
            return initialize(project, args, at, upstream)
    return initialize(project, args, at)


def initialize(project, args, at, upstream=None):
    ids = target_ids(args.target)
    source, *additional = research_sources(project, args)
    if upstream:
        import intake_proof2game
        # Bind the content actually copied even if the source changed during intake.
        copied = intake_proof2game.inspect_script(args.parser, project / source["path"])
        copied_approval = json.loads((project / source["root"] / args.review.name).read_text())
        current = intake_proof2game.intake(args.task, args.parser)
        if upstream["review_kind"] == "component-review":
            unchanged = all(current.get(key) == upstream[key]
                            for key in ("review_kind", "working_digest", "revision", "targets"))
            unchanged = unchanged and copied_approval.get("snapshot_digest") == upstream["snapshot_digest"]
        else:
            unchanged = current == upstream
        if (copied["snapshot_digest"] != upstream["snapshot_digest"] or not unchanged
                or copied_approval != json.loads(args.review.read_text())):
            raise ProjectError("Upstream approval or script changed during import")
        source["proof2game"] = {key: upstream[key] for key in
                                ("snapshot_digest", "targets", "review_kind", "working_digest", "revision")
                                if key in upstream}
        args.review = project / source["root"] / args.review.name
    if args.review:
        review = snapshot(project, args.review)
    elif args.review_ref:
        review = {"reference": args.review_ref}
    else:
        review = None
    return {"schema": SCHEMA, "input": source, "additional_inputs": additional, "review": review,
            "scope": [{"at": timestamp(at), "decision": args.authorization, "targets": ids, "intake": [{}]}],
            "cycles": [cycle(1, args.authorization, at, 0)], "verification": None}


def amend(state, args, at, project=None):
    view = status(state, at)
    current = state["cycles"][-1]
    if args.action == "targets":
        ids = target_ids(args.target or [])
        extra = research_sources(project, args)
        previous = state["scope"][-1]
        if not ids:
            intake = []
        elif set(ids) <= set(previous["targets"]) and not extra:
            intake = [attempt.copy() for attempt in previous.get("intake", [])]
            if not intake:
                intake = [{"outcome": "established", "summary": "Carried from the existing project"}]
            if set(ids) != set(previous["targets"]) and intake[-1].get("outcome") != "established":
                intake = [{}]
        else:
            intake = [{}]
        state.setdefault("additional_inputs", []).extend(extra)
        state["schema"] = SCHEMA
        state["scope"].append({"at": timestamp(at), "decision": args.decision, "targets": ids, "intake": intake})
        if state["verification"]:
            state.setdefault("previous_verifications", []).append(state["verification"])
            state["verification"] = None
        return
    if args.action == "assess":
        require_intake(state, at)
        if intake_key(view) != (args.cycle, args.revision, args.attempt):
            raise ProjectError("mathematical intake assignment changed before recording the assessment")
        state["scope"][-1]["intake"][-1].update(
            at=timestamp(at), outcome="established" if args.established else "waiting",
            summary=args.summary, obligations=args.obligation or [])
        return
    if args.action == "retry-intake":
        if view["status"] != "intake_waiting":
            raise ProjectError("retry requires mathematical intake waiting for a user decision")
        attempts = state["scope"][-1]["intake"]
        if args.decision in {state["scope"][-1]["decision"], *(item.get("decision") for item in attempts)}:
            raise ProjectError("retry requires a fresh user decision reference")
        state.setdefault("additional_inputs", []).extend(research_sources(project, args))
        attempts.append({"decision": args.decision})
        return
    if args.action == "blocker":
        require_running(state, at)
        current["blocker"] = {"at": timestamp(at), "reason": args.reason,
                              "target_revision": view["target_revision"]}
        return
    if args.action == "pause":
        if view["status"] not in {"running", "no_targets", "intake_pending", "intake_waiting"}:
            raise ProjectError("pause requires an active project")
        current["pause"] = {"kind": "paused", "at": timestamp(at),
                            "decision": args.decision, "reason": args.reason}
        return
    if args.action == "report":
        current["report"] = {"at": timestamp(at), "start_percent": current["start_percent"],
                             "end_percent": args.percent,
                             "delta_percentage_points": round(args.percent - current["start_percent"], 6),
                             "summary": args.summary}
        return
    if view["status"] != "paused":
        raise ProjectError("resume requires an explicit user pause")
    previous_decisions = {item["authorization"] for item in state["cycles"]}
    previous_decisions.update(
        item["pause"]["decision"] for item in state["cycles"]
        if item["pause"] and item["pause"]["kind"] == "paused"
    )
    if args.authorization in previous_decisions:
        raise ProjectError("resuming an explicit user pause requires a fresh user authorization reference")
    baseline = current["report"]["end_percent"] if current["report"] else current["start_percent"]
    state["cycles"].append(cycle(current["number"] + 1, args.authorization, at, baseline))


def assignment_key(view):
    return view["cycle"], view["target_revision"]


def intake_key(view):
    return (*assignment_key(view), view["intake"]["attempt"])


def run_authorized(project, command, output=None, expected=None):
    initial = require_running(read_state(project), now())
    if expected is not None and assignment_key(initial) != expected:
        raise ProjectError("run generation or target scope changed before launch")
    with subprocess.Popen(command, cwd=project, start_new_session=True, stdout=output) as proc:
        try:
            while True:
                current = require_running(read_state(project), now())
                if assignment_key(current) != assignment_key(initial):
                    raise ProjectError("run generation or target scope changed while command was running")
                try:
                    rc = proc.wait(timeout=1)
                    current = require_running(read_state(project), now())
                    if assignment_key(current) != assignment_key(initial):
                        raise ProjectError("run generation or target scope changed while command was running")
                    return rc
                except subprocess.TimeoutExpired:
                    pass
        finally:
            # Also stop ordinary descendants when their command exits or authorization changes.
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)


def git(project, *args):
    result = subprocess.run(["git", *args], cwd=project, text=True, capture_output=True)
    if result.returncode:
        raise ProjectError(result.stderr.strip() or "Git checkpoint check failed")
    return result.stdout.strip()


def checkpoint(project, state):
    if Path(git(project, "rev-parse", "--show-toplevel")).resolve() != project:
        raise ProjectError("project directory must be the Git repository root")
    for source in [state["input"], *state.get("additional_inputs", []), state.get("review")]:
        if not source or "path" not in source:
            continue
        if "tree_sha256" in source:
            import input_snapshot
            input_snapshot.check(project, source)
        digest = hashlib.sha256((project / source["path"]).read_bytes()).hexdigest()
        if digest != source["sha256"]:
            raise ProjectError("sealed input or review document changed")
        git(project, "ls-files", "--error-unmatch", "--", source["path"])
    git(project, "ls-files", "--error-unmatch", "--", str(STATE))
    if git(project, "status", "--porcelain", "--untracked-files=normal"):
        raise ProjectError("commit project work before final verification")
    return git(project, "rev-parse", "HEAD")


def check_evidence(evidence, head, ids):
    if not isinstance(evidence, dict) or evidence.get("schema") != "proof2lean.verification.v1":
        raise ProjectError("unexpected verifier evidence")
    if evidence.get("commit") != head:
        raise ProjectError("verification evidence is for a different commit")
    rows = evidence.get("targets")
    if not isinstance(rows, list) or not all(
        isinstance(row, dict) and isinstance(row.get("id"), str)
        and row.get("verified") is True and row.get("declaration") for row in rows
    ):
        raise ProjectError("verifier did not certify each declaration")
    if sorted(row["id"] for row in rows) != sorted(ids):
        raise ProjectError("verified targets differ from the current user scope")


def complete(project, external_isolation=False):
    with lock(project):
        state = read_state(project)
        start = require_running(state, now())
        head = checkpoint(project, state)
    verifier = Path(__file__).with_name("verify_lean.py").resolve()
    with tempfile.TemporaryFile() as out:
        command = [sys.executable, str(verifier), str(project)]
        if external_isolation:
            command.append("--external-isolation")
        rc = run_authorized(project, command,
                            output=out, expected=assignment_key(start))
        if rc:
            raise ProjectError(f"independent Lean verifier exited with status {rc}")
        out.seek(0)
        evidence = json.load(out)
    with lock(project):
        state = read_state(project)
        current = require_running(state, now())
        if assignment_key(current) != assignment_key(start) or checkpoint(project, state) != head:
            raise ProjectError("project changed during verification")
        check_evidence(evidence, head, current["targets"])
        from semantics import validate
        semantic_review = validate(project, head, current["targets"])
        require_running(state, now())
        state["verification"] = {"at": timestamp(now()), "scope_revision": current["target_revision"],
                                 "evidence": evidence, "semantic_review": semantic_review}
        write_state(project, state)
        return status(state, now())


def parser():
    base = argparse.ArgumentParser(description=__doc__)
    base.add_argument("--project", type=Path, default=Path.cwd(), help="private project checkout")
    actions = base.add_subparsers(dest="action", required=True)
    start = actions.add_parser("init", help="record confirmed targets and research notes for mathematical intake")
    research_arguments(start, required=True)
    review = start.add_mutually_exclusive_group()
    review.add_argument("--review", type=Path, help="optional upstream review document")
    review.add_argument("--review-ref", type=nonempty, help="optional reference to upstream evidence")
    upstream = actions.add_parser("init-proof2game", help="import optional checked review evidence from a v0.12.1 task")
    upstream.add_argument("--task", type=Path, required=True, help="upstream target-version directory")
    upstream.add_argument("--parser", type=Path, required=True, help="official v0.12.1 manuscript.py")
    for op in (start, upstream):
        op.add_argument("--target", action="append", type=nonempty, required=True, help="user-confirmed target ID")
        op.add_argument("--confirmation", "--authorization", dest="authorization", type=nonempty, required=True,
                        help="reference to the user's explicit confirmation of these targets")
    actions.add_parser("status")
    actions.add_parser("guard", help="exit nonzero unless Lean formalization can proceed")
    assess = actions.add_parser("assess", help="record the assigned agent's mathematical intake result")
    for field in ("cycle", "revision", "attempt"):
        assess.add_argument(f"--{field}", type=int, required=True)
    assess.add_argument("--summary", type=nonempty, required=True, help="proof assessment and any repair attempted")
    outcome = assess.add_mutually_exclusive_group(required=True)
    outcome.add_argument("--established", action="store_true", help="complete, sound proofs for all confirmed targets")
    outcome.add_argument("--obligation", action="append", type=nonempty, help="remaining gap after repair; repeat as needed")
    retry = actions.add_parser("retry-intake", help="reopen mathematical intake after a user decision")
    retry.add_argument("--decision", type=nonempty, required=True, help="fresh user decision to retry")
    research_arguments(retry)
    run = actions.add_parser("run", help="execute locally while the project and assignment remain active")
    run.add_argument("command", nargs=argparse.REMAINDER)
    report = actions.add_parser("report")
    report.add_argument("--percent", type=percent, required=True, help="AI's effort-based cumulative estimate")
    report.add_argument("--summary", type=nonempty, required=True)
    resume = actions.add_parser("resume")
    resume.add_argument("--authorization", type=nonempty, required=True, help="fresh explicit user decision reference")
    blocker = actions.add_parser("blocker", help="record a difficulty without suspending project work")
    blocker.add_argument("--reason", type=nonempty, required=True)
    pause = actions.add_parser("pause", help="record an explicit user-requested stop")
    pause.add_argument("--decision", type=nonempty, required=True, help="user's pause request reference")
    pause.add_argument("--reason", type=nonempty, required=True, help="why the user asked to stop")
    targets = actions.add_parser("targets", help="record the user's current complete target list")
    selection = targets.add_mutually_exclusive_group(required=True)
    selection.add_argument("--target", action="append", type=nonempty)
    selection.add_argument("--clear", action="store_true", help="user removed every target")
    targets.add_argument("--decision", type=nonempty, required=True, help="user scope decision text or stable reference")
    research_arguments(targets)
    finish = actions.add_parser("complete", help="invoke clean Lean verification and seal its evidence")
    finish.add_argument("--external-isolation", action="store_true",
                        help="audit only inside an already-isolated credential-free runner")
    return base


def research_arguments(op, *, required=False):
    op.add_argument("--input", action="append", type=Path, required=required, help="research note file; repeat as needed")
    op.add_argument("--input-root", type=Path, help="dedicated directory containing a multi-file research bundle")


def main(argv=None):
    args = parser().parse_args(argv)
    project = args.project.resolve()
    if args.action == "run":
        command = args.command[1:] if args.command[:1] == ["--"] else args.command
        if not command:
            raise ProjectError("run requires a command")
        code = run_authorized(project, command)
        return code if code >= 0 else 128 - code
    if args.action == "complete":
        result = complete(project, args.external_isolation)
    else:
        with lock(project):
            at = now()
            if args.action in {"init", "init-proof2game"}:
                state = init(project, args, at)
                write_state(project, state)
            else:
                state = read_state(project)
                if args.action == "guard":
                    require_running(state, at)
                elif args.action != "status":
                    amend(state, args, at, project)
                    write_state(project, state)
            result = status(state, at)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    def terminate(signum, frame):
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, terminate)
    try:
        sys.exit(main())
    except (ProjectError, OSError, ValueError, KeyError) as exc:
        print(f"proof2lean: {exc}", file=sys.stderr)
        sys.exit(1)
