# PadRemote Studio and Island: Redesign Plan, Part 1 of 2

Companion to PLAN.md and PLAN-DESKTOP.md · Builder: GitHub Copilot (coding agent) · Version 1.0 · 12 Dec 2026

**Part 1 covers:** fix what is broken, a safety net that lets the builder "see" the UI, a theme engine with eight ready-made looks, the new Studio window (sidebar shell, Home, Phone, Looks, Island pages) and the new Island (opaque surface, states, motion, modules). **Part 2** (milestones M34 and up) comes after Part 1 is accepted; Section 9 lists what is reserved for it.

## 0. How to use this plan

1. Save this file as `PLAN-REDESIGN.md` next to `PLAN.md` and `PLAN-DESKTOP.md`. Milestones continue the numbering: **M27 to M33 are Part 1**. PLAN.md Section 2 rules 1–14, PLAN-DESKTOP.md rules R15–R27 and its Section 4 (how the builder works) still apply. This plan adds rules **R28–R41** (Section 4). New change entries use the **next free C-number** in PLAN.md (read the last entry; never reuse a number).
2. **Do only the milestone you are asked for.** Default: one milestone per branch `redesign-m<number>` and one pull request, because a person must look at the screenshots before the next layer is built on top. Do not start Part 2 work, even if it looks easy.
3. **Design sources, in priority order:** (a) the text of this plan; (b) `docs/redesign/reference/looks-page.png`, the owner's mock-up of the Looks page; (c) `docs/redesign/reference/PadRemote_Studio_Island_Design_Research_and_Direction.md`. If a reference file is missing from the repository, say so in the PR (give the exact file name) and continue from this plan's text. Never invent a different design.
4. **You cannot see the screen. The review harness is your eyes** (Section 7). A UI milestone is finished only when its automated visual checks pass and its review images are committed. The owner judges beauty; the checks judge correctness (opaque, not overlapping, not clipped, readable).
5. Every protocol or behaviour change needs the owner's approval. Section 12 lists them with defaults; an item marked *default: yes* is approved unless the owner edits this file before starting.
6. If anything is unclear or missing, stop and ask (PLAN.md rule 1). Do not guess.

**Before the first milestone, the owner does three things:** (1) adds the two reference files above to the repository; (2) confirms which branch to start from (default `main`, CI green); (3) temporarily moves or disables any other island app at the top centre of the screen (for example WinOrbit) while testing, because two islands at the same spot hide each other. Detecting this automatically is Part 2.

## 1. What is wrong today (verified in the repository, 12 Dec 2026)

| # | Finding | Where | Fixed in |
| --- | --- | --- | --- |
| F1 | **The Island paints almost nothing.** `IslandWindow` is a fixed 560×220 translucent window (`WA_TranslucentBackground`). Only the status label has a background, so the "pill" the owner sees is that one label and everything else lets the desktop show through (text behind it, overlapping labels, empty boxes). The invisible area also blocks clicks on the windows under it. | `padstudio/ui/app.py`, class `IslandWindow` | Hotfix M27, replaced M32 |
| F2 | **There are no Island states.** No compact, minimal or peek state, no animation, no module system. Six plain push buttons switch six pages; three pages are placeholder text labels. | same | M32 |
| F3 | **`PadRemote.exe --studio` fails** with "unrecognized arguments". `launcher.py` calls `studio_main()` with no arguments, so argparse reads `--studio` from `sys.argv` and rejects it. The tray's "Open padstudio" uses the same flag. | `launcher.py`, `padstudio/__main__.py`, `padserver/tray.py` | M27 |
| F4 | **Studio is a plain `QTabWidget`** with seven tabs (Dashboard, Desktop, Island, Widgets, Tools, Scenes, Settings), two of them placeholder labels. No sidebar, no theme, inline style strings. | `StudioWindow` | M30 |
| F5 | **One 787-line file.** Both windows, the tool and scene logic and the phone's `desk` command executor (`_execute_phone_command`) live in `ui/app.py`. The phone's Desktop tab therefore depends on a window object. | `ui/app.py` | M29 (extract, behaviour unchanged) |
| F6 | **The UI thread does network calls.** Timers call `IpcClient.request` (timeout 2 s) directly, so a slow server freezes a window. | `StatusLabel.refresh`, `IslandWindow._refresh_*`, `StudioWindow._poll_phone_command` | M29 |
| F7 | **CI cannot see layout.** The only UI test builds the windows offscreen and counts tabs. | `tests/test_ui_smoke.py` | M27 harness |
| F8 | **Loopback `status` has no latency or jitter**, so the Studio header cannot show real numbers. The "40 ms" in the mock-up is the phone's own round-trip time, which the PC does not measure. | `padserver/control.py`, `local_status` | A-1 (approval); without it show no number |

Everything else the research found stays true: pairing works, the pointer path is untouched, and the loopback API (`status`, `pair_open`, `pair_close`, `now`, `media`, `studio_poll`, `studio_result`) is the only bridge between `padserver` and the UI. **Do not change the pointer path** (`udp_receiver.py`, `inject.py`).

## 2. The target

### 2.1 What "close to the owner's expectation" means

1. The Studio window looks like the mock-up: a sidebar with icons, a page header with a connection pill, cards and rows, the Looks page with a live preview.
2. The Island is a real pill that morphs into a card, always has an opaque (or deliberately glassy) surface, and stays readable on any wallpaper.
3. A theme can be switched in one click, always looks good (the app enforces it), can be tweaked with three controls, saved, imported and exported.
4. Atoll's interface is the primary reference for the shell (hover or click the pill, tabs inside, settings in a separate window). Seelen UI and YASB are the references for theming. Look at screenshots and public pages only; never read or copy their source (R27).

### 2.2 What the mock-up shows (Looks page; the window is about 794×693 px at 100%)

Values marked *(measured)* were sampled from the image; the rest are estimates. Section 6 turns them into the specification.

