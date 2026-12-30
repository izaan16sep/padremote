# Redesign progress

## Status

M27-M33 Part 1 are merged to main through PR #10 (merge commit `e3e4a84ee46de70f91bac9f70bb5e469d1526223`); M33 Part 2 is split into M33.1 through M33.6 under the owner-supplied updated Part 2 plan. PR #13 merged M33.2 into the M33.1 stack; M33.4-M33.6 were merged to main through PR #14 after PR #15 merged into `izaanyaqoob57-hub-redesign-m33-3`. The M34 branch was created from `r25786808-ctrl-redesign-m33-4` before that merge. Manual/device acceptance remains separate from merge status; only the owner may mark a milestone Accepted.

**Next free change number: C-71.**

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
| M33.3 | Draft PR #14 to main; CI green | Adds the ten K14 Island styles, style-driven Island/preview painting, the 1.6 s volume and brightness bars, persisted style/bar settings and the M33.1-compatible style picker (tiles, Match colours, Undo). Volume changes arrive immediately through Core Audio endpoint notifications, with the 1 Hz worker read kept as fallback. The 425-test server suite (148 subtests) passes, the styles harness has 966 entries with 0 failures (including 6 `float` baseline matches at 1.0x/1.25x/1.5x), and review artifacts total 2,556,038 bytes in `docs/redesign/review/M33.3/`. Both required PR checks pass. Owner acceptance remains pending. |
| M33.4 | Merged to main through PR #14 | Island page and preview redesign, C34 readable-font harness, responsive style tiles, snapshot CLI and C35 comparison artifacts are implemented. Real-PC and manual acceptance remain pending. |
| M33.5 | Merged to main through PR #14 | Home, Controls, Apps and Settings modules are implemented off by default. The dedicated module matrix passes all 112 Peek/Expanded checks; brightness remains read-only and Apps review never reads the host Start Menu. |
| M33.6 | Merged to main through PR #14 | Timers, Clipboard and Shelf modules are implemented off by default, reuse existing core helpers and WinAPI wrappers, and do not include Scenes or island priority mode. The full module matrix passes; real-PC and manual acceptance remain pending. |
| M34 | Locally complete; CI and owner checks pending | Island placement and shape are implemented on a branch based on `r25786808-ctrl-redesign-m33-4`; the M33 stack has since merged to main through PR #14. The full server suite passes (465 tests, 188 subtests); the full UI harness passes all 615 checks, including C15's 1,440 geometry cases. M34 is not accepted. The owner-provided R49 baseline jitter p99 is unmeasured; real-PC verification and owner acceptance remain pending. |
| M35 | Locally complete; CI and owner checks pending | Awareness, hiding, coexistence, privacy indicators and optional game mode are implemented on a branch stacked on M34. The full server suite passes (475 tests); the full UI review passes all 618 checks, including C19, C21 and C22. Local validation used Python 3.13 because Python 3.11 is unavailable. Real-PC behavior and owner acceptance remain unverified; M35 is not accepted. |
| M36 | Locally complete; CI and owner checks pending | Software backdrop blur, Acrylic and smart glass are implemented on a branch stacked on M35. The full server suite passes (482 tests); the full UI review passes all 955 check entries (6,890 sub-checks, 0 failures), including the 336-case backdrop matrix and C16/C17. Local validation used Python 3.13. `island_blur` remains off by default. Capture-exclusion feedback and all real-PC evidence remain unverified; M36 is not accepted. |
| M37 | Locally complete; CI and owner checks pending | Dynamic colour is implemented on a branch stacked on M36: pure dominant-colour extraction, album-art accent decoding on the hub worker into `Snapshot.media.accent`, 10 s wallpaper polling only while a look or override uses `wallpaper`, validated `ThemeManager.apply_dynamic_accent` with a 400 ms cross-fade (instant under reduced motion, deferred while pad-active, never writes settings or enters Undo), painted Island accent/glow, and Looks page Accent source plus Match my wallpaper. The full server suite passes (509 tests) on Python 3.13; the full UI review passes 1,163 checks (8,730 sub-checks, 0 failures), including the `dynamic` group and C18. Real-PC wallpaper and album-art checks remain unverified; M37 is not accepted. |
| M38 | Accepted (owner decision, 28 Dec 2026) | Kit v2 (`StatusChip`, `ToolCard`, `ThumbGrid`, `SearchField`, `Collapsible`, extended `Banner`) and the redesigned Tools and Wallpapers pages are implemented on a branch stacked on M37. Tools groups catalogue cards by slot with one state-matched action, collapsed Available to install, visible-only 5 s refresh and a catalogue-only winget confirmation flow showing the exact command and verifying with `winget show` first; Wallpapers adds a cached ThumbGrid, monitor picker, fit mode, slideshow, Live wallpaper card and moved Windows appearance controls. The full server suite passes (544 tests) on Python 3.13; the full UI review passes 1,283 checks (10,122 sub-checks, 0 failures), including the `kit` and `tools` groups and C4–C8/C22, and CI is green (build, review-fonts, windows-server). The owner skipped the manual real-PC checklist on 28 Dec 2026; real-PC tool, winget, wallpaper and Windows setting checks remain unverified. |
| M39 | Implementation in progress. The full three-scale UI review passes 1,283 check entries (10,122 sub-checks, 0 failures, 283 images; self-test passes). Three full server-suite runs each passed 563/564 tests and failed only the existing Island idle-CPU threshold (1.3%, 1.2%, 1.9% against <1%). The threshold test passed 5 of 7 isolated attempts and failed twice at 1.2%, confirming intermittent behavior; no threshold was changed. Scenes and Island profiles, Settings, per-user Studio commands and background mode are implemented on a branch stacked on M38. CI, real-PC checks and owner acceptance remain pending; M39 is not accepted. |
| M40 | Implementation in progress. The Scenes Island module (off by default) adds scene chips and quick toggles through K10, 1 Hz visible-only `state` refresh, a Studio-not-running EmptyState with **Open Studio in the background**, and a per-control spinner with a 3 s plain-language error. `island_priority_mode` (`auto`/`order`) and the Island page **Compact pill shows** control are implemented on a branch stacked on M39. The full server suite passes (577 tests) on Python 3.13 and the full three-scale UI review passes 1,286 check entries (10,149 sub-checks, 0 failures, 283 images; self-test passes). CI, real-PC checks and owner acceptance remain pending; M40 is not accepted. |

