# Proof2Lean user requirements

These requirements record the user's decisions in the founding interview. They govern implementation, operation, maintenance and releases. A change to an individual mathematics project's targets is an operational decision by its user. A change to this file follows the interview procedure below.

## Input and ownership of the work

- Proof2Lean is a separately maintained, versioned and released public GitHub project. Proof2Game and Proof2Lean document how to find one another. Each has its own responsibilities.
- A final, verified Proof2Game game script is the sole mathematical input. The script's verification record and supporting materials can accompany it. If the user lacks this input, ask whether to start Proof2Game and route them there upon consent. A paper, a bare theorem, or an unverified game is insufficient.
- Start with all targets in the verified script's confirmed scope. Begin on the user's request without a further target-confirmation round, unless the intended targets are unclear. The user can add, remove or change project targets at any time. Preserve and reuse relevant work.
- Each mathematics project has its own GitHub repository, private by default. Public disclosure requires explicit user authorization. The public tool repository and its issue board must preserve project confidentiality.

## Mathematics and completion

- For every current target, prove in Lean a theorem substantively close enough to retain the original's main mathematical contribution. The user may later align their manuscript with the verified theorem. Technical hypotheses, boundary cases, representations or secondary conclusions may differ. Dot assesses the substance and discloses every material difference. A hypothesis that assumes the unresolved result or removes the main contribution does not meet the goal.
- AI constructs, reviews and revises Lean statements autonomously. No user approval of individual statements or revisions is required within that latitude. Only the user can drop or replace a project target.
- The proof route is entirely free. AI may use the script, choose a different proof from the beginning, or reuse reliable existing Lean code, including an existing proof of the target itself.
- Final acceptance requires a complete, independently buildable Lean project. Every current target must compile with a kernel-checked proof whose transitive dependencies contain no proof placeholders or unproved extra mathematical axioms. The intended mathematical hypotheses and the ordinary Lean foundations are allowed. Existing code is subject to the same verification. AI chooses intermediate methods.
- Normal completion requires acceptance of every current target. Long mathematical stagnation permits a pause. Describe the unresolved problem, relevant progress and alternatives, then wait for the user's decision. A partial result or suspension is not completion.
- On success deliver the Lean project and a minimal final report listing each target's unconditional verification result, a GitHub link to the buildable project and the material mathematical differences from the corresponding user targets. Detailed process records are available on request. The task ends with delivery. Paper writing and game production are outside scope.

## Dot, cloud execution and user control

- Dot is the default manager and user-facing entry point. The user may inspect or intervene directly in any Codex session. Incorporate user decisions conveyed through either route.
- Dot arranges the mathematics project repository and asks the user to create the corresponding Codex Cloud environment in advance if needed. Dot selects and launches Codex Cloud sessions to perform the formalization. Codex Cloud and GitHub are the supported execution and collaboration model.
- Every Codex session launched for a Proof2Lean project defaults to Sol 6.2 with Medium reasoning effort, including intake, formalization and independent review. Dot may choose a different model or reasoning effort without another approval when it judges the change clearly necessary. This default does not set Dot's own model. Dot autonomously chooses parallelism, resource allocation, proof organization and recovery methods. Persist enough information on GitHub for another authorized cloud session or account to resume.
- A Dot may coordinate several projects, and projects may be managed with different Dots as the user wishes and their platform permits. Keep project scopes, progress and authorization periods independent.

## Seven-hour authorization and reporting

- Each project has a single seven-hour running period per authorization, shared across its sessions. At seven hours pause the project's work, save progress and report the progress made in that period as a percentage. Wait for explicit user authorization before starting another period. Switching sessions does not restart the clock. Deliver immediately if all targets finish earlier.
- AI estimates progress from its judgment of hours of work completed and remaining. Show the change over the period. Estimates may be revised, including downwards. A percentage is an estimate. Only verification of every current target establishes completion.
- Otherwise operate quietly. Report when asked, when a user decision is needed, at the mandatory pause or on completion.

## Maintenance and requirements interviews

- Dot checks its developer permissions on the public Proof2Lean repository. With developer access it may hotfix bugs, optimize, maintain and release the tool autonomously, as long as changes satisfy this file. Without developer access it files bugs or optimization suggestions on the public issue board using public-safe information. If an issue cannot actually be submitted, report the access obstacle.
- Dot decides whether an ongoing project should adopt a new tool version. Prioritize the current mathematical goal and retain existing work where practical.
- AI must never revise the user requirements on its own. Every user request to change this file, whether in GPT Chat or directly to Dot, automatically starts a requirements-alignment interview. The interviewer must first read this entire current file, understand how its clauses interact, and address one user-level question at a time. Leave implementation choices to AI.
- Identify conflicts with the full set of current requirements. Have the user decide how any conflict is resolved. Edit the requirements only after the interview has established the intended changes. Read the entire resulting document and check for internal consistency. Maintenance that preserves existing requirements can proceed independently.
