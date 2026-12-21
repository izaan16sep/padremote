# M33.4 visual comparison

## Evidence and checks

- `full-ui/report.json`, `full-ui/island_1x.png`, `full-ui/studio_1x.png`, and `full-ui/swatches.png` are the compact visual evidence from the full `python tools/ui_review.py` run. C34 selected Segoe UI; all 593 UI checks passed with zero failures. The harness ran its complete scale matrix; only the 1x contact sheets are committed to keep the visual artifacts within the plan's size limit.
- `island-page.png` is an offscreen `python -m padstudio --snapshot island-page` capture. The command renders from a temporary copy of the current settings and does not change the user's settings.
- `app_float_resting.png`, `app_float_open.png`, `app_notch_resting.png`, `app_float_volume.png`, and `app_float_brightness.png` are offscreen app captures at 100% preview scale.
- `reference/reference_full.png` and `reference/ref_<style>_<state>.png` are Playwright captures from `docs/redesign/island-styles-preview.html`. Styles are `notch`, `float`, `twin`, `cards`, `fluent`, `neon`, `paper`, `pastel`, `terminal`, and `line`; states are `resting`, `volume`, `brightness`, and `open`.
- `compare_<style>_<state>.png` contains each HTML stage on the left and the app's live preview stage on the right: 40 side-by-side comparisons in total.
- `comparisons/` contains refreshed full-page triptychs for Float Resting/Open, Notch Resting, and the all-styles Volume/Brightness mock-up; each places the owner mock-up, HTML reference, and current app snapshot side by side.
- `tests/test_m33_island_page.py::test_c35_all_styles_and_states_fit_the_reference_stage` checks the ten styles, four preview states, and 100%, 125%, and 150% scales for natural Island dimensions and containment. A separate resize regression test checks centering in a wide viewport and scrolling in a narrow one.

Visual inspection found readable text in all app captures. The resting Island is centered in the available stage; the open Island remains at natural size and is not clipped. If it is wider than the viewport, the stage scrolls horizontally. These are visual and structural checks, not a pixel-difference threshold.

## Known differences from the owner mock-ups and HTML reference

1. The supplied full-page mock-ups depict the combined M33.4–M33.6 result. The final page now has all ten module cards; the seven added modules remain off by default. Scenes are excluded until M40.
2. The HTML reference uses “Night Drive” / “Sample Artist”; the app demo uses “Golden Hour” / “PadRemote demo”. The reference has blue album artwork; the app uses a solid accent-color swatch.
3. The reference's media actions are glyph buttons; the existing app Now module uses the readable text labels “Previous”, “Play or pause”, and “Next”.
4. The compact Float glance retains the existing “N” marker to preserve its M33.3 pixel baseline; the reference uses a music glyph.
5. Local page snapshots inherit the selected look and saved settings, and show the local connection state (“Server not running”). The HTML uses a dark page and “Waiting for phone”; the mock-up shows “Phone connected”. No live phone or server was used.
6. A saved horizontal offset moves the preview within the stage. A saved size below 100% remains visible on the control, but the live preview uses a 100% minimum to avoid shrinking Island contents.
7. The mock-ups are full-page images; `island-page.png` is a real-window viewport capture and only shows content within that viewport. The remaining page is available by scrolling. C35 comparisons crop the stage only.
8. The HTML is a prototype with its own catalog and settings-card layout. The app uses the Studio shell and its sidebar/header; the Island page follows the requested header, state switcher, stage, Style, Appearance, Behaviour, Modules, and Position order and has no “next update” text.
9. The supplied Lucide pack for the new modules was unavailable locally. No replacement SVGs were fabricated; some new-module icon details may differ from the mock-ups and need owner review.

These are documented visual differences, not owner acceptance. Windows real-PC behavior, phone pairing, and final manual checks remain unverified.
