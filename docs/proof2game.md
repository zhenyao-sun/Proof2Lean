# Idea2Proof scripts and review evidence

[Idea2Proof, formerly Proof2Game](https://github.com/zhenyao-sun/Proof2Game), is an optional source of research notes. The rename preserves the script and verification data structures. Accept scripts with or without upstream review, including incomplete scripts. Preserve the script files and supporting material in the private mathematics project. Confirm the targets with the user and follow the [mathematical intake procedure](dot.md) for every new project.

## Import the script as research material

Use `project.py init` with `--input` and the user-confirmed `--target` values and `--confirmation` reference. For a multi-file assembly, stage the entry file and its dependencies in a dedicated directory and pass `--input-root`. Supply `--review FILE` or `--review-ref REFERENCE` when you have relevant upstream evidence to retain. Neither option is required.

## Check and import previously reviewed v0.12.1 tasks

The optional adapter understands both an exact component-reviewed working snapshot and a sealed final approval. It checks the pinned parser's SHA-256, the script and resource digests, and the current recorded review. It returns the upstream target IDs, statement locators and evidence type. Use those locators to identify the intended theorems and confirm them with the user. The adapter checks evidence consistency against the user's actual upstream task. [Upstream assembly and digest code](https://github.com/zhenyao-sun/Proof2Game/blob/e1eef9c6937963a39fbbdc6a9aea8523ff46b121/skills/proof2game/scripts/manuscript.py)

```sh
python3 "$TOOL/scripts/intake_proof2game.py" \\
  --task "$TASK" --parser "$P2G/skills/proof2game/scripts/manuscript.py"
```

For component-reviewed working material, `--snapshot-output DIR` can export the dependency closure and an evidence receipt. The receipt records component review. For a sealed final approval, the adapter reads the existing sealed directory. If the review is unavailable or cannot be validated, the generic import can still take the supplied script as research material.

After the user confirms the targets, use the following convenience command to preserve the validated evidence alongside the script. Repeat `--target` for the confirmed IDs drawn from the handoff. Use the generic route for other targets.

```sh
python3 "$TOOL/scripts/project.py" --project "$PROJECT" init-proof2game \\
  --task "$TASK" --parser "$P2G/skills/proof2game/scripts/manuscript.py" \\
  --target "$TARGET_ID" --confirmation "$SCOPE_MESSAGE_REF"
```

The command copies the sealed bundle with its relative paths intact, records its digest and optional evidence under `.proof2lean/`, and leaves the project in `intake_pending`. Commit the bundle and ledger to the private project. The mathematical assessment uses the relevant statements, arguments and dependencies from the notes. Once proofs are established, any sound Lean proof route is available.