### M34: Island placement and shape

M34 preserves all four legacy `island_position` mappings and the original key, migrates placement settings to version 3, and adds pure K7 rectangle calculation. The Island can dock to any work-area edge, align along it, choose a monitor, use pill/rounded/notch shapes, drag and snap while unlocked, and recover to a temporary primary-screen default when less than 95% visible. Recovery does not rewrite saved placement. The Island page now uses ScreenMap and the required placement controls; reset is available in Studio and the tray. Safe mode applies runtime-only defaults.

Review evidence is stored in `docs/redesign/review/M34/`. C15 covers 1,440 geometry cases across 1.0x, 1.25x and 1.5x review scales, including single and mixed-DPI dual-screen layouts; the full UI harness passes all 615 checks with no failures. The real-PC baseline jitter p99 requested by R49 has not been measured; no value is recorded. The M33 stack, including PR #15, has since merged to main through PR #14. M34 remains based on `r25786808-ctrl-redesign-m33-4`, is not yet merged, and still needs real-PC and owner checks.

### M35: Awareness, hiding and privacy

Implemented on `assalam-viper-m35-awareness-hiding-privacy`, stacked on `assalam-viper-m34-island-placement`. The pure visibility policy, non-activating hot zone, foreground app rules, capture exclusion, read-only coexistence scan, privacy dots and optional game-mode behavior are covered by fake-backed tests. The offscreen awareness harness covers all eight looks, Minimal/Compact/Peek/Expanded, the conflict Banner, 2,048 visibility-policy cases, privacy-dot disablement and distinct camera/microphone shapes. Its report and captures are in `docs/redesign/review/M35/`.

The full server suite passes (475 tests), and the full UI review passes all 618 checks at 1.0x, 1.25x and 1.5x, including C19's 2,048 policy cases, C21's dots in every state and look, and C22's distinct shapes and conflict Banner. Review captures and `report.json` are in `docs/redesign/review/M35/`. Local validation used Python 3.13 because Python 3.11 is unavailable in the current environment. Real-PC checks remain unverified: foreground matching, capture exclusion, hot-zone behavior, coexistence actions, live wallpaper pause/resume, camera/microphone indicators, and the R49 jitter measurement. The owner acceptance checklist is pending:

1. Verify each visibility mode, app hiding, fullscreen hiding, and hot-zone reveal on Windows.
2. Record the screen with capture exclusion enabled and confirm the Island is absent.
3. Confirm the conflict Banner appears beside another island app and its actions behave correctly.
4. Open camera and microphone apps; confirm the dots appear and disappear, using `python tools/privacy_probe.py` if needed.
5. Confirm live wallpaper pauses/resumes for a Direct3D fullscreen game and inspect the optional slim strip.
6. Measure and record the R49 jitter baseline.

### M36: Backdrop blur, Acrylic and smart glass

M36 adds `blur` and `noise` theme fields, enables the Acrylic material, and renders a Pillow-based software blur/tint on the Island surface. The K9 provider captures only after capture exclusion is applied; capture is limited to Windows build 19041 or newer and is refreshed on a two-second cadence or after the Island settles. No capture is requested when blur is off, the Island is hidden, the pad is active, or a full-screen application is detected. `island_blur` remains off by default. Blur-off and unsupported-capture paths fall back to Glass; when Windows transparency effects are disabled, the surface falls back to Solid. Smart glass raises tint opacity in 0.04 steps toward 4.5:1 text contrast without going below the look's opacity.