- **Sidebar** *(measured colour #0f1015, about 166 px wide)*: app title "PadRemote Studio" in bold at the top; items Home, Phone, Island, Looks (active), Widgets, Wallpapers, Tools, Scenes, each an icon plus label, about 28 px tall with about 8 px corner radius; the active item has a raised fill *(#22252f)* and accent-coloured text *(#f0c264)*; **Settings** is pinned at the bottom.
- **Content area** *(#131419)* with about 24 px padding. Header: page title "Looks" (bold, about 20 px), a muted subtitle ("Pick a ready-made style. Changes apply instantly and you can undo them."), and at the right a rounded pill with a green dot *(#5fd68a)* and the text "Phone connected".
- **Live preview banner** (about 580×165, radius about 12): a diagonal "wallpaper" gradient (dark teal to amber), the Island card near the top centre (near-black *#0d1012*, radius about 24, album art 36 px with an amber glow, bold title, muted artist, thin amber progress bar on a *#2a2d3a* track, round amber pause button about 28 px), a large clock bottom-left, a small chip "Live preview: Midnight" bottom-right.
- **Ready-made looks:** a grid of 4 columns × 2 rows; each card about 137×144 *(fill #1a1c24)*, radius about 10, with a thumbnail about 70 px high that shows the look's backdrop, a mini pill at the top centre and a mini rounded tile at the bottom-left; below it the name in bold and one muted line ("OLED-dark, one accent. Default."). The selected card has a 2 px accent ring.
- **Customize Midnight:** three rows *(fill #1a1c24, radius about 8, about 38 px high)*: **Material** (segmented control Solid | Glass | Acrylic; container *#0f1015*, active segment *#2a2d39*), **Accent colour** (five round swatches *#f0c264, #7fb8f5, #6fd6a8, #f19ab5, #b9a2f5*; the selected one has a ring), **Corner roundness** (slider with the end labels "Sharp" and "Round", accent fill on a *#2a2d39* track). Each row has a title and a muted one-line explanation.
- **Text colours** *(measured)*: primary #e8eaf0, muted #a3a8ba.

### 2.3 Defects in the mock-up. Do not copy them.

1. The stray word **"none"** after every look name, and the raw text **`0 0 0 2px #f0c264`** under Midnight, are a CSS value that leaked into the page as text. The selected ring is painted, never written as text.
2. The sidebar icons are empty squares (placeholders). Use the icon set in D5.
3. The rounded window frame is an HTML artefact. Studio uses the native title bar (D4).
4. "40 ms" is not available on the PC (F8). Show only real data.
5. The preview's media card is shown at a wider size than the Island's compact state. Use the sizes in Section 6.9 (the mock-up's card is the **Peek** state).

### 2.4 Owner decisions already taken (research, 12 Dec 2026)

| Topic | Decision | Effect |
| --- | --- | --- |
| Audience | Personal use and friends | Direct download, no store, no telemetry, code signing optional |
| Dock position | Customizable, default top centre (current) | Position and offset are settings |
| Island | Highly customizable | Basic customization in Part 1 (M33), the rest in Part 2 |
| First modules | Not decided | Part 1: Phone, Now, System. All switchable later (Part 2 adds timers, clipboard and shelf, scenes) |
| Themes | "A good theme however it arrives" | Validator, palette generator, auto-fix (M28) |
| Windows versions | Windows 10 and 11 | No Windows 11-only API without a fallback (R37) |
| Reference apps | Atoll (interface), Seelen UI and YASB (theming) | See 2.1 |
| Android app | Owner is satisfied | **No Android changes in this plan** |



## 3. Decisions this plan makes

| # | Decision | Why |
| --- | --- | --- |
| D1 | **Stay on Qt Widgets** (PySide6 6.10.1, already pinned) with components drawn by `QPainter`. No QML, no web view. | The code is Widgets today; no installer growth; lowest idle cost; the research rejects "a heavy web view". |
| D2 | **One theme format** (validated JSON of tokens, Section 6.1) drives the Studio window, the Island and, in Part 2, widgets and the phone's previews. Built-in looks are data files, not code. | The owner cares most about themes. |
| D3 | **Fusion style + a `QPalette` + a generated QSS** for standard controls. Components in `ui/kit` paint themselves. | The default Windows style fights QSS; Fusion is the same on Windows 10 and 11. |
| D4 | **Studio keeps the native title bar** (dark through DWM where the build supports it). No custom frameless window chrome. | Snap layouts, resize edges and accessibility come free. |
| D5 | **Icons:** one vendored SVG set, a subset (at most 40 files) of **Lucide** (ISC licence), drawn with `QSvgRenderer` and tinted with the theme colour; licence text shipped in `padstudio/data/icons/`. | One stroke weight, permissive licence, no font dependency. (Approval A-2.) |
| D6 | **Fonts: system fonts only.** Text: Segoe UI Variable Text, Segoe UI, Arial. Mono: Cascadia Mono, Consolas, Courier New. No font files in Part 1. | No licence or size cost. |
| D7 | **Material in Part 1** = *solid*, plus a "glass look" (translucent fill with opacity 0.72 or more, 1 px highlight border) on the **Island only**. Real backdrop blur and the *Acrylic* option are Part 2. | Blur needs Windows 10/11 fallbacks and testing. |
| D8 | **Studio and the Island stay separate processes.** Theme and settings changes travel through the settings file; each process checks its modification time once a second while a window is visible. | Keeps R15 and R24 intact. |
| D9 | **The Island window is exactly as big as its visible shape** and its geometry is animated. No oversized invisible window. | An invisible window blocks clicks on what is under it (F1). |
| D10 | **Looks apply instantly and can be undone** (toast with an Undo button, 8 s). No timed auto-revert in Part 1, because Looks only change PadRemote's own windows. | Matches the mock-up subtitle. The auto-revert prompt comes with looks that change Windows itself (Part 2). |
| D11 | **Island defaults stay as they are** (open on click, close delay 600 ms, offset 8 dp, top centre). The research's hover 150 ms / collapse 400 ms become options. | No surprise for the owner. (Approval A-5.) |
| D12 | **Strings live in `ui/strings.py`.** | Room for Urdu later. |
| D13 | **The phone's `desk` command executor moves out of the window class** into `core/desk_controller.py` (no UI imports), running on a worker thread. Behaviour does not change. | F5, F6. |

## 4. Rules for the builder (R28–R41)

These add to PLAN.md rules 1–14 and PLAN-DESKTOP.md R15–R27.

- **R28 Scope.** Do one milestone. No Part 2 features. No drive-by changes outside the files the milestone names. If you find another bug, write it under "Found, not fixed" in `docs/redesign/PROGRESS.md`.
- **R29 Dependencies.** Only the standard library and the packages already pinned in `server/requirements.txt` (PySide6 using QtCore, QtGui, QtWidgets and QtSvg only; Pillow; qrcode). No new package, no QtWebEngine, no QML, no font files. Vendored SVG icons are allowed (D5).
- **R30 Tokens only.** In `ui/kit`, `ui/shell`, `ui/pages`, `ui/services` and `island/` there are no colour literals (`#rrggbb`, `rgb(`, `rgba(`, `QColor("#...")`) and no raw sizes or durations; colours come from the theme, numbers from `ui/metrics.py`. A test greps for colour literals. Data files under `data/looks/` are exempt.
- **R31 The UI thread never blocks.** No IPC, file, subprocess, registry, `psutil` or Windows media calls on the UI thread, except reading already-cached models. All IPC goes through `ui/services` (worker thread, timeout at most `UI_IPC_TIMEOUT_S`). Polling runs only while a window is visible.
- **R32 Every window paints its own background.** Studio: the central widget fills with the `background` token. Island: `IslandSurface.paintEvent` draws the shape. Nothing may depend on what is behind it or on a parent. Translucency exists only for the glass material, with opacity 0.72 or more, and never behind a block of text.
- **R33 Visual proof.** Each UI milestone runs the harness (Section 7) at the scales it lists, commits the contact sheets to `docs/redesign/review/M<number>/` (at most 3 MB per milestone) and names them in the PR. Do not weaken, skip or delete a check to make it pass; if a check is wrong, say so in the PR and ask.
- **R34 Mock-up discipline.** Copy the mock-up's layout and feel, not its bugs (Section 2.3). If the plan's text and the picture disagree, the text wins.
- **R35 Behaviour parity.** Everything that works today keeps working. `docs/redesign/INVENTORY.md` lists it; write characterization tests before moving any code; the phone's `desk` commands behave exactly as before.
- **R36 File size.** At most about 300 lines per file (PLAN.md rule 9). `ui/app.py` must be under 100 lines when M33 ends.
- **R37 Windows-only calls** (DWM attributes, extended window styles, `SHQueryUserNotificationState`, `SystemParametersInfo`) live only in `padstudio/winapi/` wrappers with fakes. A wrapper does nothing, safely, on other operating systems and on Windows builds that lack the API. No Windows 11-only call without a Windows 10 fallback.
- **R38 Motion and idle cost.** Animations run only while a window is visible and a transition is in progress, one orchestrated motion at a time, with reduced motion honoured (Windows setting or `ui_reduce_motion`). While the Island is collapsed and idle, no timer runs faster than 1 Hz. No `QGraphicsEffect` blur or shadow. R24 (no animation while the pad is active) still applies.
- **R39 Settings compatibility.** Existing keys keep their names and meaning. New keys get defaults in `DEFAULTS`. Migration through `settings_version` is idempotent. A corrupt or invalid settings or look file falls back to defaults with one log line and never crashes.
- **R40 Strings.** Every user-visible string comes from `ui/strings.py`.
- **R41 Accessibility baseline.** Accessible name and description on every interactive widget, a visible focus ring, a logical tab order, a minimum hit area of 28×28 px in Studio and 32×32 px in the Island, and layouts that survive 125% larger fonts (the harness "large text" run).

## 5. Architecture, files and stable contracts

```
server/
  launcher.py                    flag fix (M27)
  tools/ui_review.py             command line for the harness (M27)
  padstudio/
    __main__.py                  --studio (accepted, no-op), --island, --page <id>, --headless, --selftest
    core/                        PURE LOGIC: no Qt imports, tests run on any OS
      theme/                     M28
        colors.py                hex parse/format, luminance, contrast ratio, mix, lighten/darken, adjust_for_contrast
        model.py                 Look, Theme, Overrides, Issue, ValidationResult (frozen dataclasses)
        shape.py                 roundness -> radii (Section 6.4)
        validate.py              rules and auto-fix (Section 6.3)
        generate.py              one accent colour -> full Theme
        library.py               built-in and custom looks, import, export, size caps
        qss.py                   build_qss(theme, scale) -> str
      desk_controller.py         phone `desk` command executor extracted from the window (M29)
      settings.py                new keys and settings_version (M28)
    data/
      looks/*.json               eight built-in looks (M28)
      icons/*.svg, LICENSE-lucide.txt   (M29)
    review/                      the harness (M27): render.py checks.py sheets.py swatches.py fixtures.py
    winapi/                      windowstyle.py osinfo.py (M30) · fullscreen.py animations.py (M32), each with a fake
    ui/
      app.py                     run() and a thin shim; shrinks every milestone
      strings.py  metrics.py     all text; all sizes, durations and tunables
      theme_manager.py           Qt side of themes: Fusion, QPalette, QSS, signals, undo, settings watch
      services/                  ipc_worker.py hub.py models.py demo.py
      kit/                       components (Section 6.6), one file each
      shell/                     window.py sidebar.py router.py pages.py single_instance.py
      pages/                     home.py phone.py island_page.py looks.py widgets.py wallpapers.py tools.py scenes.py settings.py
    island/
      state.py  geometry.py      PURE: state machine and size table
      controller.py  view.py  surface.py  window.py  preview.py
      modules/                   base.py phone.py now.py system.py
```

**Contracts that Part 2 will rely on. Keep these names and shapes stable; add to them, never rename.**

**K1 Theme (pure).**

```python
Overrides(accent: str | None, material: str | None, roundness: float | None)   # None = the look's own value
Theme  # frozen, fully resolved: id, name, mode, high_contrast, colors{role: "#rrggbb"}, material, shape(radii), type, motion, density, accent_source, thumb
LookLibrary(builtin_dir, custom_dir): list() · load(id) · resolve(look, overrides) -> Theme
    save_custom(theme, name) · delete_custom(id) · import_file(path) -> ImportResult · export_file(id, path)
validate(theme) -> ValidationResult(theme, issues, rejected, message)      # never half-applies
generate_from_accent(accent, mode="dark", name="Custom") -> Theme
build_qss(theme, scale=1.0) -> str
```

**K2 ThemeManager (Qt).** `theme` (current `Theme`), `apply(look_id, overrides=None) -> ValidationResult`, `undo() -> bool`, `can_undo`, signal `theme_changed(Theme)`, `color(role) -> QColor`, `font(size_role, strong=False) -> QFont`, `attach(app)`, `watch_settings(store)`. Custom-painted widgets call `ThemeManager.instance()`; they never cache colours across a `theme_changed`.

**K3 Pages.** `PageSpec(id, title_key, subtitle_key, icon, factory, pinned_bottom=False)` in `ui/shell/pages.py`, and a `Page(QWidget)` base class with `on_show()` and `on_hide()` (start and stop polling there). Part 2 re-skins pages by editing page files only.

**K4 Island modules.** A frozen `Snapshot` (phone, media, system, pairing, pad_active, fullscreen) produced by the hub, and the module protocol:

```python
class IslandModule(Protocol):
    id: str; title_key: str; icon: str; min_windows_build: int
    def glance(self, snap: Snapshot) -> Glance | None     # left slot + right text for the compact pill, or None
    def priority(self, snap: Snapshot) -> int             # higher wins the compact pill; 0 = nothing to show
    def peek(self, old: Snapshot, new: Snapshot) -> PeekRequest | None
    def create_page(self, parent) -> QWidget              # the expanded page
    def page_height(self) -> int                          # logical px at 100%
```

**K5 Settings keys** (flat, in `DEFAULTS`; existing keys unchanged):

| Key | Default | Meaning |
| --- | --- | --- |
| `settings_version` | 2 | migration marker |
| `look_id` | "midnight" | active look |
| `look_accent` / `look_material` / `look_roundness` | null | user overrides on the look (null = the look's own) |
| `ui_reduce_motion` | "system" | "system", "on" or "off" |
| `studio_geometry` / `studio_last_page` | "" / "home" | Studio window memory |
| `island_scale` | 100 | 75 to 150 |
| `island_idle_style` | "compact" | "compact" or "minimal" (a dot) |
| `island_hover_delay_ms` | 150 | used when `island_open_on` is "hover" |
| `island_modules` | ["phone","now","system"] | tab order; Part 2 adds ids |

**K6 Harness.** `python tools/ui_review.py --scales 1 1.25 1.5 [--island-scale 2] [--only studio|island|looks|kit|swatches] --out DIR [--report-only]` writes contact sheets plus `report.json` and exits non-zero when a check fails (unless `--report-only`). Check functions live in `padstudio/review/checks.py`.



## 6. Specification

All sizes are **logical pixels at 100% scale**. The mock-up image is a down-scaled capture of a design about 1.38 times wider (its 794 px window is a 1100 px design). Section 2.2's pixel figures are therefore about 0.72 times the design sizes; **use the values in this section, not the picture's pixels.**

### 6.1 Theme file format (`data/looks/*.json`, schema 1)

```json
{
  "schema": 1,
  "id": "midnight",
  "name": "Midnight",
  "description": "OLED-dark, one accent. Default.",
  "mode": "dark",
  "high_contrast": false,
  "colors": {
    "background": "#131419", "sidebar": "#0f1015", "surface": "#1a1c24",
    "raised": "#22252f", "inset": "#0f1015", "control": "#2a2d39",
    "line": "#2b2e3a", "text": "#e8eaf0", "muted": "#a3a8ba",
    "accent": "#f0c264", "on_accent": "#1f1606",
    "success": "#5fd68a", "warning": "#f0b45a", "danger": "#f08a8a",
    "island": "#0d1012", "on_island": "#e8eaf0", "island_muted": "#a3a8ba", "glow": "#f0c264"
  },
  "material": "solid",
  "glass_opacity": 0.78,
  "roundness": 0.7,
  "type": { "text_family": "ui", "scale": 1.0 },
  "motion": { "scale": 1.0 },
  "density": "normal",
  "accent_source": "fixed",
  "thumb": { "backdrop": ["#16181f", "#16181f"], "pill": "#08090c", "tile": "#262935" }
}
```

- **Roles** are the only way code names a colour (R30). `control` is the active-segment and slider-track colour; `inset` is a recessed container (segmented control, input); `line` is a 1 px border.
- `material`: `"solid"` or `"glass"`. Glass applies to the Island only (D7). `glass_opacity` is 0.72 to 1.0.
- `accent_source`: `"fixed"` in Part 1. `"album"` and `"wallpaper"` are reserved for Part 2 and are stored but ignored.
- `type.text_family`: `"ui"` (system UI stack, D6) or `"mono"`. `type.scale` is 0.9 to 1.2.
- `density`: `"compact"`, `"normal"` or `"roomy"`; it multiplies the vertical padding of rows (0.85, 1.0, 1.15).
- Unknown keys are ignored. Missing keys take the Midnight value. The file is data, never code.

**Overrides** (K1) apply on top of a look at resolve time: `accent`, `material` (`"solid"` or `"glass"`) and `roundness` (0 to 1). They live in settings (`look_accent`, `look_material`, `look_roundness`), so the look file is never edited by the three controls.

### 6.2 Colour math (`core/theme/colors.py`, pure)

- Parse `#rgb` and `#rrggbb` (case-insensitive); format back as lower-case `#rrggbb`. Anything else is invalid.
- Relative luminance and contrast ratio exactly as WCAG 2: linearise sRGB, `L = 0.2126 R + 0.7152 G + 0.0722 B`, ratio `(L1 + 0.05) / (L2 + 0.05)`. Test against known pairs: black on white is 21.0, `#767676` on white is about 4.54.
- `mix(a, b, t)`, `lighten(c, amount)`, `darken(c, amount)` work in HSL; `adjust_for_contrast(fg, bg, target)` moves `fg` lighter or darker (whichever direction can reach the target) in steps of 1 percentage point of lightness, at most 60 steps, and returns the first colour that meets `target`, or `None`.
- No colour library; the standard library only.

### 6.3 Validation and auto-fix (`validate.py`)

`validate(theme)` returns a `ValidationResult`. It checks every rule below, auto-fixes what it can, records each fix as an `Issue(role, rule, before, after)`, and sets `rejected=True` with a plain-language `message` (from `strings.py`) when a rule cannot be met. A rejected theme is never applied (no half-applied themes).

| Rule | Requirement | Fix when it fails |
| --- | --- | --- |
| V1 | `text` on `background`, `surface`, `raised`, `sidebar`: ratio at least 4.5 (7.0 when `high_contrast`) | adjust `text` |
| V2 | `muted` on `background`, `surface`, `raised`: at least 4.5 | adjust `muted` |
| V3 | `accent` on `background` and `surface`: at least 3.0 | adjust `accent` |
| V4 | `on_accent` on `accent`: at least 4.5 | set `on_accent` to the better of near-black or near-white, then adjust |
| V5 | `on_island` and `island_muted` on `island`: at least 4.5 | adjust the text colour |
| V6 | `success`, `warning`, `danger` on `surface`: at least 3.0 | adjust |
| V7 | `line` against `surface`: ratio at least 1.15 (visible but quiet) | adjust `line` |
| V8 | `glass_opacity` at least 0.72 | clamp to 0.72 |
| V9 | `roundness` in 0 to 1 | clamp |
| V10 | `type.scale` in 0.9 to 1.2; `mode` is `dark` or `light`; `material` is a known value | clamp or reject |
| V11 | no role missing or malformed after defaults are filled | reject with the role named |
| V12 | `background` is not pure `#000000` unless `high_contrast` | lighten to `#0a0a0a` |
| V13 | in dark mode, `accent` saturation at most 0.85 (very saturated colours vibrate on dark surfaces) | reduce saturation in 5% steps, then re-run V3 and V4 |

**Maximum auto-fix distance:** a fix may move a colour by at most 35 percentage points of lightness. A colour that would need more makes the theme rejected, with a message that names the role (for example, "The text colour can't be made readable on this background").

**Import and export (`library.py`):** JSON only, at most 64 KB, at most 40 colours, no URLs or paths anywhere in the file (a value that looks like one is rejected), at most 50 custom looks. `import_file` validates, then saves under `%APPDATA%\PadRemote\looks\<id>.json`; an id that collides with a built-in look gets a numeric suffix. `export_file` writes the resolved theme with a `"schema": 1` header.

### 6.4 Roundness to radii (`shape.py`)

`r` is `roundness` (0 to 1). Midnight uses 0.7. All results are integers at 100% scale.

| Radius | Formula | At r = 0.7 | Used for |
| --- | --- | --- | --- |
| `small` | `round(2 + 8r)` | 8 | rows, sidebar items, segments, inputs |
| `medium` | `round(4 + 9r)` | 10 | cards, look cards, toasts |
| `large` | `round(6 + 9r)` | 12 | preview banner, panels |
| `island` | `round(10 + 20r)` | 24 | Island Peek and Expanded corners |
| `pill` | `height / 2` | full | Island Compact, Minimal, connection pill, chips |

A radius never exceeds half of the shorter side of the shape it rounds.

### 6.5 Metrics (`ui/metrics.py`)

- **Spacing scale:** 4, 8, 12, 16, 24, 32. No other gaps.
- **Type ramp** (Windows 11 ramp; no text below 12 px): Caption 12/16 regular; Body 14/20 regular; Body Strong 14/20 semibold; Subtitle 20/28 semibold; Title 28/36 semibold; Island clock 40/52 semibold. Weights are 400 and 600 only. Numbers in timers and statistics use tabular figures where the font has them.
- **Motion** (Fluent): faster 83 ms, fast 167 ms, normal 250 ms. **Enter easing** `cubic-bezier(0, 0, 0, 1)`; **exit easing** `cubic-bezier(1, 0, 1, 1)`; both as `QEasingCurve.BezierSpline`. Multiply every duration by `motion.scale`; with reduced motion on, every duration is 0 (state changes happen at once).
- **Hit areas:** at least 28×28 in Studio, 32×32 in the Island (R41).
- `UI_IPC_TIMEOUT_S = 0.8` (worker thread; the old 2 s timeout stays for non-UI callers).

### 6.6 Kit components (`ui/kit/`, one file each, all self-painting from tokens)

| Component | Spec |
| --- | --- |
| `Card` | `surface` fill, `medium` radius, 1 px `line` border at 40% alpha, padding 16. Optional header (Subtitle) and description (Caption, `muted`). |
| `SettingsRow` | Height 56 (density-scaled), `surface` fill, `small` radius, 4 px between rows. Left: title (Body) and one-line description (Caption, `muted`). Right: one control. Content wraps below the title under 520 px wide. Clickable variant has a chevron and a hover fill. |
| `SegmentedControl` | `inset` container, 3 px padding, `small` radius. Segments 30 px high, text Caption-size 13 px semibold when active; the active segment fills with `control`. Keyboard: arrows move, space selects. Disabled segments show a tooltip. |
| `SwatchRow` | Round swatches 24 px with 8 px gaps; the selected swatch has a 2 px `background` gap and a 2 px accent ring; a "+" swatch opens a hex field (validated live, shows the V3 result). |
| `Slider` | 4 px track (`control`), accent fill, 16 px thumb (accent, 2 px `background` ring), end labels in Caption `muted`. Keyboard: arrows 1 step, Page keys 10 steps. |
| `Toggle` | 40×22 track; thumb 16 px; on = `accent`, off = `control`. Name and state exposed accessibly. |
| `Button` | Primary (`accent` fill, `on_accent` text), Secondary (`raised` fill), Ghost (no fill, hover `raised`). Height 36, `small` radius, text Body Strong. |
| `Pill` | Height 32, `pill` radius, `surface` fill, optional status dot (8 px; `success`, `warning`, `danger` or `muted`) and one line of text. Used for "Phone connected" and the Island preview chip. |
| `NavItem` | Height 40, `small` radius, icon 16 px, label Body. Active: `raised` fill, `accent` text and icon, semibold. Hover: `raised` at 50%. |
| `PageHeader` | Title (Title style), subtitle (Body, `muted`) and a slot for a `Pill` on the right. |
| `LookCard` | Width 189 (grid flexes between 160 and 220), padding 8, `surface` fill, `medium` radius. Thumbnail 96 px high, `medium` radius minus 4: the look's `thumb.backdrop` as a diagonal gradient, a mini pill (78×16) top-centre in `thumb.pill`, a mini tile (58×30) bottom-left in `thumb.tile`. Below: name (Body Strong) and one `muted` Caption line. **Selected: a 2 px accent ring plus a small "Active" tag, both painted; no raw style text is ever shown.** |
| `Toast` | Bottom-centre, `raised` fill, `medium` radius, text plus an "Undo" ghost button, 8 s, honours reduced motion. One toast at a time. |
| `EmptyState` | Icon, a Subtitle line and a Body line; used by pages that Part 2 will build. |
| `Icon` | `QSvgRenderer` of a vendored Lucide SVG, tinted by role, 16 or 20 px, cached per (name, size, colour). |

Every component sets an accessible name and description, shows a 2 px `accent` focus ring (offset 2) when focused by keyboard, and repaints on `theme_changed`.

### 6.7 Studio window and shell

- **Window:** native title bar, dark through DWM where supported (D4). Default 1100×720, minimum 900×600, remembered in `studio_geometry`. Content opens on `studio_last_page`, or on the page named by `--page <id>`.
- **Layout:** sidebar 220 wide (`sidebar` fill, padding 20 / 12); content area (`background`) with padding 28 and a content column no wider than 1100. Page gap 20.
- **Sidebar:** app title (Subtitle, 18/24 semibold) at the top; items Home, Phone, Island, Looks, Widgets, Wallpapers, Tools, Scenes; a 1 px divider and **Settings pinned at the bottom** (the Windows rule). Items are `NavItem`s with these Lucide icons: house, smartphone, circle-dot, palette, layout-grid, image, wrench, clapperboard, settings. Keyboard: `Ctrl+1` to `Ctrl+9` jump to pages in order; `Alt+Left` goes back.
- **Router:** `PageSpec` registry (K3). Switching pages cross-fades the content in 167 ms (0 with reduced motion). A page is built the first time it is shown and then kept; `on_show` and `on_hide` start and stop its polling (R31).
- **Single instance:** a second `--studio` raises the existing window (a named local server on loopback or a lock file; a stale lock is detected and replaced) and exits quietly.
- **Header pill:** on every page, shows the phone state from the hub: green dot and "Phone connected" (add the device name when known), amber dot and "Waiting for phone", grey dot and "Server not running". **No latency number** unless A-1 is approved.

**Pages in Part 1**

| Page | Content |
| --- | --- |
| Home | A "Now" card (current track or "Nothing playing"), a Phone card (state and a button that opens the Phone page), an Island card (shown or hidden, with a Show/Hide button), a System card (CPU, memory, GPU as segmented bars), and quick buttons (Pair phone, Open Looks). Real data only; "Not available" when a source is missing. |
| Phone | The pairing flow that exists today, redesigned: a QR code card (QR 220 px on a white rounded tile), IP, port and PIN as read-only rows with copy buttons, a Start pairing / Stop pairing button, the firewall help text in a collapsible row, and a list of paired phones if the server reports them (otherwise a one-line note). |
| Looks | Section 6.8. |
| Island | Section 6.10 (the Island's own settings). |
| Widgets, Wallpapers, Tools, Scenes, Settings | **Everything that works today keeps working** (R35). Move the existing controls onto the new shell unchanged in behaviour, inside a `Card`, using theme colours. They are redesigned in Part 2; do not restyle them beyond using the theme. |

### 6.8 Looks page

1. `PageHeader` ("Looks", subtitle "Pick a ready-made style. Changes apply instantly and you can undo them.", `Pill`).
2. **Preview banner** (full width, height 176, `large` radius): a diagonal gradient of the active look's `thumb.backdrop` (a warm wallpaper-like gradient for dark looks, a pale one for light looks), the real `IslandPreview` widget (Section 6.9) in its **Peek** state near the top centre showing sample media, a clock (Island-clock style) bottom-left, and a `Pill` "Live preview: <look name>" bottom-right. The sample media is fixed demo data (`services/demo.py`), never the user's real media.
3. **Ready-made looks:** Subtitle heading and a grid of `LookCard`s, 4 columns, wrapping to 3 and 2 as the window narrows. Click or Enter applies the look instantly.
4. **Customize <look name>:** three `SettingsRow`s: **Material** (`SegmentedControl` Solid | Glass; **Acrylic is shown disabled** with the tooltip "Coming in the next update"), **Accent colour** (`SwatchRow`: #f0c264, #7fb8f5, #6fd6a8, #f19ab5, #b9a2f5, plus "+"), **Corner roundness** (`Slider`, labels "Sharp" and "Round", 0 to 100). Each change calls `ThemeManager.apply`; if validation auto-fixes something, show a one-line note under the row ("Adjusted for readability").
5. **Actions row:** "Save as My look" (name dialog; `save_custom`), "Import…" and "Export…" (file dialogs), and "Reset to this look" (clears the three overrides). Custom looks appear after the built-ins with a small "Custom" tag and a Delete action (confirmation).
6. **Undo:** every apply shows a `Toast` "Look changed to <name>" with Undo (D10). `ThemeManager.undo()` restores the previous look and overrides.
7. A rejected import or edit shows the validator's plain message in a toast and changes nothing.

**The eight built-in looks.** Colours below are **starting points**; the builder writes the full JSON for each, runs the validator, and records any auto-fixes in the PR. Roles not listed are derived the same way as in Midnight (sidebar darker than background, raised lighter than surface, line a quiet step, status colours from the Midnight set adjusted for the mode).

| Look | Mode | background / surface / text / muted | accent / on_accent | island | material | roundness | Note |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Midnight (default) | dark | #131419 / #1a1c24 / #e8eaf0 / #a3a8ba | #f0c264 / #1f1606 | #0d1012 | solid | 0.7 | Section 6.1 file |
| Frost | light | #e9eef5 / #ffffff / #1b2230 / #566074 | #2f6fb3 / #ffffff | #1c2430 | glass 0.78 | 0.8 | pale blue backdrop |
| Amber Glass | dark | #17120b / #211a10 / #f4ead7 / #b9a98c | #f0c264 / #1f1606 | #120e08 | glass 0.8 | 0.7 | warm; large clock in preview |
| Paper | light | #f4f0e8 / #fbf8f2 / #26221b / #6b6455 | #a15c00 / #ffffff | #26221b | solid | 0.5 | warm neutral |
| Terminal | dark | #07110b / #0c1a11 / #c8f5d4 / #7fb08e | #5fd68a / #04130a | #050c08 | solid | 0.1 | `text_family` "mono" |
| Aurora | dark | #0e1124 / #161a33 / #e8ecff / #a6aed6 | #7fe0d0 / #04130f | #07091a | solid | 0.8 | `accent_source` "album" (ignored in Part 1) |
| Mocha | dark | #1e1e2e / #313244 / #cdd6f4 / #a6adc8 | #cba6f7 / #1e1e2e | #11111b | solid | 0.6 | muted pastel palette |
| Contrast | dark | #000000 / #0a0a0a / #ffffff / #e0e0e0 | #ffd60a / #000000 | #000000 | solid | 0.2 | `high_contrast` true; 2 px `line` borders on the Island |

### 6.9 Island: states, sizes and geometry (`island/state.py`, `geometry.py`; pure)

**States**

| State | When | Size at 100% |
| --- | --- | --- |
| Minimal | `island_idle_style` is "minimal" and nothing to show | 28×28 circle (a dot in `accent` or `muted`) |
| Compact (default idle) | idle, or an active glance | 232×36 pill; the width grows to fit the glance text, from 160 to 320 |
| Peek | a short, automatic notice (track change, phone connected or lost, pairing opened) | 380×96 card (this is the mock-up's card) |
| Expanded | opened by the user | width 440; height = 16 + page height + 12 + 36 (tab row) + 16 |

- **Compact content:** left slot (16 px icon or 24 px art) + right text (Body, one line, ellipsised) from the winning module's `glance`.
- **Peek content:** art 68 px, title (Body Strong), artist (Caption, `island_muted`), a 4 px progress bar (`control` track, `accent` fill), a 40 px round play/pause button (`accent`). The Phone peek is a one-line card (icon, text) of height 56.
- **Expanded content:** the active module's page above a **tab row** of `Chip`s (height 30, `pill` radius; active = `accent` fill and `on_accent` text) for the enabled modules. Page heights at 100%: Phone 128, Now 112, System 112.
- **Position:** top centre of the primary monitor, `island_offset_dp` (8) below the top edge, scaled by `island_scale` (75 to 150) and by the monitor's DPI. The window rectangle **equals the current shape's rectangle** at every animation frame (D9), so nothing outside the shape is covered or blocks clicks.
- **Surface painting:** `IslandSurface.paintEvent` fills the rounded shape with `island` (solid) or `island` at `glass_opacity` (glass) with a 1 px highlight border (`on_island` at 12% alpha). No `QGraphicsEffect`, no blur (R38). A glass Island never places text over a region with less than 0.72 opacity.
- **Windows window flags (R37, wrapped in `winapi/windowstyle.py`):** frameless, tool window (no taskbar button), always on top, does not take focus (`WS_EX_NOACTIVATE` plus Qt's focus-less flag), not shown in Alt+Tab, hidden from the screenshot sharing APIs is **not** done in Part 1.

**State machine rules (pure; tested without Qt)**

1. The collapsed state is Compact or Minimal according to `island_idle_style`.
2. A module's `peek` request moves Collapsed to Peek for its duration (phone events 3 s, track change 4 s, pairing opened until closed). A newer request replaces an older one of lower or equal priority; a higher-priority one interrupts.
3. **No Peek while the pad is active** (`pad_active`), no Peek or animation while a fullscreen app is in front (`fullscreen`); the Island hides completely during fullscreen and returns when it ends (R24, R37).
4. Clicking the Compact or Peek shape (or hovering for `island_hover_delay_ms` when `island_open_on` is "hover") opens Expanded on the first enabled module's page; clicking outside, pressing `Esc`, or leaving the shape for the close delay (600 ms) closes it. A click on a tab changes the page without closing.
5. The compact pill shows the glance of the module with the highest `priority` above 0; ties go to the earlier module in `island_modules`.
6. Transitions between any two states animate the rectangle and the corner radius together in 250 ms (enter easing when growing, exit easing when shrinking), crossfading content in 167 ms; reduced motion makes them instant.

**Part 1 modules**

| Module | `glance` (left slot, text) | `priority` | `peek` | Expanded page |
| --- | --- | --- | --- | --- |
| Phone | status dot, "Phone connected" / "Waiting for phone" | 80 for 3 s after a change, else 20 while pairing is open, else 5 | connect or disconnect; pairing opened | state line; a Pair / Stop pairing button; QR is on the Studio page, so the button opens Studio's Phone page |
| Now | album art, "<title>" | 60 while playing, 0 when nothing plays | track change | art, title, artist, seek bar with times, previous / play-pause / next (existing `media` command) |
| System | CPU icon, "CPU 27%" | 10 | none | CPU, memory, GPU as segmented bars, "Not available" for missing sources |

Windows media data comes only from the existing server `now` and `media` commands; the Island never reads Windows media APIs itself (R31).

### 6.10 Island page (Studio)

`SettingsRow`s: **Show the Island** (Toggle), **Position** (top centre only in Part 1: a fixed value with "More positions in the next update"; **Horizontal offset** slider −400 to 400 dp), **Size** (`Slider` 75 to 150, `island_scale`), **When idle** (Segmented: Compact | Minimal), **Open with** (Segmented: Click | Hover) plus **Hover delay** (shown only for Hover, 0 to 500 ms), **Modules** (a reorderable list of Phone, Now, System with a Toggle each; at least one stays on), **Reduce motion** (Segmented: System | On | Off), and a **live preview** (`IslandPreview` of the current settings) at the top. Settings are written to the settings file at once; the Island process notices within one second (D8).

### 6.11 Theme manager details (`ui/theme_manager.py`)

- On `attach(app)`: set the **Fusion** style, build a `QPalette` from the theme roles, apply `build_qss(theme, scale)` for standard controls (scroll bars, menus, tooltips, file dialogs, message boxes, line edits), set the application font from the type stack (first installed of Segoe UI Variable Text, Segoe UI, Arial) at 14 px Body.
- `apply()` validates, applies the corrected theme, stores the previous `(look_id, overrides)` for `undo()`, writes `look_id` and the overrides to settings, and emits `theme_changed`. If validation rejects, nothing changes and the result carries the message.
- `watch_settings(store)` polls the settings file's modification time once a second **only while a window is visible** and re-applies when `look_id` or the overrides changed elsewhere (D8). Loops are guarded: applying a value equal to the current one does nothing.

## 7. The review harness ("the builder's eyes")

The harness renders the UI **offscreen** with fake data, runs automatic checks on the rendered pixels and widget geometry, and writes images the owner can look at. It is the main way the builder knows a UI is right (R33).

### 7.1 What it renders

- `QT_QPA_PLATFORM=offscreen`. No server, no phone, no network: all data comes from `review/fixtures.py` (phone connected, waiting and absent; media playing with a generated 64×64 gradient as art, paused, and none; system statistics; pairing open with a fixed fake QR).
- **Scales:** 1.0, 1.25 and 1.5 (device-pixel ratio), and a **large text** run at 1.0 with fonts 125% bigger. The Island also runs at `island_scale` 75, 100 and 150 when `--island-scale` is given. Windows are created once per scale; each page/state is rendered once for each matrix entry, and its captured image is reused by all checks.
- **Looks:** all eight built-in looks for the Looks page and the Island; the rest of the pages in Midnight and Paper (one dark, one light).
- **Backdrops for the Island:** white, black, a high-frequency checkerboard, a busy photo-like noise pattern, and a bright amber gradient (`review/swatches.py` makes them in code). The Island is composited over each one.
- **Island states:** Minimal, Compact (short and long glance), Peek (media and phone), Expanded (each module).

### 7.2 Checks (`review/checks.py`)

| # | Check | Pass condition |
| --- | --- | --- |
| C1 | **Opaque interior** | For solid material, at least 99.9% of the pixels inside the Island's shape are fully opaque. For glass, the interior alpha is at least `glass_opacity` minus 0.01 everywhere. |
| C2 | **Window equals shape** | The Island window's rectangle equals the shape's bounding box within 1 px in every state; the pixels outside the rounded shape's corners are fully transparent. |
| C3 | **Backdrop independence** | The text-bearing area of the Island looks the same (mean colour within 6 levels per channel) over all five backdrops when solid; over glass at least 0.72, the text's measured contrast against the sampled background stays at least 4.5. |
| C4 | **No clipping** | No label, button or chip draws outside its parent's rectangle; every single-line text fits its widget or is deliberately ellipsised (the widget reports `text_fits()` or `is_elided()`). |
| C5 | **No overlap** | No two interactive or text widgets with the same parent have intersecting rectangles. |
| C6 | **Readable pixels** | For every text item, the contrast between the text colour and the colour sampled behind it in the render is at least 4.5 (3.0 for 20 px and larger). |
| C7 | **Hit areas** | Every interactive widget is at least 28×28 (Studio) or 32×32 (Island) at 100%. |
| C8 | **Focus ring** | Tabbing to each interactive widget changes at least 40 of its border pixels toward `accent`. The tab order is listed in the report and matches the visual order (left to right, top to bottom). |
| C9 | **Tokens only** | A grep of the files named in R30 finds no colour literal or raw size. |
| C10 | **Looks validate** | All eight looks pass `validate` with zero rejections; the report lists any auto-fix. |
| C11 | **Idle cost** | While the Island is collapsed and idle, every active timer has an interval of at least 1000 ms (timers are created through one helper that records them). |
| C12 | **Build time** | Each page or Island state is built and painted in under 250 ms offscreen (a guard against runaway work). |
| C13 | **Large text** | At 125% fonts, C4, C5 and C7 still pass and no horizontal scroll bar appears. |
| C14 | **Settings safety** | A corrupt or partial settings file and a corrupt look file leave the app on defaults with one log line (R39). |

### 7.3 Outputs

- `tools/ui_review.py` writes to the directory given by `--out` (for committed review images: `docs/redesign/review/M<number>/`): one **contact sheet** PNG per group (for example `looks_1.0.png`, `island_states_1.25.png`) with every cell labelled (page or state, look, scale), `swatches.png` (every look's roles with their contrast ratios and a pass/fail mark), and `report.json` (every check, widget names and rectangles for failures, auto-fixes, timings).
- Images are converted to at most 256 colours and at most 1600 px wide with Pillow, so one milestone's images total at most 3 MB (R33). If the limit would be exceeded, reduce the number of cells, never the checks.
- Exit code: 0 when all checks pass; non-zero otherwise (unless `--report-only`).
- **CI:** a step in the `windows-server` job runs `python tools/ui_review.py --ci` (scales 1.0 and 1.5) unless the milestone changes the Island or theme, or is M31, M32 or M33, in which case it runs the full 1.0, 1.25 and 1.5 matrix. The step has an eight-minute timeout, writes phase timings to `report.json`, uploads that folder as the artifact `ui-review`, and fails the job on a check failure (A-4). The committed copy under `docs/redesign/review/` keeps the full matrix, including large text. Windows are reused per scale; all checks still run on the rendered images.
- The harness has its own tests (`tests/test_review_harness.py`): C1 and C2 must **fail** on a deliberately broken fixture window (translucent with a transparent child, and an oversized window). A check that cannot fail is a defect.

### 7.4 What the harness cannot judge

Beauty, taste, animation feel and behaviour on a real screen. The owner's manual checklist at the end of each milestone covers these. The builder must never claim a milestone is accepted (PLAN.md).

## 8. Milestones M27 to M33

**Start point.** Branch from **`main` after PR #3 has been merged**. Open PR #3 changes `ui/app.py`, `launcher.py`, `PLAN.md` and the installer, so branching from the older `main` would conflict and drop M14 to M26. If the owner decides not to merge PR #3 first, the owner edits this paragraph to name the branch to start from. Each milestone: branch `redesign-m<number>`, one PR, the owner views the review images and merges before the next starts.

For every milestone: update PLAN.md's status table and changelog with the next free C-number; update `docs/redesign/PROGRESS.md`; run the whole test suite; run the harness; list in the PR what was **not** verified on a real PC.

### M27: Hotfix and the harness

**Goal:** the app stops being broken, and the builder can see.
**Steps**
1. `launcher.py`: the `--studio` branch calls `studio_main` with `sys.argv[1:]` minus `--studio`. `padstudio/__main__.py` accepts `--studio` (no-op), `--island`, `--page <id>`, `--headless`, `--selftest`. Test the launcher's dispatch for `--studio`, `--island` and no flag, and that the tray's "Open padstudio" command line parses.
2. **Island hotfix (temporary, replaced in M32):** paint an opaque rounded `island` background behind the existing content; make the window exactly as large as its content; remove the invisible area. Use fixed colour constants **only in this file**, marked `# REPLACED IN M32`.
3. `docs/redesign/INVENTORY.md`: list every feature, setting and loopback command that exists today, with the test that proves it. Write **characterization tests** for the phone's `desk` commands and the Studio's tools and scenes before M29 moves them (R35).
4. The harness (Section 7) with C1, C2, C4 to C7, C11, C12, its self-tests, `tools/ui_review.py`, fixtures, and the CI step (A-4). Run it on the hotfixed Island and the old Studio; commit the images.
5. `docs/redesign/PROGRESS.md` (Section 10), the reference-file check (Section 0 item 3).
**Tests:** launcher and argument tests; characterization tests; harness self-tests; the existing suite.
**Owner acceptance:** `PadRemote.exe --studio` opens the Studio; the Island has a solid background on a light and on a dark wallpaper and does not block clicks on windows under it; the review images show the Island's states.
**Not in scope:** any visual redesign.

### M28: Theme engine (pure logic)

**Steps:** build everything under `core/theme/` and `data/looks/` as in K1 and Sections 6.1 to 6.4; add `settings_version` 2 and the `look_*`, `ui_*`, `island_*` keys with defaults and an idempotent migration (A-3); strings for validator messages.
**Tests (all pure, run on any OS):** hex parsing; contrast of known pairs; `adjust_for_contrast` reaches targets and returns `None` when it cannot; every validator rule has a pass case, a fix case and a reject case; `generate_from_accent` output passes `validate` for 200 random accents in dark and in light mode; roundness table values; `resolve` with each override; import caps (size, colour count, a URL in a value, a malformed colour); import and export round trip; all eight looks load and validate with zero rejections; `build_qss` returns a string containing no unresolved placeholders; migration runs twice with the same result; a corrupt settings file falls back to defaults.
**Harness:** `swatches.png` for all eight looks (colour roles with ratios).
**Owner acceptance:** the swatch sheet looks like eight sensible palettes; every pair shows a pass.

### M29: Kit, services, icons, theme manager, desk controller

**Steps**
1. `ThemeManager` (6.11) and `ui/metrics.py`, `ui/strings.py`.
2. `ui/services/`: `ipc_worker.py` (one worker thread, a queue, timeouts, results as signals), `hub.py` (polls `status`, `now`, `media` and system data **only while a consumer is visible**, publishes an immutable `Snapshot`), `models.py`, `demo.py` (fixed demo data for previews and the harness).
3. Vendor the Lucide subset (A-2): the nine sidebar icons plus those the modules need, at most 40 files, with `LICENSE-lucide.txt`; `Icon` component.
4. The kit components of 6.6 with a **kit gallery** page reachable only through the harness (`--only kit`).
5. Move the phone `desk` executor to `core/desk_controller.py` with no UI imports, run on a worker thread; the window object only forwards. All characterization tests from M27 still pass unchanged.
6. `ui/app.py` shrinks as code moves out.
**Tests:** ThemeManager with a fake `QApplication` offscreen (apply, undo, rejected apply, settings watch loop guard); hub and worker with a fake IPC client (timeouts do not block; polling stops when hidden); desk controller tests; kit components' accessible names and sizes.
**Harness:** kit gallery in Midnight and Paper at three scales; C4 to C8, C11.
**Owner acceptance:** the kit gallery sheet shows every component in every state (normal, hover, focus, disabled) in two looks, and none looks broken.

### M30: Studio shell and the first pages

**Steps:** `shell/window.py`, `sidebar.py`, `router.py`, `pages.py`, `single_instance.py`; `winapi/windowstyle.py` (dark title bar attribute with the Windows 10 and 11 variants, no-op elsewhere) and `winapi/osinfo.py` (build number); the Home and Phone pages (6.7); the other five pages wrap today's controls unchanged (R35); window geometry and last page memory; `--page`; the connection `Pill` from the hub.
**Tests:** router (page factory runs once, `on_show` and `on_hide` order); single instance (second launch raises the first); geometry persistence; `--page` for each id; Home with each hub fixture (connected, waiting, absent, missing sources); the existing suite plus all characterization tests.
**Harness:** every page at three scales and large text in Midnight and Paper.
**Owner acceptance:** the Studio has a sidebar like the mock-up, Home and Phone are complete and use real data, nothing that worked before is missing, and the other pages still work.

### M31: Looks page

**Steps:** `IslandPreview` stub (draws the Peek card from tokens; the real Island view reuses it in M32), `pages/looks.py` as in 6.8, `Toast` with Undo, custom look save, delete, import and export, the eight looks wired in.
**Tests:** applying each look through the page changes `look_id` in settings; undo restores; Acrylic is disabled; a rejected import changes nothing and shows a message; custom looks persist across a restart; a corrupt custom look file is skipped with one log line.
**Harness:** the Looks page with each of the eight looks at three scales; large text; the preview banner compared with `looks-page.png` by the owner.
**Owner acceptance:** the page matches the mock-up's layout and feel without its defects (2.3); switching looks changes the Studio at once; Undo works; the three controls change the preview.

### M32: Island v2

**Steps:** `island/state.py` and `geometry.py` (pure, with the full state machine and the size table); `surface.py`, `view.py`, `window.py`, `controller.py` (animation with `QVariantAnimation` on the rectangle and radius together, easing curves, reduced motion); modules `phone`, `now`, `system` (K4); `winapi/fullscreen.py` (`SHQueryUserNotificationState`, with a fake) and `winapi/animations.py` (the Windows "show animations" setting); the Island process reads theme and settings and watches the settings file (D8); `island/preview.py` shared with the Looks page; the hotfix from M27 is deleted; the tray and `--island` start the new window.
**Tests:** every state transition and timing in the pure state machine (including interrupts, `pad_active`, `fullscreen`, tie-breaks); module `glance`, `priority`, `peek` for each fixture; geometry table at scales 75, 100, 150; the old Island's behaviours from INVENTORY.md.
**Harness:** C1 to C3 over all five backdrops for every state and every look, three scales; C11 idle timers; the Peek card compared with the mock-up by the owner.
**Owner acceptance:** on the owner's real PC with another island app turned off: the Island is a clean pill, opens and closes smoothly, shows the phone, music and system modules, stays readable over a bright and a dark wallpaper, does not take focus or block clicks, and hides for a fullscreen game or video.

### M33: Island page, clean-up and wrap-up

**Steps:** the Island page (6.10) with live preview and all `island_*` settings; shrink `ui/app.py` below 100 lines (R36); remove dead code; README section "Studio and Island" with the owner's manual checklist; `docs/redesign/PROGRESS.md` final entry; list everything deferred in "Found, not fixed" and in Section 9.
**Tests:** every setting changes the Island within two seconds; module order and enable rules; the complete suite, the characterization tests and the full harness.
**Harness:** full run at three scales, large text, all looks; the final images in `docs/redesign/review/M33/`.
**Owner acceptance (manual checklist, numbered, OK or error text each):**
1. Start the server and the Island; the Island appears top centre. 2. Click it: it expands; tabs Phone, Now, System work. 3. Play music; the Peek card appears on a track change, not while the pad is in use. 4. Pair a phone with the Studio's Phone page. 5. Switch all eight looks; each is readable. 6. Change accent, material and roundness; undo; save a custom look; import and export it. 7. Island page: scale, idle style, hover mode, module order. 8. Fullscreen a video: the Island hides and returns. 9. Check at 100% and 125% display scaling and with a second monitor. 10. Move the pointer with the phone: no jitter change.

## 9. Reserved for Part 2 (do not build in Part 1)

**M34 and up**, in the owner's priority order after Part 1 is accepted: Island positions on every edge, per-monitor choice and drag-to-place with lock; reveal on edge touch, hide over chosen apps, hide from screen capture, and detection of another island at the same spot; real backdrop blur and the Acrylic material with Windows 10 fallbacks (1803 or newer for blur, solid below), and rounded corners drawn on both Windows versions; album-art and wallpaper accents (`accent_source`); redesign of Widgets, Wallpapers, Tools (cards with status chips), Scenes (with looks) and Settings pages; desktop widgets on the wallpaper layer; Island modules for timers, clipboard and shelf, scenes and quick controls; launcher; gaming mode; privacy dots; theme gallery with one-click install; auto-revert prompt for looks that change Windows itself; the phone's Desktop tab redesign (Android) with scene chips, a look gallery and grouped tool cards; a Windows 10 and Windows 11 test matrix; a first-run onboarding flow.

## 10. Documents and the pull request

- **`docs/redesign/PROGRESS.md`:** one entry per milestone: date, milestone, branch, what was done, files, tests added, harness result (pass counts and the artifact name), **Found, not fixed**, and "Not verified on a real PC". Newest first.
- **`docs/redesign/INVENTORY.md`:** from M27; updated whenever a feature moves.
- **`docs/redesign/review/M<number>/`:** the committed contact sheets and `report.json` (R33).
- **PR description:** what the milestone built (a paragraph); the files; the tests and results; the harness result and where the images are; settings or approval items used (A-numbers); any workflow or dependency change; known issues; **a numbered manual checklist for the owner**, each step answerable with OK or the error text; a clear list of what is **not** verified.
- Never mark a milestone "Accepted"; only the owner does. You may write "Code complete, waiting for the owner's check".

## 11. Risks and fallbacks

| Risk | Fallback |
| --- | --- |
| The offscreen render differs from a real screen (fonts, DPI, DWM) | The owner's manual checklist is mandatory; the harness reports which fonts were found. |
| Segoe UI Variable is missing on a Windows 10 PC | The font stack falls back to Segoe UI or Arial; the harness C4 and C13 run with the fallback font too. |
| The dark title bar attribute differs between Windows builds | `winapi/windowstyle.py` tries the documented variants by build number and does nothing if none applies; the Studio still works with a light title bar. |
| Qt Widgets drawing is slow on large looks grids | Cache look thumbnails as `QPixmap`; C12 keeps the budget honest. |
| The Island steals focus or blocks games | Flags in 6.9 plus C2; if the owner reports it, ship a "Disable the Island" toggle on the Island page before anything else. |
| PyInstaller misses new data files (looks, icons) or QtSvg | `build_exe.bat` adds the data folder and the build step lists it (A-4); the CI layout check fails if `data/looks/midnight.json` is missing from the onedir output. |
| PR #3 is not merged when M27 starts | Section 8 start point: the owner names the base branch. |
| The owner's other island app still sits at the top centre | The owner turns it off while testing (Section 0); Part 2 detects it. |

## 12. Approvals needed (defaults apply unless the owner edits this section)

| ID | What | Why | Default |
| --- | --- | --- | --- |
| A-1 | Add the phone's last measured delay to the loopback `status` reply so the Studio pill can show it ("Phone connected, 40 ms") | F8: the PC does not measure it today; this changes the loopback protocol | **no** (the pill shows no number) |
| A-2 | Vendor a subset (at most 40 files) of the Lucide icon set (ISC licence) in `padstudio/data/icons/` | D5 | **yes** |
| A-3 | New settings keys (K5) and the `settings_version` 2 migration | R39 | **yes** |
| A-4 | CI and build changes: the harness step and the `ui-review` artifact in the `windows-server` job; `build_exe.bat` and the layout check include the new data folders and QtSvg. No change to `release.yml`, signing or pinned versions. | M27, M32, R33 | **yes** |
| A-5 | Island defaults stay (open on click, close delay 600 ms, offset 8 dp, top centre); hover delay 150 ms and the module list become options | D11 | **yes** |

**Stop and ask the owner** if any of these arises: a need for a new package; a change to the pointer path, the pairing protocol or the QR format; a change to `release.yml` or signing; a Windows-only API without a Windows 10 fallback; a check in the harness that seems wrong; a conflict between this plan and PLAN.md or PLAN-DESKTOP.md.

