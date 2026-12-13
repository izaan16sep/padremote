# Redesign progress

## Status

M27 code is complete and CI-green on `redesign-m27`. M28 is CI-green on `redesign-m28`; the local suite and harness pass, and GitHub Actions `build` and `windows-server` passed on the pushed branch. Manual acceptance and later-milestone gates remain pending. No redesign milestone has been accepted; only the owner may mark a milestone Accepted.

## Milestones

| Milestone | Status | Notes |
| --- | --- | --- |
| M27 | CI-green | Launcher dispatch and the temporary opaque Island surface are characterized; review harness and CI gate pass. Manual acceptance remains pending. |
| M28 | CI-green | Theme engine, eight built-in looks, migration and pure tests are implemented; review swatches and both CI jobs pass. Manual acceptance remains pending. |
| M29 | In progress | Kit, immutable snapshots, IPC worker/hub, ThemeManager, desk controller and nine Lucide SVG icons are implemented; review kit sheet, push and CI gate are pending. |
| M29 | Not started | Stacked after M28's gate. |
| M30 | Not started | Stacked after M29's gate. |
| M31 | Not started | Stacked after M30's gate. |
| M32 | Not started | Stacked after M31's gate; replaces all temporary Island paint/palette markers. |
| M33 | Not started | Stacked after M32's gate. |

## Missing design references

- `docs/redesign/reference/looks-page.png` was not attached and is not present in the repository.
- `docs/redesign/reference/PadRemote_Studio_Island_Design_Research_and_Direction.md` was not attached and is not present in the repository.

Continue from the text of `PLAN-REDESIGN.md`; include both exact missing filenames in the M27 pull request.

## Open questions

- No plan ambiguity or stop condition has been found so far. Use the Section 12 defaults: A-1 no added latency field; A-2 yes to at most 40 Lucide SVGs; A-3 yes to the documented theme settings/migration; A-4 yes to the harness CI step and artifact; A-5 yes to the documented Island options.

## Acceptance status

All real-PC, real-phone, Windows visual, and manual acceptance steps remain pending. A passing harness or CI job is not manual acceptance.