The M36 visual review renders seven deterministic backdrops across eight looks, both Glass and Acrylic, and 1.0x, 1.25x and 1.5x scales. Glass is rendered as Part 1's translucent surface (`island_blur` off: tint without blur) and Acrylic as the blurred, tinted backdrop the provider feeds when blur is on, so the two sheets differ. C16 covers build/backend fallback selection; C1/C2/C3 and C17 cover opaque interior pixels, rounded corners and text contrast. The M36-specific harness matrix passes all 336 image checks and its backend checks. The full server suite passes (482 tests); the full UI review passes all 955 check entries (6,890 sub-checks, 0 failures, selftest passed) on Python 3.13. Two earlier full-harness runs hit the C12 build/paint 250 ms timing check under concurrent load on this machine; the final clean run passed with 0 failures.

R50 remains a capture-exclusion feedback risk: `WDA_EXCLUDEFROMCAPTURE` may behave differently across capture paths or Windows configurations. Build fakes and deterministic image fixtures do not establish that real screen recordings or screenshots exclude the Island. Real-PC evidence remains unverified, including capture exclusion, screen capture behavior, blur refresh timing, pad/full-screen gating, Windows transparency preference behavior and visual contrast. The owner must verify these on Windows before acceptance; M36 is not accepted.

The implementation rationale and fallback decision are in `docs/redesign/spikes/backdrop.md`; the M36 Windows API rows (software backdrop capture, transparency preference) are in `docs/redesign/WINDOWS-SUPPORT.md`. Review captures and reports are in `docs/redesign/review/M36/`.

### M37: Dynamic colour

M37 adds a pure dominant-colour extractor (`server/padstudio/core/theme/dominant.py`): RGB pixels are grouped into 4-bit bins, near-grey/near-black/near-white pixels are ignored, and saturated bins win by population weighted by saturation, returning up to three deterministic colours (`None` when nothing qualifies). Images are downsampled to at most 32x32 with Pillow, and malformed, empty or oversized payloads (over 30,720 bytes) return `None`.

Album art: `Hub` requests an `accent` job on the hub worker when the playing art changes and the source is `album`; the worker decodes the base64 art payload with Pillow and publishes `Snapshot.media.accent`. The loopback `now` reply already carries the base64 `art`, so no loopback change was needed. Wallpaper: `IslandWindow` reads the current wallpaper path through the existing `native_settings.read_wallpaper()` / `native.wallpaper.get_wallpaper()` adapter every 10 s (`ISLAND_WALLPAPER_POLL_MS`) only while the look or override source is `wallpaper` and the Island is shown, recomputing only when the path or modification time changes. No wallpaper reads or accent jobs run when the source is `fixed`; `Hub` also stops requesting album accent jobs then.

`ThemeManager.apply_dynamic_accent(hex)` validates the candidate accent through V3, V4, V13 and V14 against the current look, cross-fades colours over 400 ms (`DYNAMIC_FADE_MS`), is instant under reduced motion, never writes settings and never enters the Undo stack (D18). A rejected or malformed colour changes nothing. When the pad is active the request is remembered and applied once pad activity ends. The Island uses the accent for the progress bar, play button, glow and active tab; Studio keeps the look's own accent. A painted radial glow behind the Island album art uses the `glow` role (no graphics effect), clipped inside the preview's surface shape.

Looks page: the Accent row now has a Source segmented control (Fixed | Album art | Wallpaper) persisted as `look_accent_source` (`null` keeps a look's own `accent_source`, so Aurora's built-in `album` source now works), plus a Match my wallpaper button that reads the current wallpaper's dominant colour with `generate_from_accent` and saves a custom look. Existing settings migrate safely: unknown or invalid `look_accent_source` values reset to `null`.

Automated evidence: `server/tests/test_m37_dynamic_colour.py` covers dominant-colour extraction on synthetic images (solid, two colours, grey, black, white, noise, malformed/oversized), validation of 100 generated accents against every look, no work when the source is `fixed`, the hub decode path with a fake art payload, wallpaper polling and recompute-on-change, wallpaper unreadable/missing fallback, fade and pad-active/reduced-motion/rejected-colour/Undo rules, and the Island glow/play-button stylesheet height after a dynamic accent re-style. The full server suite passes (509 tests) on Python 3.13. The full UI review (`python tools/ui_review.py`) passes 1,163 checks with 8,730 sub-checks and 0 failures, including the `dynamic` harness group (generated covers and wallpapers through all eight looks at 1.0x, 1.25x and 1.5x) and C18 accent/fallback validation. The review harness pins `look_accent_source` to `fixed` during the static look matrix so built-in looks render deterministically; dynamic album and wallpaper accents are covered by the `dynamic` group and unit tests instead. The `dynamic`-only review run passes 209 checks (24 captures, 1,841 sub-checks, 0 failures). Review captures and reports are in `docs/redesign/review/M37/` (`full-ui/` holds the full run).

