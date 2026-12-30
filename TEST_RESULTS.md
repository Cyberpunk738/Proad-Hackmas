# Verified integration results — December 30, 2026

Environment: Fly.io Sprite `proad-agent`, KiCad CLI 9.0.8, system pcbnew
9.0.8+dfsg-1. These are software tests, not fabricated hardware tests.

| Check | Outcome |
| --- | --- |
| New agent/workspace unit tests | 12 passed |
| Original connector revision suite | 4 test methods passed, covering 20 cases: 12 supported offsets, 5 unsupported moves, 1 collision and 2 DRC comparisons |
| Original temperature sensor generation | First DRC attempt 1 violation; repair selected from finding; second attempt passed ERC, DRC, topology and geometry; Gerbers, drill, BOM and 2D plot exported |
| 3D assembled preview | Not available: original model assets not imported |
| HTTP service | Private Sprite service registered, /api/health passed |
| GitHub connector workspace flow | Fetched test board, completed inspection, generated SVG, persisted run history |

## External designs (not Proad templates)

| Design | Findings at baseline | Connector move |
| --- | ---: | --- |
| [PMW3360 optical sensor breakout](https://github.com/jfedor2/pmw3360-breakout) | 41 | J1 +0.5 mm Y rejected; 54 new findings in last candidate |
| [Steppenprobe JTAG/SWD interface](https://github.com/diegoherranz/steppenprobe) | 121 | J1 +0.5 mm Y rejected: unsupported pad-entry tracks |

Both boards successfully parsed and rendered through the existing Proad import
engine on the actual Sprite. The external designs are fetched at pinned Git
blob hashes, listed in `tests/external_boards.py`, with upstream attribution.
The PMW3360 board did not include a matching project settings file; Steppenprobe
did. Findings include warnings and library/legacy-project differences; their
counts are not a judgment of manufactured board quality. Both rejected moves
are safety outcomes; neither is claimed as a successful repair.

The local workspace used KiCad 10.0.8 and passed inspection of both external
boards but the original design generator encountered 16 ERC findings; the
supported Sprite KiCad 9 run passed. Preserve the KiCad 9 version for the demo.

## Remaining before submission

The bounded Codex CLI planner and choice validation tests are implemented.
Live model authentication and an actual model-assisted generation remain
pending; the recorded public evidence is rule-based. The separate judge-demo
HTTP service is public while the private workspace is authenticated, according
to Fly.io service discovery. The public replay is made from the successful
Sprite run with 49 events, 1 to 0 DRC findings and two attempts. Browser smoke
tests are supplied, but local Chromium could not start in this environment.
Existing CAD engine provenance is documented; do not claim it was invented
during the event.

## Public service verification
External HTTPS: demo root and run JSON returned 200, private history endpoint
on the demo returned 404, and unauthenticated private workspace health
redirected (302). On the Sprite all seven fixed routes returned 200;
four private source/API paths returned 404; POST returned 405. The design
ZIP contains 21 entries and passed CRC integrity checks. The private health
endpoint passed from inside the Sprite.
