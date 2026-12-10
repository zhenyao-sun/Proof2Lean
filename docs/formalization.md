# Formalizing the active targets

A Cloud worker receives a private project repository, a specific commit or branch, a target or subproblem, and the current project run generation and scope revision. Retrieve the script, scope, progress and user instructions from that project. Read the target's own component and all applicable conventions. A theorem's short ledger description can omit inherited assumptions or notation. Dot manages the project and integrates results across sessions. See the [Codex work contract](codex-contract.md) for the worker boundary. [Dot operations](dot.md)

## From a statement to Lean

For each current target, identify its mathematical assertion in the user's latest scope. Record the source locator, then choose a Lean proposition with explicit domains, hypotheses and conclusion. Check quantifier order, parameter dependence, boundary cases and the meanings of local definitions. For a convergence result, for example, distinguish convergence in probability, almost sure convergence and convergence in law. If the source requires a constant uniform over all initial data, preserve the uniformity or account explicitly for a substantive change.

Choose any sound proof route. Search pinned formal libraries and other repositories for reusable results, including existing proofs of the target. Check the hypotheses at the intended specialization, particularly typeclass instances and implicit arguments. Respect the terms of licenses when reusing code. For missing results, choose an alternate route or develop the needed Lean mathematics. Temporary assumptions can support exploration. Remove all unresolved dependencies of the delivered theorems.

A formulation may adjust technical hypotheses, representations, endpoints or secondary conclusions if it retains the main contribution. Record material differences in terms a mathematician can compare against the script. Assess the mathematical effect of each change. In an endpoint theorem, deleting the endpoint can remove the whole contribution. Check custom predicates and hidden assumptions as well as the printed theorem. A new hypothesis that supplies the difficult implication cannot count as completion. Dot makes these judgments autonomously. A substantive replacement or withdrawal of a user's target is a user decision.

## Handoff between sessions

Commit the Lean source, build configuration, relevant mathematical decisions and unresolved obligations to the project repository. Save a small note with any remaining blocker and the exact file, declaration or command at which another worker should resume. A worker returning a proof should name the actual commit, theorem, checked statement and build result. Dot retrieves the changes through a real host-supported Git handoff, integrates them into the current project revision and rebuilds as needed. Only the coordinator updates shared project state. A change to the user's targets supersedes work assignments under the former scope.

Commit the reproducible inputs, including the chosen `lean-toolchain`, Lake configuration, resolved dependency versions, source modules and any files needed by a clean build. Large rebuildable output can remain local to each Cloud task. Inspect actual disk space in a worker that runs out. Independent workers can compile different branches or packages, but their disks do not form one shared volume. Plan for the full published project and verification to fit in an available verification environment. [Lake reference](https://lean-lang.org/doc/reference/latest/Build-Tools-and-Distribution/Lake/)

## Submitting the final result

Expose one reviewed Lean declaration for each target ID. Keep its precise expected statement separately so the checker can compare the declaration with the intended proposition. Make all files available to a fresh checkout. Use the package's verifier instructions to prepare the target manifest. An ordinary successful `lake build` is a development check; Lean also accepts `sorry` and permits declarations of extra axioms. The final audit checks the target and the axioms on which its proof transitively depends. Standard Lean foundations permitted here are `propext`, `Classical.choice` and `Quot.sound`. [Lean proof validation](https://lean-lang.org/doc/reference/latest/ValidatingProofs/)

Use a separately buildable challenge module and solution module. Each declares the reviewed theorem under exactly the same Lean name and type. Build the solution as the project’s default target. Keep the challenge independent of the solution. Its placeholder represents the expected statement for the comparator and must never occur in the delivered proof’s dependencies. The private manifest names the modules and maps upstream target IDs to fully qualified Lean declarations. An example is shown below.

```json
{
  "challenge_module": "Challenge",
  "solution_module": "Solution",
  "targets": [{"id": "estimate", "declaration": "Project.interiorEstimate"}]
}
```

Save this manifest at `.proof2lean/targets.json`. The source tree in `tests/fixtures/lean/` demonstrates the file layout with a small theorem. Fix the toolchain and commit the resolved `lake-manifest.json`. To diagnose a candidate commit, run `python3 "$TOOL/scripts/verify_lean.py" "$PROJECT"`. Use `--scratch DIR` if the independent checkout needs another disk. The default isolates the comparator's build; the `--external-isolation` option is reserved for an independently disposable, credential-free verification runner under the conditions given by the verifier. A mathematical rejection calls for a corrected proof or statement.

For the exact pin `leanprover/lean4:v4.24.0`, the verifier uses [Lean's standalone Comparator backport](https://github.com/leanprover/comparator/commit/97ef939c9fe3f8abf93e4adb654517476da7a66f). It builds the pinned Comparator and exporter from their pinned sources, then runs exact statement comparison, the recursive axiom check, fresh-kernel replay and the default project build. Those checks run in a disposable container with a pinned image, disabled networking, a non-root user, dropped capabilities and read-only source and verifier mounts. Only the build directory and temporary files are writable. Use a non-root Linux x86-64 runner with a local Docker Unix socket and GitHub download access. The verifier stages public, commit-pinned GitHub HTTPS dependencies before the container starts. Git submodules and the `--external-isolation` option are unsupported on this path.

A successful legacy receipt records `legacy-docker`, the exact comparator revision, the committed target manifest digest and the ordinary axiom allowlist. The coordinator obtains it directly from the trusted verifier subprocess and checks it against the current project. A copied transcript, pre-generated export or manually assembled receipt cannot be supplied to complete verification.


Dot reviews the candidate statements against the current target list. Commit the source, target manifest and project scope first. Record the full SHA of this commit as `reviewed_commit` with one semantic assessment per target in `.proof2lean/review.json`. The [Dot instructions](dot.md) give the review schema. Commit the review. Re-review any subsequent change to mathematical inputs or dependencies. Dot invokes `project.py complete` on the integrated revision under the project's current authorization. Once every current target passes, commit the completion record, push the verified commits to the private project and render the report with `scripts/final_report.py PROJECT`. Send the GitHub revision link with each target's verification result and material differences. If a target remains open, its proof and partial progress remain available for continued work.
