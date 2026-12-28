# Proof2Lean

Give your Dot at least one mathematical research note. Dot confirms the target theorems with you, arranges a mathematical assessment, and manages Lean formalization in Codex Cloud once complete proofs are established. The result is a buildable Lean project in your private GitHub repository and a short verification report.

## Start with your Dot

Send research material in whatever format you have. Manuscripts, informal or incomplete proofs, and scripts from Idea2Proof (formerly Proof2Game) all qualify. Include research material beyond a bare theorem statement. You can paste this message with your notes:

> Run Proof2Lean from https://github.com/zhenyao-sun/Proof2Lean. Read USER_REQUIREMENTS.md and follow docs/dot.md. Confirm with me which theorems in the attached notes to formalize. Use a private project repository and its Codex Cloud environment.

After you confirm the targets, an agent assesses the proofs and attempts to fill any gaps. Dot starts Lean as soon as the proofs are established. If gaps remain after the attempt, Dot reports the outstanding obligations and waits for your decision. You can change the targets at any time. After Lean work starts, Dot follows it through to verified delivery or your explicit stop, including when an individual cloud session is interrupted. Dot will ask you to create the project's Codex Cloud environment if one is needed.

[Idea2Proof and legacy script handoffs](docs/proof2game.md)

## What you receive

- A link to the exact GitHub revision of the independently buildable Lean project.
- The unconditional Lean verification result for each current target.
- The material mathematical differences between each verified theorem and your target.

Dot can reuse existing proofs, develop a different proof, or adjust technical details while preserving the main mathematical contribution. Lean checks the formal claims and their proof dependencies. Dot reviews which mathematics those claims express.

## Operators and maintainers

| Document | Use it for |
| --- | --- |
| [User requirements](USER_REQUIREMENTS.md) | The product commitments established in the founding interview |
| [Dot guide](docs/dot.md) | Starting, supervising, pausing, resuming and delivering a private project |
| [Codex work contract](docs/codex-contract.md) | The worker’s responsibilities and boundaries when Dot delegates an assignment |
| [Idea2Proof handoff](docs/proof2game.md) | Using scripts and optional upstream review evidence |
| [Formalization guide](docs/formalization.md) | Building, reviewing statements and checking target proofs |
| [Contributor instructions](AGENTS.md) | The required requirements interview and autonomous maintenance |

The runtime uses Python 3.11+, Git and a compatible pinned Lean 4 toolchain on a Linux cloud runner. See the verification guide for isolation and dependency setup. Dot supplies the cloud-launch, scheduling and user-authorization capabilities available in its host. The repository includes a Codex Cloud CLI submission path.

Run the developer tests from the repository root:

```sh
python3 -m unittest discover -s tests -v
```

Tests that use Lean or the upstream script parser need their corresponding tools. See [.github/workflows/check.yml](.github/workflows/check.yml) for the pinned release-test setup. Synthetic mathematics fixtures are for testing this software. CI runs the real Lean audit and checks compatibility with the pinned upstream parser.

Released under the [MIT License](LICENSE).
