# Proof2Lean

Give your Dot a fixed, mathematically reviewed Proof2Game script. Dot manages the formalization in Codex Cloud, saves the work in your private GitHub project, and returns a buildable Lean project with a short verification report.

## Start with your Dot

Send your component-reviewed script (including supporting files) and its matching Proof2Game review record to Dot. You do not need to wait for simplification or final route review. You can paste this:

> Run Proof2Lean from https://github.com/zhenyao-sun/proof2lean. Read USER_REQUIREMENTS.md and follow docs/dot.md. Formalize all the confirmed targets of the attached component-reviewed Proof2Game script. Use a private project repository and its Codex Cloud environment.

Dot will ask you to create the project's Codex Cloud environment if it is missing. You can enter a running session directly, ask Dot for status, or change your project's targets at any time. Dot follows through to verified delivery or your explicit stop, including when an individual cloud session is interrupted. If you have a manuscript and need a verified script, start with [Proof2Game](https://github.com/zhenyao-sun/Proof2Game).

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
| [Proof2Game handoff](docs/proof2game.md) | Checking provenance and recovering all confirmed target IDs |
| [Formalization guide](docs/formalization.md) | Building, reviewing statements and checking target proofs |
| [Contributor instructions](AGENTS.md) | The required requirements interview and autonomous maintenance |

The runtime uses Python 3.11+, Git and a compatible pinned Lean 4 toolchain on a Linux cloud runner. See the verification guide for isolation and dependency setup. Dot supplies the cloud-launch, scheduling and user-authorization capabilities available in its host. The repository includes a Codex Cloud CLI submission path.

Run the developer tests from the repository root:

```sh
python3 -m unittest discover -s tests -v
```

Tests that use Lean or the upstream script parser need their corresponding tools. See [.github/workflows/check.yml](.github/workflows/check.yml) for the pinned release-test setup. Synthetic mathematics fixtures are for testing this software. The user-facing input always comes from a mathematically reviewed Proof2Game script.

Released under the [MIT License](LICENSE).
