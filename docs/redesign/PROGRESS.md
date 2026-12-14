# Redesign progress

## Status

M27 is CI-green on `redesign-m27`. M28 is CI-green on `redesign-m28`. M29 is CI-green on `redesign-m29` (PR #6); both required CI jobs passed. M30 implementation, the complete server suite and the optimized full visual-review matrix pass locally. The M30 harness optimization is being added to PR #7; its CI rerun is pending. Manual acceptance remains pending for every milestone. No redesign milestone has been accepted; only the owner may mark a milestone Accepted.

**Next free change number: C-53 (M31).**

## Milestones

| Milestone | Status | Notes |
| --- | --- | --- |
| M27 | CI-green | Launcher dispatch and the temporary opaque Island surface are characterized; review harness and CI gate pass. Manual acceptance remains pending. |
| M28 | CI-green | Theme engine, eight built-in looks, migration and pure tests are implemented; review swatches and both CI jobs pass. Manual acceptance remains pending. |
| M29 | CI-green | Kit, immutable snapshots, IPC worker/hub, ThemeManager, desk controller and nine Lucide SVG icons are implemented; PR #6 build and windows-server checks pass. Manual acceptance remains pending. |
| M30 | In progress | Studio shell and first pages are implemented. Optimized harness reuses windows and renders per scale, tests the full page/look/Island matrix without dropping checks, records phase timings, and selects a lighter 1.0x/1.5x CI matrix except for Island/theme work. Locally, 357 server tests and all 232 checks pass; the full review images total under 3 MB. The latest full review run took about 37 seconds locally; the 1.0x/1.5x CI matrix took about 27 seconds. Harness-change push and CI rerun are pending. Manual acceptance remains pending. |
| M31 | Not started | Stacked after M30's gate. |
| M32 | Not started | Stacked after M31's gate; replaces all temporary Island paint/palette markers. |
| M33 | Not started | Stacked after M32's gate. |

## Design references

- `docs/redesign/reference/looks-page.png` was intentionally omitted as requested and is not present. Continue from the text of `PLAN-REDESIGN.md`; do not recreate the image.
- `docs/redesign/reference/PadRemote_Studio_Island_Design_Research_and_Direction.md` is present as the exact supplied document.

## Decisions and open questions

- A-1: No latency number in the header.
- A-2: Yes to up to 40 Lucide SVGs.
- A-3: Yes to the documented theme settings and migration.
- A-4: Yes to the harness CI step and artifact.
- A-5: Yes to the documented Island options.
- No unresolved plan ambiguity or stop condition is currently known.

## Acceptance status

All real-PC, real-phone, Windows visual, and manual acceptance steps remain pending. A passing harness or CI job is not manual acceptance.
