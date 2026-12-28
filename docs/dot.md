# Dot's operating procedure

## Receive the request

Read the entire USER_REQUIREMENTS.md and AGENTS.md. Obtain at least one piece of mathematical research material. Accept notes, manuscripts, informal or incomplete arguments, and Idea2Proof scripts in the format and from the source the user gives you. Ask for research material if the request contains only a bare theorem. Preserve attachments, text supplied in the conversation, and accessible linked material. When needed, save an inline note to a file or export the relevant source into the private project.

Identify the candidate targets in the material, give the user the actual statements or unambiguous source references, and obtain explicit confirmation of the intended scope before initializing intake or assigning the assessment. This confirmation also applies when an upstream record already names targets. Record the actual scope confirmation using its private message reference. Keep a mapping from stable target IDs to statements and source locators in the tracked private assignment.

Create or select the user's **private mathematics repository**. Check its owner and visibility on GitHub before transmitting unpublished material. If the host has no create-repository operation, ask the user to create the empty repo and continue once accessible. Ask the user to create and publish the corresponding Codex Cloud environment if needed. Verify the repository binding in the environment picker. The public tool repository contains reusable code only. The user can intervene in a worker directly. Relay user decisions to Dot and record them in the private project.

Use a pinned checkout of this tool, accessible to Dot and workers. In these examples, TOOL is that checkout and PROJECT is the private repository root.

```sh
python3 "$TOOL/scripts/project.py" --project "$PROJECT" init \
  --input "$RESEARCH_NOTE" --target "$TARGET_ID" --confirmation "$SCOPE_MESSAGE_REF"
```

Repeat `--target` for every confirmed target and `--input` for standalone notes. For a multi-file bundle, put the notes and dependencies in a dedicated directory, pass its entry file as `--input`, and pass the directory as `--input-root`. Use the [Idea2Proof handoff](proof2game.md) for the optional legacy import and evidence checks.

Commit and push the input and initial ledger. Identify the canonical GitHub branch and record the environment mapping and pinned tool commit in the private coordination notes. Use fast-forward pushes for coordinator changes. When a push is rejected, read the latest remote state and reconcile it before dispatch. Workers publish private proof checkpoints or return patches. Dot integrates changes and writes the canonical ledger.

## Assess the mathematics

With the project in `intake_pending`, assign a Codex agent to assess the confirmed targets against the frozen research notes and their dependencies. The tracked assignment identifies the exact targets and asks for complete, mathematically sound proofs, an attempt to repair any gaps, and a private checkpoint with the resulting arguments or precise remaining obligations. Upstream review evidence may inform this analysis. Dot uses the worker's mathematical result to decide when the proof requirements are met. The ledger records that assessment. Lean supplies the later independent verification.

Use the Cloud setup and supervision below, adding `--intake` to the `packet` or `dispatch` invocation. The packet and `project.py status` identify the cycle, target revision and intake attempt. Retain the returned proof or assessment in the private checkpoint. Once all confirmed proofs are established, record the result and start Lean directly under the existing user confirmation.

```sh
python3 "$TOOL/scripts/project.py" --project "$PROJECT" assess \
  --cycle "$CYCLE" --revision "$REVISION" --attempt "$ATTEMPT" \
  --established --summary "$ASSESSMENT_AND_PRIVATE_PROOF_REF"
```

If the repair attempt leaves gaps, use `--obligation "$GAP"` once for each remaining obligation in place of `--established`. Include the repair attempted in the summary. Publish the `intake_waiting` checkpoint, tell the user what remains to prove, and await their decision. End routine work on that intake attempt. Lean tasks and further mathematical intake assignments are blocked while waiting. If the user asks to retry, use `retry-intake --decision "$MESSAGE_REF"` with any new notes via `--input`. A user-confirmed change of scope follows the target procedure below.

## Launch and supervise cloud tasks

For every Proof2Lean project session, including intake, formalization and independent review, explicitly select `gpt-6.2-sol` with `medium` reasoning in the Codex host. Do not rely on an environment's saved default or on model names in the task prompt. Dot may choose a different setting when it judges the change clearly necessary; record that exception in the private coordination note. This rule does not change Dot's own model or require restarting active sessions.

Before asynchronous dispatch, establish durable project supervision. Arrange follow-up wakes that check the registered jobs and private coordination branch, and verify that each live task has a native stop path. Record task IDs, assignments, tool pin, checkpoint and how to reconcile a missing or ambiguous worker. A wake is a status and recovery check, not a project deadline. Stop routine monitoring after verified delivery, an explicit user stop, or when mathematical intake is waiting for the user's decision; for a timed stop requested by the user, arm a separate wake for their stated cutoff. Pausing Dot alone does not cancel native tasks.

After confirming the environment's project repository in the native host, bind its identifier in the private project. Commit and push the binding. Store each assignment in a tracked private project file and push it before dispatch.

```sh
python3 "$TOOL/scripts/cloud.py" bind --project "$PROJECT" --environment "$ENV_ID"
```

