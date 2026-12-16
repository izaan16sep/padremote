# Redesign progress

## Status

M27-M31 are merged to main through PR #9 (merge commit `29d7da54d120488e2c0d557ee1c6a3eeba76cb2a`). M32 replaces the temporary Island implementation on the `redesign-m32` stack. Manual acceptance remains pending for every milestone. No redesign milestone has been accepted; only the owner may mark a milestone Accepted.

**Next free change number: C-54 (M32).**

### R36 line-count plan

`server/padstudio/ui/app.py` starts at 1,698 lines. M31 target: at most 900 lines by extracting StudioWindow and the shared status widget after the existing UI/launch characterization tests pass unchanged. M32 target: at most 250 lines by moving IslandWindow and its behavior into `ui/island/` modules, retaining a compatibility facade. M33 target: fewer than 100 lines by finishing facade cleanup and removing dead code. No user-visible behavior changes are intended during these extractions.

### C8 harness coverage

C8 was specified but was not previously implemented in the harness. `server/padstudio/review/render.py::_check_window` invokes `focus_ring_and_tab_order` from `server/padstudio/review/checks.py` for every rendered Studio page and Island state. The report records actual tab-chain order and geometric visual order, plus the accent-directed changed border-pixel count for each tab-focusable control. It fails on fewer than 40 accent-directed border pixels or a traversal order different from visual order. Native scrollbars are not Tab stops; all other visible interactive controls are checked. Focus sampling activates the window under test and restores prior focus and scroll state.

## Milestones

| Milestone | Status | Notes |
| --- | --- | --- |
| M27 | CI-green | Launcher dispatch and the temporary opaque Island surface are characterized; review harness and CI gate pass. Manual acceptance remains pending. |
| M28 | CI-green | Theme engine, eight built-in looks, migration and pure tests are implemented; review swatches and both CI jobs pass. Manual acceptance remains pending. |
| M29 | CI-green | Kit, immutable snapshots, IPC worker/hub, ThemeManager, desk controller and nine Lucide SVG icons are implemented; PR #6 build and windows-server checks pass. Manual acceptance remains pending. |
| M30 | CI-green | Studio shell and first pages are implemented. Optimized harness reuses windows and renders per scale, tests the full page/look/Island matrix without dropping checks, records phase timings, and selects a lighter 1.0x/1.5x CI matrix except for Island/theme work. Locally, 357 server tests and all 232 checks pass; full review images total 2,271,226 bytes. The latest full review run took about 37 seconds locally; the CI harness step took 29 seconds. Both required CI jobs are green on PR #7. Manual acceptance remains pending. |
| M31 | Merged to main | PR #9 merge commit `29d7da54d120488e2c0d557ee1c6a3eeba76cb2a`; Looks page, C8 coverage and the first R36 extraction are on main. `ui/app.py` was 797 lines at M31. Manual acceptance remains pending. |
| M32 | CI-green; manual check pending | Island v2 state machine, geometry, opaque surface, modules, Windows wrappers, animation and shared preview are implemented on `redesign-m32`. `ui/app.py` is an 11-line compatibility facade for M32. The 390-test server suite passes, all 592 full-matrix review checks pass at 1.0, 1.25 and 1.5, and both CI jobs pass. Committed images total 3,174,092 PNG bytes. Draft PR #10 targets main. Real-PC, real-phone and Windows visual acceptance remain pending. |
| M33 | Code complete, waiting for CI and manual check | Island settings page, live preview, module order/enable controls and settings migration are implemented on `redesign-m33`, stacked on M32. The app entry remains an 11-line compatibility facade. The 393-test server suite passes; all 592 full-matrix visual checks pass at 1.0, 1.25 and 1.5 and PNG artifacts total 3,261,301 bytes. Real-PC, real-phone and Windows visual acceptance remain pending. |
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
