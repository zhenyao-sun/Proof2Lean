# Importing a verified Proof2Game script

The planned rename of Proof2Game to Idea2Proof leaves the script and verification data structures unchanged. Keep existing version-specific verification and accept a previously verified handoff when its evidence still checks; a repository name alone is not provenance. Current links and parser pins keep their actual published repository name.

Proof2Game delivers an English mathematical script, its verification result and its review record. An exported website is optional. Ask for the verified script when a user supplies only a paper, a theorem or a game URL. If they lack a verified script, ask whether they would like to run Proof2Game. On consent, hand off to its own setup and verification workflow. Resume Proof2Lean when an approved script is available. [Proof2Game](https://github.com/zhenyao-sun/Proof2Game)

## A Proof2Game v0.12.1 task directory

The upstream task directory contains `state.json`. A successful `state.verification` has outcome `verified` and names an `approval_path`. The approved `main.tex` sits alongside that file. The task root also has a working `main.tex`, which may have changed since review. The seal covers the TeX assembly, its component files and rendering resources. Comparing a plain SHA-256 of `main.tex` with the upstream `snapshot_digest` would give the wrong result. [Upstream verification code](https://github.com/zhenyao-sun/Proof2Game/blob/e1eef9c6937963a39fbbdc6a9aea8523ff46b121/skills/proof2game/scripts/state.py#L1406-L1455)

Run the reader on the private source task. `TOOL` is the selected Proof2Lean checkout, `P2G` is the upstream v0.12.1 checkout and `TASK` is the upstream target-version directory. If needed, obtain the corresponding release with `git clone --depth 1 --branch v0.12.1 https://github.com/zhenyao-sun/Proof2Game.git` in the environment. The reader checks the digest of the upstream parser before running it.

```sh
python3 "$TOOL/scripts/intake_proof2game.py" \
  --task "$TASK" --parser "$P2G/skills/proof2game/scripts/manuscript.py"
```

The result identifies the sealed script, its approval and the confirmed targets. The reader compares the approval on disk with the current ledger, checks the mathematical and route verdicts and closed obligations, and recomputes the structured snapshot digest with the official assembly parser. It rejects a withdrawn outcome, a changed component or a revoked approval. The selected target IDs come from the approval and must match the confirmed scope. Read each indicated component and its conventions. A sealed snapshot can also contain another Main Results theorem as a dependency.

Treat this check as a consistency check on material from the user's actual Proof2Game project. It does not authenticate an unknown sender. Preserve the upstream revision or other provenance with the handoff. A test fixture with self-authored review fields has no standing as a verified research input.

Initialize the private project's ledger directly from the verified task. `PROJECT` is the private Git checkout. `START_REQUEST` identifies the user's actual request to begin.

```sh
python3 "$TOOL/scripts/project.py" --project "$PROJECT" init-proof2game \
  --task "$TASK" --parser "$P2G/skills/proof2game/scripts/manuscript.py" \
  --authorization "$START_REQUEST"
```

This command copies the **whole sealed directory** with relative paths intact under `.proof2lean/input/`. It rechecks the copied assembly and stores its tree digest, approval evidence, confirmed IDs, theorem locators and component paths in the private project. Commit and push the new files and ledger. When another session resumes, it reads `input.path` and `input.root` in `.proof2lean/project.json`. Final verification checks the whole stored bundle and its coverage in Git. The upstream approval certifies the input. The Lean result has its own downstream verification record. [Upstream assembly and digest code](https://github.com/zhenyao-sun/Proof2Game/blob/e1eef9c6937963a39fbbdc6a9aea8523ff46b121/skills/proof2game/scripts/manuscript.py)

## Other verified handoffs

A user can supply their final script and the associated Proof2Game handoff without sharing their entire upstream task. For a delivered v0.12.1 snapshot, use that version's `manuscript.py inspect path/to/sealed/main.tex`. Compare its `snapshot_digest` with the approval, and check the approval and passing scope against the upstream handoff or current source record. For a different release, read its own handoff instructions. Establish which exact script passed and which targets were approved from the available receipt, linked source record or the upstream session's final handoff. Keep the actual evidence privately with the input. Use the generic `init` command with `--review FILE` or `--review-ref REFERENCE` as appropriate. For a multi-file handoff, stage the supplied assembly in a dedicated directory and pass `--input-root`. For example, after matching an older assembly to its actual review record, these arguments copy the full assembly and bind it to the selected target.

```sh
python3 "$TOOL/scripts/project.py" --project "$PROJECT" init \
  --input "$SEALED/main.tex" --input-root "$SEALED" --review "$REVIEW" \
  --target "$TARGET_ID" --authorization "$START_REQUEST"
```

Repeat `--target` for every confirmed target. A self-contained file such as a final PDF can use `--input` alone. Do not turn a particular release's directory layout into a prerequisite for an otherwise identifiable verified script.

If the user supplied a clearly identified verified script and its targets are clear, proceed. If the targets alone are ambiguous, ask which results they intend. If verification itself is unclear, first look up the linked Proof2Game record. When unresolved, request the matching final handoff or offer the upstream route. An upstream mathematical review concerns the supplied script. Proof2Lean may subsequently use any sound Lean proof route, including existing formal proofs, under its own requirements. [Proof2Game completion and handoff](https://github.com/zhenyao-sun/Proof2Game/blob/e1eef9c6937963a39fbbdc6a9aea8523ff46b121/skills/proof2game/references/verification.md#snapshot-and-delivery-incidents)