Not verified on a real PC: reading the actual Windows wallpaper path via `SystemParametersInfoW(SPI_GETDESKWALLPAPER)` and recomputing after a real wallpaper change; receiving real album art from Windows media and seeing the Island accent follow playback; visual readability of real album-art accents; and real reduced-motion/pad-active behaviour with a live phone. Automated tests and the offscreen harness use fixture images and fake adapters, not real Windows media or wallpaper. CI status is pending; M37 is not accepted.

Owner checklist (pending):

1. In Looks, set Source to Album art (or pick the Aurora look) and play songs with different covers: confirm the Island's progress bar, play button, glow and active tab follow the album cover and stay readable. If not, report the look, cover and what looked wrong.
2. In Looks, set Source to Wallpaper, then change the Windows wallpaper: confirm the Island accent follows the new wallpaper's dominant colour within about 10 s, stays readable, and no accent is applied when the wallpaper is plain/grey.
3. Switch Source back to Fixed: confirm the look's own accent returns and no wallpaper or album accent jobs keep running.
4. Click Match my wallpaper: confirm a custom look named "Wallpaper accent" is saved using the wallpaper's dominant colour, and that a plain/grey wallpaper shows "Could not find an accent colour in the current wallpaper." without saving.
5. While music is playing, undo the last Looks change: confirm the Undo does not revert a music-driven accent update; then switch looks and confirm Undo restores the previous look's own accent.
6. With reduced motion on, change album or wallpaper source: confirm the accent switches immediately rather than fading over 400 ms.
7. Confirm the Studio window keeps the look's own accent while the Island shows the dynamic accent.

### M38: Kit v2, Tools page and Wallpapers page

Kit v2 adds self-painting, accessible components that repaint on `theme_changed` using theme tokens and metrics: `StatusChip` (Not installed, Installed, Running, Error; colour plus a painted ring/square/triangle/cross shape and text, never colour alone — C22), `ToolCard` (icon, name, one-line summary, StatusChip, note and one primary action), `ThumbGrid` (16:9 lazy-loaded thumbnails decoded at 256 px into a 64-entry LRU cache on a daemon worker thread; the GUI thread drains results with a timer and paints a selected ring and current badge), `SearchField`, `Collapsible`, and `Banner` with info, warning and error variants.

Tools page (`server/padstudio/ui/pages/tools.py`): cards are grouped by catalogue slot (Live wallpapers, Shells and bars, Desktop widgets, System mods, Window tiling, Launchers and utilities, Taskbar effects and Island overlay); not-installed tools sit in the collapsed "Available to install" group. `SearchField` appears above ten tools. Each card shows exactly one state-matched primary button: Install when not installed (never Start), Start or Open settings when installed, Stop or Open settings when running, and Open settings for errors; running tools without a documented stop action show "Running. Close it on the PC." instead of a dead button. Status is probed off the UI thread on show, every 5 s while visible and immediately after an action; errors use plain words and name the tool. The legacy manual winget preset row remains reachable.

Install flow: `WingetInstaller.run_install_flow` accepts only catalogue IDs (refusing anything else without running a command), shows a confirmation dialog with the exact `winget install --id <id> -e --accept-package-agreements --accept-source-agreements` command and verify command, and on confirm runs `winget show --id <id> -e` then the install on a worker thread with a timeout and live log lines; cancelling does nothing. A timeout kills the process and names the tool.

Wallpapers page (`server/padstudio/ui/pages/wallpapers.py`): the library uses `ThumbGrid` with the current wallpaper marked and the selected tile ringed; a monitor picker reuses `ScreenMap`'s monitor drawing; fit mode (Fill, Fit, Stretch, Tile, Centre, Span) maps to guarded `wallpaper_fit` registry writes with backup/restore and a best-effort wallpaper refresh; slideshow has interval (30–3600 s) and enable controls, with shuffle disabled and the reason shown because the existing code has no shuffle. The Live wallpaper card shows the installed engine's state chip with Pause and Play, fullscreen-app pause setting and battery pause disabled with the reason. The Windows appearance card keeps the previous dark/light mode, accent, desktop icons, taskbar, display mode and restore controls with unchanged behaviour; transparency is read-only and explains that PadRemote cannot write it. Engine and transparency probes run off the UI thread while the page is shown.

