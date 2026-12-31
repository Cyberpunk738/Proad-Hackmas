# Proad · Hack-mas 2026

**[Live judge demo](https://judge-demo--proad-agent--default--afeez-dev.sprites.app)** · [Test results](TEST_RESULTS.md) · [Submission](SUBMISSION.md)

> Judge demo: a read-only replay of a real Fly.io Sprite execution.
> The agent uses the rule-based planner; no model subscription is required.

A new isolated hardware-review agent built for Hack-mas 2026. It uses the Fly.io
Sprites GitHub connector to retrieve KiCad boards from this repository and runs
the KiCad 9 verification engine inside a persistent Sprite. This prototype is
separate from the existing Proad product and does not modify its production
deployment. The existing CAD engine is included with attribution in engine/.

## Quick start on a Sprite

Install KiCad with your distro package manager (on Ubuntu:
`sudo apt-get update && sudo apt-get install --no-install-recommends kicad`).
Grant the Sprite access to a GitHub connector and set its connection ID in the
environment (the connector ID is not a token; keep credentials in Fly.io).
Run from the repository directory:

```sh
python3 -m unittest discover -s tests -v
python3 agent.py --board fixtures/duplicate-track.kicad_pcb --repair
python3 agent.py --repo-board fixtures/duplicate-track.kicad_pcb --repair
```

The second audit exercises the actual GitHub connector when configured. The
agent can optionally publish its summary as a GitHub issue in this repository
with `--publish-issue`; it does not update board files in GitHub. Only use this option for intentionally public, non-confidential fixtures when the repository is public.

Each audit creates a unique persistent run directory under `runs/` (override
with `PROAD_RUNS_DIR`) containing the original board, KiCad DRC output,
timestamped execution trace, and JSON summary. With `--repair`, the agent
can propose an exact duplicate-segment removal and re-run DRC before saving
a candidate. A candidate with new categorized findings is rejected. No
manufacturing approval is implied; human design review remains required.

## Scope and limitations

- Only the approved Cyberpunk738/Proad-Hackmas repository is accessed.
- The bundled board is synthetic and deliberately contains duplicate tracks;
  the external test suite also inspects two real-world boards.
- Repairs and generation remain bounded to supported engine operations;
  arbitrary electrical repair and the original Proad UI are not integrated.
- The Sprite endpoint remains private. Do not expose the connector to untrusted
  code or make the Sprite public without explicit authorization.

## Integrated Proad engine and workspace (December 30)

The existing Proad CAD, routing, import, revision, and verification modules are
vendored in `engine/` with their original MIT license. Existing code is
explicitly distinguished from the new Hack-mas Sprite agent, connector,
persistent orchestration, workspace and integration tests.

Run the private workspace with KiCad 9, its system Python bindings and
`kicad-templates` installed:

```sh
GITHUB_CONNECTION_ID=<connector-id> PORT=8080 /usr/bin/python3 workspace.py
```

The workspace supports uploaded two-layer KiCad boards and optional matching
project files, inspection, bounded connector relocation and verified routing,
and generation of the engine's two supported I²C designs. It persists run
summaries, traces, previews and verified downloadable artifacts. The GitHub
report is opt-in and restricted to this repository. Never publish private board reports to a public repository. Keep the Sprite's URL
authentication enabled. No public multi-tenant authentication is implemented.

```sh
python3 -m unittest discover -s tests -v
/usr/bin/python3 tests/external_boards.py external-results.json
```

The external tests fetch pinned public Git blobs, verify hashes, inspect two
real-world designs, and attempt a bounded connector move. Rejection is a valid
safety outcome, not a successful repair. The third-party designs are not
vendored in this repository.

## Optional Codex repair planner (not used for the submission)

The optional model planner selects one of the engine's prevalidated movement
candidates. The engine still performs routing and independent ERC/DRC checks.
If authentication or model selection fails, the engine falls back to rules and
records that fact. The model does not receive raw board files or arbitrary
user prompts. No Codex sign-in is needed for the Hack-mas demonstration. To use the optional model in a future private deployment, authenticate the Codex CLI in a dedicated private directory
using its official device login, then set `PROAD_CODEX_HOME` for the private
workspace service. Do not commit credentials or make the workspace public.

## Judge replay

Prepare a public demo from a successful generated temperature sensor run:

```sh
python3 prepare_demo.py workspace-runs/<run-id> judge-demo
PORT=8081 python3 demo_server.py
```

Register this as a separate named HTTP service in Fly.io and make **only that
service** public. The server allows exactly seven static paths and does not
import the engineering agent or use the GitHub connector. It replays real
recorded events, shows before/after boards and serves the verified export.
It cannot launch arbitrary engineering jobs or access the private workspace.
See TEST_RESULTS.md for the actual run results and current limitations.

Browser smoke tests: with Playwright and Chromium installed, set
`WORKSPACE_URL` and/or `DEMO_URL` and run `node tests/browser_smoke.cjs`.
Use a disposable workspace; the test creates one inspection run.