Dot can launch a native Codex task in the published environment. Generate its assignment with the command below and send the resulting prompt to that environment. The `dispatch` CLI wrapper takes `--supervision-ref` for active follow-up and verified task cancellation but does not set the remote model or reasoning effort. Use it only when the launcher independently guarantees the selected settings; otherwise open the native task with explicit model and reasoning controls. Record each returned task ID and private checkpoint reference. Reconcile ambiguous submission results against the host task list before retrying. Dot chooses how many workers are worthwhile. Use separate workspaces for separable work and verify the integrated result in a workspace large enough for the final build. [OpenAI Dot setup](https://help.openai.com/en/articles/20001530-getting-started-with-your-dot)

```sh
python3 "$TOOL/scripts/cloud.py" packet --project "$PROJECT" \
  --branch "$BRANCH" --environment "$ENV_ID" --assignment-file "$ASSIGNMENT_FILE"
```

Publish each phase transition before preparing the next packet. Lean packets require `running`. Intake packets require `intake_pending` and are tied to the specific attempt. A session may start after queueing. The worker executes the cloud check command included in its packet against the current remote scope and run generation before beginning. Recheck them before starting new work, after a user intervention, and before handing off results. Dot watches the active jobs and cancels superseded assignments. For long-running commands in the cloud workspace use the local guard in project.py.

```sh
python3 "$TOOL/scripts/project.py" --project "$PROJECT" guard
python3 "$TOOL/scripts/project.py" --project "$PROJECT" run -- lake build
```

Use private Git commits frequently. Preserve progress from unfinished tasks. A rejected push or unavailable host needs recovery from the last verified private checkpoint. A Cloud workspace is not persistent shared project storage.

## Recover, pause, resume or change scope

A paused, timed-out, failed or missing worker is an execution interruption. Do not mark the project paused or ask for renewed authorization just because the worker stopped. Check the real host state and the latest published private checkpoint, retain any usable output, and resume or replace the worker using the current project state. Do not relaunch when a dispatch or worker state is ambiguous; reconcile first. If no host or proof route is immediately available, record the concrete blocker and work on other viable routes or recovery. Surface a user decision only when necessary; do not downgrade the project to an automatic pause. Record a mathematical blocker with `blocker --reason` without stopping other work.

Only an explicit user request pauses or stops the project. Publish the pause so queued assignments fail their remote guard, stop live native tasks through their host, verify the stop, and save a private checkpoint. Keep an undelivered stopped project distinct from a verified delivery. Resume only on a fresh user decision, not a worker retry, and never reopen a project permanently stopped by the user without a new request.

```sh
python3 "$TOOL/scripts/project.py" --project "$PROJECT" pause \
  --decision "$PAUSE_MESSAGE_REF" --reason "$REASON"
# Only after a fresh, explicit instruction from the project user:
python3 "$TOOL/scripts/project.py" --project "$PROJECT" resume --authorization "$MESSAGE_REF"
```

Commit and push every coordination transition. Confirm new or replacement targets with the user and record the complete revised scope with `targets --target ID ... --decision MESSAGE_REF`. Use a new ID when an existing target's mathematical statement changes. Add any new research notes with `--input`. The revised scope goes through intake before Lean work starts on that scope. When the user only removes targets from an established scope, reuse the existing assessment for the retained targets. Notify affected sessions of the new revision and preserve useful work in private checkpoints.

Answer progress questions on demand and keep routine updates in the private repository. Choose upgrades individually. The current tool can read v0.2 ledgers and preserve their existing progress and pause status. A later scope revision uses the current ledger format. Pin older workers to their existing assignments and coordinate any upgrade from a recoverable private checkpoint.

## Deliver

Follow docs/formalization.md for the independent clean build and target-level verification. Dot checks the source mathematics against the definitions, premises and conclusions actually present in Lean. Finish the mathematical edits, commit the private project, and record that full commit ID. On a subsequent commit place the review at `.proof2lean/review.json`; it covers the previously reviewed commit in the same repository. For example:

```json
{
  "reviewed_commit": "<full Git commit of the reviewed mathematics and confirmed scope>",
  "targets": [
    {
      "id": "thm-1",
      "declaration": "Example.main",
      "source": "Theorem 1",
      "preserves_main_contribution": true,
      "difference": "The estimate covers positive radii. The source also included radius zero."
    }
  ]
}
```

Use the actual difference for each target, or an explicit statement that there is no material difference. Dot makes this judgment without seeking statement approval. If the main contribution has been lost, continue working. Updated proof files or amended scope require the corresponding review to be refreshed before finalization.

```sh
python3 "$TOOL/scripts/project.py" --project "$PROJECT" complete
git -C "$PROJECT" add .proof2lean/project.json
git -C "$PROJECT" commit -m "Record final Lean verification"
git -C "$PROJECT" push
python3 "$TOOL/scripts/final_report.py" "$PROJECT"
```

Open the report's immutable GitHub link using authorized access and verify it identifies the published source commit. Deliver the report and link, close the project and stop its follow-up wakes. A completed example is evidence for the example alone.