Automated evidence: `server/tests/test_m38_kit.py`, `test_m38_tools.py` and `test_m38_wallpapers.py` add 35 tests covering the StatusChip states and shapes, the full ToolCard state-to-button table (including no Start for missing tools and the running-without-stop note), grouping/collapse/search/refresh cadence, the catalogue-only winget flow with a fake runner (exact command, refusal before any runner call, verify failure, cancel, timeout kill, live log and worker thread), thumbnail cache/worker thread/selection, fit-mode registry mapping and restore, monitor picker, slideshow, live-wallpaper controls and legacy controls. The full server suite passes (544 tests) on Python 3.13. The full UI review (`python tools/ui_review.py`) passes 1,283 checks with 10,122 sub-checks and 0 failures, including the `kit` group (status chips, ToolCards, collapsible, search, banners and ThumbGrid across all eight looks at 1.0x, 1.25x and 1.5x) and the `tools` group (every ToolCard state, Tools page, collapsed Available group and Wallpapers page for every look at the three scales), plus C4–C8 and C22. Dedicated 3-scale runs pass 25 kit checks (385 sub-checks, 24 captures) and 97 tools checks (1,009 sub-checks, 96 captures). The Studio preloads the Island page at startup (its construction is the heaviest page build and failed C12 on first navigation under load), so first navigation measures the repeat cost; the full review was regenerated green after this and the other C-67 fixes. Review captures and reports are in `docs/redesign/review/M38/` (`kit/`, `tools/`, and `full-ui/` for the full run).

Not verified on a real PC: detection and start/stop of the actual installed tools (Rainmeter, Wallpaper Engine, Lively, Seelen, YASB, Zebar, GlazeWM, Komorebi, Windhawk, PowerToys, Flow Launcher, TranslucentTB) and real winget verify/install output and logs; applying wallpapers, fit modes, monitors and slideshow to the real Windows desktop; pausing/playing a live wallpaper and fullscreen/battery behaviour; native dark mode, accent, desktop icon, taskbar, display-mode and restore writes; and visual/touch review on the real screen. The automated tests and offscreen harness use fixture images, fake adapters and fake registries. CI is green on the M38 PR (build, review-fonts, windows-server). The owner accepted M38 on 28 Dec 2026 and skipped the manual real-PC checklist.

Owner checklist (skipped by the owner on 28 Dec 2026; M38 is accepted by owner decision):

1. Open Tools and check every tool on this PC: confirm each shows the correct installed/running state and group, with one button that matches (Install, Start, Stop or Open settings). Reply OK, or name the tool and what it showed.
2. Start one tool and then stop it (or close it on the PC where the page says so): confirm the StatusChip and button update. Reply OK, or paste the error text shown.
3. Click Install on a missing tool: confirm the dialog shows the exact `winget install --id <id> -e --accept-package-agreements --accept-source-agreements` command (and the `winget show --id <id> -e` package check); click Cancel and confirm nothing installs or runs. Reply OK, or paste the command shown or the error text.
4. On Wallpapers, change the wallpaper, change the fit mode and pause/play a live wallpaper (and start/stop the slideshow interval): confirm they change on the PC and the page reflects the state. Reply OK, or paste the error text.
5. Check the Windows appearance card: confirm the old Desktop controls (dark/light mode, accent, desktop icons, taskbar, display mode, restore previous and the read-only transparency note) are still present and behave as before. Reply OK, or list anything missing.

### M39: Scenes, Island profiles, Settings page and background mode

