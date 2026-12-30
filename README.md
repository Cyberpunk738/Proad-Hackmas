# Proad Hackmas

A new isolated hardware-review agent built for Hack-mas 2026. It uses the Fly.io
Sprites GitHub connector to retrieve KiCad boards from this repository and runs
the KiCad 9 verification engine inside a persistent Sprite. This prototype is
separate from the existing Proad product; it does not include its earlier
routing/design engine or modify its production deployment.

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
with `--publish-issue`; it does not update board files in GitHub.

Each audit creates a unique persistent run directory under `runs/` (override
with `PROAD_RUNS_DIR`) containing the original board, KiCad DRC output,
timestamped execution trace, and JSON summary. With `--repair`, the agent
can propose an exact duplicate-segment removal and re-run DRC before saving
a candidate. A candidate with new categorized findings is rejected. No
manufacturing approval is implied; human design review remains required.

## Scope and limitations

- Only the approved Cyberpunk738/Proad-Hackmas repository is accessed.
- The bundled board is synthetic and deliberately contains duplicate tracks;
  real user-board validation remains to be done.
- The repair is deterministic and narrowly scoped; routing, general electrical
  repair, LLM planning, and the existing Proad UI are not integrated yet.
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
report is opt-in and restricted to this repository. Keep the Sprite's URL
authentication enabled. No public multi-tenant authentication is implemented.

```sh
python3 -m unittest discover -s tests -v
/usr/bin/python3 tests/external_boards.py external-results.json
```

The external tests fetch pinned public Git blobs, verify hashes, inspect two
real-world designs, and attempt a bounded connector move. Rejection is a valid
safety outcome, not a successful repair. The third-party designs are not
vendored in this repository.
