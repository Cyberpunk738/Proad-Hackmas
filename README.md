# Proad

**Autonomous PCB engineering, powered by Fly.io Sprites.**

[Live Demo](https://judge-demo--proad-agent--default--afeez-dev.sprites.app) · [Engineering Results](TEST_RESULTS.md) · [Fly.io Sprites](https://fly.io/sprites/)

Proad is a hardware engineering agent that automates supported PCB design, routing, inspection, and repair workflows. It uses real KiCad design-rule checks to identify problems, make bounded engineering changes, and verify results before producing design artifacts.

## Capabilities

| Capability | Description |
| --- | --- |
| PCB generation | Turn supported natural-language design requirements into schematic and PCB files. |
| PCB inspection | Import KiCad boards and identify design-rule violations. |
| Autonomous repair | Propose targeted component or trace changes and re-run verification. |
| Revision review | Relocate supported connectors, reroute affected traces, and compare findings before and after. |
| Engineering exports | Produce KiCad design files, Gerbers, drill data, BOMs, and verification reports. |
| Persistent workspace | Preserve design artifacts, execution traces, and run history across Sprite sessions. |

## How it works

```mermaid
flowchart LR
    A[Design brief or KiCad board] --> B[Proad agent]
    G[GitHub connector] --> B
    B --> C[CAD engine]
    C --> D[KiCad verification]
    D -->|Findings| E[Repair planner]
    E --> C
    D -->|Verified| F[Design artifacts]
```

The engineering agent runs inside a persistent Fly.io Sprite. The Sprites GitHub connector retrieves board files without exposing OAuth credentials to the application. Proad's deterministic repair planner proposes bounded changes; KiCad independently verifies the resulting schematic and board.

## Engineering results

A recorded 3.3 V I²C temperature-sensor design demonstrates the full generation, routing, repair, and verification workflow.

| Metric | Initial | Verified |
| --- | ---: | ---: |
| Design-rule violations (DRC) | 1 | 0 |
| Electrical-rule violations (ERC) | — | 0 |

The run completed in **two engineering attempts**, recorded **49 execution events**, and produced a **21-file design archive**. The [interactive demo](https://judge-demo--proad-agent--default--afeez-dev.sprites.app) replays this actual execution, including the initial and repaired PCB previews and downloadable design files.

Additional validation covered 13 automated integration and unit tests, 20 connector-revision regression cases, and inspection of two external KiCad designs. Unsupported revisions are rejected rather than exported as verified results.

## Quick start

**Requirements:** Python 3, KiCad 9 with Python bindings and template libraries.

```bash
git clone https://github.com/Cyberpunk738/Proad-Hackmas.git
cd Proad-Hackmas

python3 -m unittest discover -s tests -v
python3 agent.py --board fixtures/duplicate-track.kicad_pcb --repair
```

For GitHub-backed operation, configure a Sprites GitHub connector on your Sprite and provide its connection ID through the environment:

```bash
python3 agent.py --repo-board fixtures/duplicate-track.kicad_pcb --repair
```

## Project structure

| Path | Purpose |
| --- | --- |
| `agent.py` | PCB audit, connector retrieval, and conservative repair |
| `workspace.py` | Persistent engineering workspace and orchestration |
| `engine/` | CAD, routing, import, revision, and verification modules |
| `demo-web/` | Interactive public execution replay |
| `tests/` | Integration, regression, and endpoint tests |

## Hack-mas integration

Built for Fly.io Hack-mas 2026, the new Sprite workflow integrates the existing Proad CAD engine with connector-backed retrieval, persistent execution, engineering verification, and an interactive evidence viewer.

The underlying CAD engine is attributed in [engine provenance](engine/PROVENANCE.md) and retains its [MIT license](engine/LICENSE). Software verification does not replace physical testing or engineering approval before fabrication.

**Built by Afeez Sule.**