Scenes are stored as schema-1 JSON under `%APPDATA%\PadRemote\studio\scenes\`; validation bounds file size, scene count, steps, triggers, names, icons and supported actions. The five built-in scenes retain their existing actions. The Scenes page presents cards with an icon, name and one-line summary, plus Apply, Edit and New. The editor supports Look, Wallpaper, Windows theme, Desktop icons, Taskbar, Island profile, Tool start/stop, Performance mode and Island show/hide steps, rollback or continue on error, and persisted Time/App-start triggers. Phone, Power-source and Idle triggers remain disabled with an explanation because Studio has no reliable signal source.

Island profiles save the current Island placement, size, shape, visibility, modules and behavior as schema-1 JSON under `%APPDATA%\PadRemote\studio\island_profiles\`. Save, list, apply, delete, export and import are supported with bounded file size and profile count. Scene Look and Island profile steps restore the prior settings when rollback is selected.

Settings is grouped into General, Behaviour, Shortcuts, Taskbar, Privacy, Performance, Diagnostics and About. Shortcuts and Taskbar remain disabled with their M41/M49 reasons. Existing Island behavior and edge/alignment placement controls, autostart, Smooth Guard, clipboard controls, performance mode, log level, update check and redacted diagnostics export remain available. Privacy explains the data used by the opt-in GitHub Releases update check and paired-phone clipboard sync; clipboard history remains opt-in and memory-only, and privacy indicators read local Windows state. Update checks run off the UI thread.

Studio uses a per-user `QLocalServer` named `padstudio-<username>` for single-instance activation and the `scene`, `toggle`, `look`, `profile`, `state`, `raise` and `quit` commands. Unknown commands and scene/look/profile IDs not present in the Studio stores are refused. `padstudio --studio --background` runs without showing a window; closing Studio can keep it alive with a tray entry to reopen or quit it. The background controller exits after the loopback server has remained unreachable for 60 seconds.

Automated evidence: `server/tests/test_m39_scenes.py` covers scene storage/validation and caps, rollback (including Look, Island profile and live-wallpaper state), trigger replacement, profile round-trip/import/export and caps, command ID validation and a fake-client `QLocalServer` round trip, Settings sections and current Island placement controls, update-check thread dispatch and background exit/tray behavior. The full three-scale UI review passes 1,283 check entries (10,122 sub-checks, 0 failures, 283 images; self-test passes); evidence is saved in `docs/redesign/review/M39/full-ui/`. Three full server-suite runs each passed 563/564 tests and failed only the existing Island idle-CPU threshold (1.3%, 1.2%, 1.9% against <1%). Repeating the threshold test alone yielded 5 passes and 2 failures at 1.2%, demonstrating the intermittent result does not require the concurrent UI renderer or rest of the suite. No threshold was changed.

Not verified on a real PC: applying a scene that combines a Look and Island profile and verifying rollback after failure; keeping Studio in the background while confirming phone Desktop remains responsive; the actual Windows tray, first-close prompt, autostart, native settings, real update request and diagnostics file; and visual/touch review of Scenes and Settings. The full server suite and offscreen harness do not establish these Windows behaviors. CI and owner acceptance are pending; M39 is not accepted.

Owner checklist (pending; reply `OK` or paste the error text for each):

1. Make and apply a scene containing a Look and Island profile; force a later step to fail and confirm rollback restores the original Look and profile.
2. Close Studio and choose **Keep running**; confirm the tray can reopen Studio and the phone's Desktop tab still works.
3. In Settings > Privacy, confirm each online feature is off by default and its data-use explanation is accurate; confirm clipboard history is opt-in and memory-only.
4. Confirm the previous Settings controls still work: Island behavior, Smooth Guard, Island autostart, update check and diagnostics export.

### M40: Island modules 2 (Scenes and priority mode)

M40 builds step 4 of the M40 plan only (AM-15): Timers, Clipboard and Shelf were built in M33.6 and were inspected and integrated unchanged.

The Scenes module (`server/padstudio/ui/island/modules/scenes.py`, opt-in and off by default) shows a horizontal strip of scene-store chips and quick controls for dark mode, desktop icons, taskbar auto-hide, wallpaper pause/play, mute and volume −5/+5. Actions go through the K10 Studio command channel (`core/studio_commands.py` and `ui/services/studio_command_client.py` over the per-user `QLocalServer`): `scene` with a scene ID, `toggle` with the K10 IDs `dark_mode`, `desktop_icons`, `taskbar_autohide`, `wallpaper_paused`, `mute` and `island_visible`, and `volume` with `step` −5 or 5. The dispatcher accepts both the K10 short-field form (`c`, `id`, `v`, `step`, `page`) and the existing long-field form, refuses unknown commands, IDs and steps, and replies `{ok, msg, state}`. Studio maps `volume` to the PC audio backend (reading the current level, clamping to 0–100) and extends `state` with the scene list, the six toggle states and the volume; `raise` accepts an optional page ID. States come from `state` at 1 Hz only while the Scenes page is visible. When Studio is not running the module shows an EmptyState "Studio isn't running" with an **Open Studio in the background** button that launches `--studio --background`. Every action shows a spinner on its control until the reply; after 3 s without a reply, or on a refusal, the control reverts and a plain-language error is shown.

`island_priority_mode` (`auto` default, `order`) selects the compact pill glance: `auto` keeps the existing module-priority rule, and `order` picks the first enabled module in `island_modules` that has a glance (`winning_glance` in `ui/island/state.py`, applied by `IslandView.set_priority_mode`). The Island page Behaviour section exposes it as the **Compact pill shows** segmented control (Auto / Order). Island profiles include the key; older profile files without it load as `auto`.

Automated evidence: `server/tests/test_m40_island_modules.py` adds 13 tests covering Scenes-to-K10 mappings with a fake server, the K10 dispatcher validation and real `QLocalServer` round trip, the async client timeout, Studio's toggle/volume/state mapping, the 1 Hz visible-only state refresh, Studio-not-running EmptyState and background launch, the spinner timeout and plain-language errors, both priority modes with all modules enabled, the Island page **Compact pill shows** control, all-modules coexistence (including C23: no timer under 1 s while the Scenes page is idle) and legacy profile compatibility. Stale 10-module expectations in `test_island_productivity.py`, `test_island_window.py`, `test_m33_3_styles.py` and `test_m33_icon_tabs.py` were updated to the 11-module set, and the review harness C33 contract now expects the 11 module cards; existing timer/Pomodoro, clipboard, shelf and Part 1 characterization tests were kept. The full server suite passes (577 tests) on Python 3.13, including the Island idle-CPU test. The full three-scale UI review passes 1,286 check entries (10,149 sub-checks, 0 failures, 283 images; self-test passes), adding the `island-module-*-scenes-midnight-expanded` checks at 1.0x, 1.25x and 1.5x; evidence is saved in `docs/redesign/review/M40/`.

Not verified on a real PC: clicking scene chips and quick toggles against a real running Studio and observing the actual Windows dark mode, desktop icons, taskbar auto-hide, live-wallpaper pause/play, mute and volume changes; opening Studio in the background from the Island EmptyState and confirming it stays in the tray; the real 3 s timeout against a hung Studio; and the owner's all-modules idle-CPU check. The full server suite and offscreen harness use fake servers and fixture adapters and do not establish these Windows behaviors. CI and owner acceptance are pending; M40 is not accepted.

Owner checklist (pending; reply `OK` or paste the error text for each):

1. Turn each module on in the Island page and use it.
2. A timer finishing shows a Peek.
3. Clipboard history is off until you turn it on; Clear all empties it.
4. Drop a file on the Island and drag it out again.
5. Scene chips and toggles work, and say clearly when the Studio isn't running.
6. Idle CPU with all modules on stays under 0.5%.

### M33.4: Island page and preview

C34 now selects and verifies a readable review font before rendering. The historical M33.1 and M33.2 review images were regenerated from their respective milestone revisions; M33.3 style review images were regenerated from the M33.3 branch state. All three per-scale historical runs passed without failed checks. Review images changed:

- `docs/redesign/review/M33.1/studio/island_1x.png`
- `docs/redesign/review/M33.1/studio/island_1.25x.png`
- `docs/redesign/review/M33.1/studio/island_1.5x.png`
- `docs/redesign/review/M33.1/studio/studio_1x.png`
- `docs/redesign/review/M33.1/studio/studio_1.25x.png`
- `docs/redesign/review/M33.1/studio/studio_1.5x.png`
- `docs/redesign/review/M33.2/island_1x.png`
- `docs/redesign/review/M33.2/island_1.25x.png`
- `docs/redesign/review/M33.2/island_1.5x.png`
- `docs/redesign/review/M33.2/studio_1x.png`
- `docs/redesign/review/M33.2/studio_1.25x.png`
- `docs/redesign/review/M33.2/studio_1.5x.png`
- `docs/redesign/review/M33.3/style_cards_1x.png`
- `docs/redesign/review/M33.3/style_cards_1.25x.png`
- `docs/redesign/review/M33.3/style_cards_1.5x.png`
- `docs/redesign/review/M33.3/style_float_1x.png`
- `docs/redesign/review/M33.3/style_float_1.25x.png`
- `docs/redesign/review/M33.3/style_float_1.5x.png`
- `docs/redesign/review/M33.3/style_fluent_1x.png`
- `docs/redesign/review/M33.3/style_fluent_1.25x.png`
- `docs/redesign/review/M33.3/style_fluent_1.5x.png`
- `docs/redesign/review/M33.3/style_line_1x.png`
- `docs/redesign/review/M33.3/style_line_1.25x.png`
- `docs/redesign/review/M33.3/style_line_1.5x.png`
- `docs/redesign/review/M33.3/style_neon_1x.png`
- `docs/redesign/review/M33.3/style_neon_1.25x.png`
- `docs/redesign/review/M33.3/style_neon_1.5x.png`
- `docs/redesign/review/M33.3/style_notch_1x.png`
- `docs/redesign/review/M33.3/style_notch_1.25x.png`
- `docs/redesign/review/M33.3/style_notch_1.5x.png`
- `docs/redesign/review/M33.3/style_paper_1x.png`
- `docs/redesign/review/M33.3/style_paper_1.25x.png`
- `docs/redesign/review/M33.3/style_paper_1.5x.png`
- `docs/redesign/review/M33.3/style_pastel_1x.png`
- `docs/redesign/review/M33.3/style_pastel_1.25x.png`
- `docs/redesign/review/M33.3/style_pastel_1.5x.png`
- `docs/redesign/review/M33.3/style_terminal_1x.png`
- `docs/redesign/review/M33.3/style_terminal_1.25x.png`
- `docs/redesign/review/M33.3/style_terminal_1.5x.png`
- `docs/redesign/review/M33.3/style_twin_1x.png`
- `docs/redesign/review/M33.3/style_twin_1.25x.png`
- `docs/redesign/review/M33.3/style_twin_1.5x.png`

M33.4 updates the Studio Island page to match the supplied reference: the preview stage and style tiles use the dark gradient, show the readable resting Island and demo data (“Golden Hour” / “PadRemote demo”), only Float shows the default badge, and the header/sidebar and responsive style grid fit the window. The preview keeps the Island's natural content layout when the saved scale is below 100%, grows vertically, centers within a wide stage, and scrolls horizontally when needed. The snapshot CLI is `python -m padstudio --snapshot island-page --out island-page.png`; it renders from an isolated copy of local settings. C35 now has the complete 10-style × 4-state Playwright reference/app comparison matrix in `docs/redesign/reference/` and `docs/redesign/review/M33.4/`.

Validation: the full server suite passes (450 tests); `python tools/ui_review.py` passes all 614 UI checks with C34 selecting Segoe UI; the dedicated M33.5-M33.6 matrix adds 112 passing Expanded/Peek checks across four looks and two scales. The complete 40-image C35 matrix was regenerated and visually inspected. Full UI artifacts are in `docs/redesign/review/M33.4/full-ui/`, module artifacts are in `docs/redesign/review/M33.5-M33.6/`, and known differences from the owner mock-ups and HTML reference are recorded in `docs/redesign/review/M33.4/COMPARE.md`. CI, real-PC behavior, phone pairing and owner acceptance remain pending; no milestone is marked Accepted.

### M33.5: Home, Controls, Apps and Settings

Added four optional Island modules, all disabled by default. Controls reuses the existing audio path for volume and mute; its brightness display is read-only and says “Brightness can be shown but not changed.” Apps reuses the existing launcher helpers. The review harness injects an empty Apps catalog and does not inspect the host Start Menu. Studio page tests cover settings-watcher cleanup when leaving the Island page and closing the shell.

### M33.6: Timers, Clipboard and Shelf

Added three optional modules, all disabled by default. Timers, Clipboard and Shelf reuse the existing `core/clipboard.py`, `core/shelf.py`, `core/launcher.py` and Windows helpers; no duplicate platform implementations were added. A-23 remains “no”: brightness writes are not implemented. Scenes and `island_priority_mode` remain out of scope. The 112-check module review covers all seven new modules in Expanded and Peek, across amber-glass, aurora, midnight and paper looks at 1.0x and 1.5x. The supplied Lucide pack was unavailable locally; no replacement SVGs were fabricated, so new-module icon parity still needs owner review.

## Design references

- `docs/redesign/reference/looks-page.png` was intentionally omitted as requested and is not present. Continue from the text of `PLAN-REDESIGN.md`; do not recreate the image.
- `docs/redesign/reference/PadRemote_Studio_Island_Design_Research_and_Direction.md` is present as the exact supplied document.
- The owner-supplied `PadRemote Island settings page.html` was used as the M33.1 layout reference. The separately named `docs/redesign/island-styles-preview.html` was not present during M33.1; no substitute preview file was invented. The supplied prototype contains later-milestone elements that remain excluded from M33.1.
- For M33.3 the owner supplied `PadRemote Island settings page.html` as the style reference; it is committed verbatim as `docs/redesign/island-styles-preview.html` (SHA-256 `A4919E0D35BDB1940A44C5055303F4DA1CF6AB019C04855CBC289C801B24AA2A`).
- M33.2 uses the owner-supplied Lucide icon pack and its included license; only the required SVGs and license were added.

## Decisions and open questions

- A-1: No latency number in the header.
- A-2: Yes to up to 40 Lucide SVGs.
- A-3: Yes to the documented theme settings and migration.
- A-4: Yes to the harness CI step and artifact.
- A-5: Yes to the documented Island options.
- No other stop condition is active.
- M33.3 volume source choice: the existing native audio backend (`padserver/media.py`, `WindowsMediaBackend`) exposes the endpoint volume and mute state but no change callback. `NativeVolumeSource` now subscribes to Core Audio endpoint notifications through `AudioVolumeWatcher` (`server/padstudio/winapi/audio_volume.py`: `IAudioEndpointVolumeCallback::OnNotify` registered with `RegisterControlChangeNotify` on a dedicated MTA thread) and marshals samples to the UI thread with a queued Qt signal, so the volume bar appears immediately. The hub-worker read once per second (≤1 Hz, R48) remains as a silent fallback when registration fails, so in that fallback the bar can appear up to 1 s late. The listener is started during `IslandWindow` construction (before `show`) so its one-time COM endpoint registration is paid up front, keeping the collapsed Island idle-CPU measurement clean (R48). The reads and listener mutate nothing; muted swaps to the `volume-x.svg` glyph and keeps the value (C22).
- M33.3 brightness source choice: read-only `WmiMonitorBrightness` through the COM WMI scripting interface on the hub worker thread every 3 s (A-20; R42 row in `docs/redesign/WINDOWS-SUPPORT.md`), with a PowerShell `Get-CimInstance` fallback. The worker primes initial brightness and volume jobs during `IslandWindow` construction and seeds the baseline values so the collapsed Island stays under the R48 1% idle CPU target. No source means no bar and the Island page shows "Brightness is not available on this display".
- M33.3 style list: all ten specs pass C31/C32 in all eight looks at 1.0x, 1.25x and 1.5x, and `float` matches the committed pre-M33.3 baseline captures pixel for pixel (R35, R56).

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

### M33.3 owner checklist (pending)

1. Click each of the ten styles on the Island page: the real Island changes at once and the preview matches it.
2. Undo returns the previous style.
3. Press the volume keys: the volume bar appears in the chosen style and goes away after about 2 seconds.
4. On a laptop, change brightness: the bar shows; on a desktop monitor the page says it is not available.
5. Every style stays readable in a dark and a light look.
6. The default (`float`) looks the same as before the update.
7. Jitter check (R49).
