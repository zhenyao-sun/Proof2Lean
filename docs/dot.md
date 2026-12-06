# Dot's operating procedure

## Receive the request

Read the entire USER_REQUIREMENTS.md and AGENTS.md. Match the input to its upstream approval with docs/proof2game.md. If the user has no verified script, ask whether they want to go through Proof2Game. Route them there only on agreement. For an approved script start with the upstream confirmed targets. Ask about targets only when the source leaves them ambiguous.

Create or select the user's **private mathematics repository**. Check its owner and visibility on GitHub before transmitting unpublished material. If the host has no create-repository operation, ask the user to create the empty repo and continue once accessible. Ask the user to create and publish the corresponding Codex Cloud environment if needed. Verify the repository binding in the environment picker. The public tool repository contains reusable code only. The user can intervene in a worker directly. Any user change there is relayed to Dot and recorded in the shared private repository.

Use a pinned checkout of this tool, accessible to Dot and workers. In the examples, TOOL is that checkout and PROJECT is the private repository root. Start the authorization clock when the project is ready to begin mathematics. For a v0.12.1 handoff, import directly from the verified upstream project. The command checks the live approval against the assembled script, snapshots the complete approved directory and imports the user-selected target IDs into the private ledger.

```sh
python3 "$TOOL/scripts/project.py" --project "$PROJECT" init-proof2game \
  --task "$PROOF2GAME_TASK" --parser "$PINNED_MANUSCRIPT_PY" \
  --authorization "$START_MESSAGE_REF"
```

For other verified handoffs follow the documented alternative in docs/proof2game.md. A private identifier for the actual user's message is sufficient as the authorization reference. Commit and push the initial ledger. Identify the canonical GitHub branch and record the environment mapping and pinned tool commit in the private coordination notes. Use fast-forward pushes for coordinator changes. When a push is rejected, read the latest remote state and reconcile it before dispatch. Workers write proof branches or return patches, while Dot integrates changes and writes the canonical ledger. On account/session changes, start from the latest published private checkpoint.

## Launch and supervise cloud tasks

For every Proof2Lean project session, including intake, formalization and independent review, explicitly select `gpt-6.2-sol` with `medium` reasoning in the Codex host. Do not rely on an environment's saved default or on model names in the task prompt. Dot may choose a different setting when it judges the change clearly necessary; record that exception in the private coordination note. This rule does not change Dot's own model or require restarting active sessions.

Set the cycle deadline from the ledger. Arrange a one-off Dot wake-up for that deadline before dispatching asynchronous work and verify the wake-up was accepted. Configure a stop path for each live cloud task, using a host deadline, native cancellation with the supervisor awake, or individually supervised processes. Check that the host can actually fulfill the pause and notify the user. If a required capability is unavailable, persist progress and report the specific blocker. Pausing Dot alone may leave separate cloud tasks running. [OpenAI cloud task behavior](https://help.openai.com/en/articles/20001545-using-codex-cloud) · [OpenAI guidance on active tasks](https://help.openai.com/en/articles/20001641-pricing-and-billing-for-dots-in-chatgpt-enterprise)

After confirming the environment's project repository in the native host, bind its identifier in the private project. Commit and push the binding. Store each assignment in a tracked private project file and push it before dispatch.

```sh
python3 "$TOOL/scripts/cloud.py" bind --project "$PROJECT" --environment "$ENV_ID"
```

Dot can launch a native Codex task in the published environment. Generate its assignment with the command below and send the resulting prompt to that environment. The `dispatch` CLI wrapper takes `--supervision-ref` for the active deadline supervisor but does not set the remote model or reasoning effort. Use it only when the launcher independently guarantees the selected settings; otherwise open the native task with explicit model and reasoning controls. Record each returned task ID and private checkpoint reference. Reconcile ambiguous submission results against the host task list before retrying. Dot chooses how many workers are worthwhile. Use separate workspaces for separable work and verify the integrated result in a workspace large enough for the final build. [OpenAI Dot setup](https://help.openai.com/en/articles/20001530-getting-started-with-your-dot)

```sh
python3 "$TOOL/scripts/cloud.py" packet --project "$PROJECT" \
  --branch "$BRANCH" --environment "$ENV_ID" --assignment-file "$ASSIGNMENT_FILE"
```

A session may start after queueing. The worker executes the cloud check command included in its packet against the current remote scope and lease before beginning. Recheck them before starting new work, after a user intervention, and before handing off results. Dot watches the active jobs and cancels superseded assignments. For long-running commands in the cloud workspace use the lease supervisor in project.py.

```sh
python3 "$TOOL/scripts/project.py" --project "$PROJECT" guard
python3 "$TOOL/scripts/project.py" --project "$PROJECT" run -- lake build
```

Use private Git commits frequently and leave time to push sources before the deadline. Preserve progress from unfinished tasks. A rejected push or unavailable host needs recovery from the last verified private checkpoint. A Cloud workspace is not persistent shared project storage.

## Pause, resume or change scope

If the user explicitly requests an earlier stop, use that cutoff and stop the workers; do not treat it as mathematical stagnation. Save a buildable checkpoint where possible and record its build status and next steps. Publish the pause before allowing another worker to start. Neither this action nor a shorter pilot changes the default seven-hour authorization or restarts any clock.

```sh
python3 "$TOOL/scripts/project.py" --project "$PROJECT" pause \
  --decision "$PAUSE_MESSAGE_REF" --reason "$REASON"
```

Record and deliver the progress report before renewal. Resume only with a new explicit authorization, never the pause request itself. Use the verified host stop path for running Cloud tasks; changing the ledger alone does not cancel a native task.

At the deadline stop mathematics in every session, confirm which tasks have stopped, consolidate checkpoints and report. A one-shot wake-up performs reconciliation and reporting only. Processing a wake-up or starting another session never authorizes more proof work. Estimate overall progress from the work accomplished and remaining effort, for example “22% → 36% (+14 percentage points); the tightness lemma now compiles.” Include the specific reason if new evidence lowered the estimate. Persist and send the report even if the user is offline.

```sh
python3 "$TOOL/scripts/project.py" --project "$PROJECT" report --percent 36 --summary "$SUMMARY"
# Only after a fresh, explicit instruction from the project user:
python3 "$TOOL/scripts/project.py" --project "$PROJECT" resume --authorization "$MESSAGE_REF"
```

Commit/push each transition, then schedule the new cycle's deadline. A genuinely stalled project can pause earlier with `stall --reason`. Explain the difficulty, retained progress and options, then wait. An intervening user scope decision is recorded with `targets --target ID ... --decision MESSAGE_REF`; send the new revision to affected sessions. Code and mathematical results from earlier revisions can be reused after checking their meaning. Answer progress questions on demand. Otherwise keep routine updates in the private repository.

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

Open the report's immutable GitHub link using authorized access and verify it identifies the published source commit. Deliver the report and link, end the cycle and cancel its wake-up. A completed example is evidence for the example alone.
