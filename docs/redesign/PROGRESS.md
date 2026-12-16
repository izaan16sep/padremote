# Redesign progress

## Status

M27-M33 Part 1 are merged to main through PR #10 (merge commit `e3e4a84ee46de70f91bac9f70bb5e469d1526223`); M33 Part 2 is split into M33.1, M33.2 and M33.3 under the owner-supplied updated Part 2 plan. M33.1 is isolated on `izaanyaqoob57-hub-redesign-m33-1` from `main`. M33.2 is stacked on that branch; PR #12 remains unmerged. Manual/device acceptance remains separate from merge status; only the owner may mark a milestone Accepted.

**Next free change number: C-57 (M33.3).**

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
| M32 | Merged to main | Island v2 state machine, geometry, opaque surface, modules, Windows wrappers, animation and shared preview were merged through PR #10. Real-PC, real-phone and Windows visual acceptance remain separate from the merge. |
| M33 Part 1 | Merged to main | The `redesign-m33` settings-page changes were included in the stack merged by PR #10. M33 Part 2 is a separate redesign sequence and does not change the merge's manual/device acceptance status. |
| M33.1 | Draft PR #12; CI green | Island page repair is implemented on `redesign-m33-1`, based on `main` at `e3e4a84`. The 397-test server suite passes; all 592 full Studio review checks and all 48 Island-page checks pass, and the shared-kit visual check passes. Both required PR checks pass. The Island matrix covers four looks, three text scales and three widths. Reports are in `docs/redesign/review/M33.1/`; the pre-change image is `docs/redesign/review/island-before.png`. Owner acceptance remains pending. |
| M33.2 | Draft PR #13; CI green | Stacked on `izaanyaqoob57-hub-redesign-m33-1` as `izaanyaqoob57-hub-redesign-m33-2`; adds Lucide icon tabs and the Icons/Labels setting. The 407-test server suite (148 subtests) passes, all 592 full-matrix review checks pass, and all 8 look C29 kit checks pass. Both required PR checks pass. Reports are in `docs/redesign/review/M33.2/` and `docs/redesign/review/M33.2/kit/`. Owner acceptance remains pending. |
| M33.3 | Not started | Starts only after the M33.2 gate; adds the planned styles and bars. |

## Design references

- `docs/redesign/reference/looks-page.png` was intentionally omitted as requested and is not present. Continue from the text of `PLAN-REDESIGN.md`; do not recreate the image.
- `docs/redesign/reference/PadRemote_Studio_Island_Design_Research_and_Direction.md` is present as the exact supplied document.
- The owner-supplied `PadRemote Island settings page.html` was used as the M33.1 layout reference. The separately named `docs/redesign/island-styles-preview.html` was not present; no substitute preview file was invented. The supplied prototype contains later-milestone elements that remain excluded from M33.1.
- M33.2 uses the owner-supplied Lucide icon pack and its included license; only the required SVGs and license were added.

## Decisions and open questions

- A-1: No latency number in the header.
- A-2: Yes to up to 40 Lucide SVGs.
- A-3: Yes to the documented theme settings and migration.
- A-4: Yes to the harness CI step and artifact.
- A-5: Yes to the documented Island options.
- No other stop condition is active.
- M33.1 open question: provide or confirm the planned `island-styles-preview.html` reference if it is still required in addition to the supplied page HTML.

## Acceptance status

All real-PC, real-phone, Windows visual, and manual acceptance steps remain pending. A passing harness or CI job is not manual acceptance.

### M33.1 owner checklist (pending)

1. Compare the page layout with the supplied reference.
2. Confirm the sticky live preview responds to Size, idle style and tab selection.
3. Reorder modules by drag and keyboard, and confirm the last enabled module cannot be turned off.
4. Confirm there is no clipping and the sliders are aligned.
5. Confirm all previous Island settings remain available and save correctly.
6. Compare the result with `docs/redesign/review/island-before.png`.

### M33.2 owner checklist (pending)

1. Confirm Island tabs show icons and hovering each icon shows its module name.
2. Confirm the active tab shows both its icon and name.
3. Switch Tab style to Labels and back to Icons.
4. Confirm Studio sidebar icons are visible in light and dark looks.
