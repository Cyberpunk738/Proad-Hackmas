# Proad — Hack-mas 2026 submission package

## Entry description

Proad is a personal hardware engineering agent that runs inside a persistent
Fly.io Sprite. It retrieves KiCad boards using the Sprites GitHub connector,
inspects and repairs supported PCB designs, and independently verifies and
exports the resulting design files with KiCad.

## Entry links

- Code: https://github.com/Cyberpunk738/Proad-Hackmas
- Interactive demo: https://judge-demo--proad-agent--default--afeez-dev.sprites.app
- Official entry instructions: https://fly.io/hackmas/#how-to-submit

## What the judges can verify

The public vignette replays a real recorded temperature-sensor generation
inside the Sprite (December 30): 49 events, one initial DRC violation, one
bounded component relocation, two engineering attempts, zero final ERC and
DRC findings, and a 21-entry design archive. It also records a separate
successful GitHub connector inspection of a test fixture.

The demo is deliberately read-only. Live arbitrary jobs and the authenticated
workspace are not exposed to anonymous visitors. The persistent Sprite
orchestration, GitHub-backed retrieval, audit/repair agent, private workspace,
tests, and public replay were built during Hack-mas; existing Proad CAD
modules predate the event and are credited in engine/PROVENANCE.md.

The submission uses deterministic engineering planning, not the optional
Codex model. No claim of physical manufacturing qualification is made.
Eligibility of the newly written integration using a pre-existing CAD engine
is ultimately determined by the organizers.

## Demo video outline

1. Design brief: 3.3 V I²C temperature sensor, two layers, 30 × 25 mm.
2. Fly.io Sprite execution: persistent state and GitHub connector inspection.
3. Real KiCad initial DRC: one courtyard overlap.
4. Automatic bounded repair: move R1 from (6.096, 4.572) to (7.620, 4.572) mm.
5. Re-route and verify: ERC zero, DRC zero, geometry checks passed.
6. Download the schematic, PCB, Gerbers, drill data and evidence archive.

## Social post (draft, not published)

I built Proad's Sprite-native hardware engineering workflow for #Hackmas.

It retrieves KiCad boards through the @flydotio GitHub connector, generates
and checks supported designs, and uses real DRC findings to guide repairs.
In the recorded run, it went from 1 DRC finding to 0 in two attempts.

Try the real execution replay:
https://judge-demo--proad-agent--default--afeez-dev.sprites.app

## Submission checklist

- [x] Sprite-hosted agent
- [x] Actual GitHub connector use
- [x] Public recorded demo and export
- [x] Code and provenance documentation
- [ ] Verify code repository is publicly readable
- [ ] Share social demonstration and tag @flydotio
- [ ] Submit code, demo and description through the official form
