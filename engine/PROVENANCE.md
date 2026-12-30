# Existing engine provenance

Original repository: Cyberpunk738/Proad (main, read-only import).
Source tree observed on December 29, 2026:
`3f1d496cbaabddc62d2077be13574c397bf4f077`.

The Python CAD and verifier modules, source tests, AGENT.md, SAFETY.md and
LICENSE come from the existing Proad project. The new Hack-mas integration
is built separately in the repository root. The main Proad repository and
production deployment are not modified. Existing engine's 3D model assets and
website are not included; the new private workspace uses 2D KiCad previews.

The imported proad.py has one integration change: the model planner provenance
label can be supplied by the workspace subclass (Codex vs the original local
model). Engineering verification and routing remain unchanged.
