# PadRemote Studio & Island: Design Research and Direction

Research date: 12 December 2026. Purpose: give a planning session (and then Copilot) a clear picture of what good Dynamic Island apps and Windows customization tools look like, so the PadRemote Studio and Island can be designed to match, with themes that are easy to change.

**How to use this document.** Sections 1–2 are evidence (what exists, what users get). Sections 3–7 are design direction: where a number or choice is my proposal and not a quote from a source, it is marked *(proposal)*. Section 9 records the owner’s decisions and the recommended reference apps. Section 10 lists the sources.

## 0. What went wrong in the current build (fix first)

The first build was judged only by CI, which cannot see how an interface looks. Real-PC testing found:

- The expanded Island renders with no background on most of its surface. Text from windows behind shows through, tab labels overlap other text, and there are large empty boxes.
- `PadRemote.exe --studio` fails with "unrecognized arguments" because the launcher passes the flag through to the padstudio parser. The tray's "Open padstudio" uses the same call.
- The pairing flow and the pill itself work.

Lesson for the plan: every UI milestone needs a visual acceptance step with screenshots at 100%, 125% and 150% display scaling, not only unit tests.

## 1. What already exists (the competition)

### Windows Island apps

| App | Notable features | What to learn |
| --- | --- | --- |
| Notchify | Notch hub for notifications, media and widgets; clipboard history; drag-and-drop file tray; notification panel with swipe-to-dismiss and stacking | Notifications and file trays are expected. Windows does not wrap other windows around third-party islands, so content can be covered. |
| Dynamic Edge (launched Sept 2026) | Native WinUI 3, not Electron; media, clipboard, app and folder launcher, timers, volume; dock to top, left or right; multi-monitor; global hotkey | Docking to any edge and being native are selling points. |
| NotchPixel | Native, sits near 0% CPU idle; hover opens a card: now playing with lyrics, pinned clipboard history, send files to phone by QR, FPS/CPU/GPU strip in games, one key to mute the mic | The maker rejected "just a shape or a heavy web view". Idle cost matters. |
| Isle Notch | Closed state is a small pill with a little face; music with art, per-app volume, clipboard, timer/pomodoro/calendar, notes, files and shortcuts, Wi-Fi/brightness/night light, battery | Personality in the closed state; modules the user turns on. |
| Quiera (open source) | Synced lyrics, meetings with a Join button, timers, Spotlight-style launcher, notifications, quick controls, file shelf that sends to phone, AI coding agent approvals | An Island can be a home for approvals and quick decisions. |
| WinOrbit | Island with live activities on any screen edge; control centre with 12 quick toggles and volume by app; 13 glass widgets; clock with 17 skins; Alt+Space launcher; glass effect works over Wallpaper Engine and Lively; no telemetry | Closest to what PadRemote wants: island + widgets + control centre + glass. |
| Atoll (Windows) | Hides from screen capture, glass turns solid while recording; "lock in place"; hide over chosen apps; FPS in games; smoothness report; many media options | Mature behaviors: fullscreen and recording awareness, accidental-drag protection, diagnostics. |
| WinIsland | Glow and waveform take the dominant colour of the album art; interactive seekbar; click art to open the player | Dynamic colour from content is the signature polish. |
| Windhawk mod (devcode90) | Real blur or acrylic with adjustable see-through amount; dashboards for media, calendar, weather, game overlay, idle view, hardware monitor; themes; camera and microphone privacy indicators | A theme picker and privacy indicators are on the wish list of users. |
| DynamicWin | Media controller, widgets, file tray that works like a clipboard | Baseline feature set. |
| Rainmeter "Dynamic Island" widget (2022) | Only changes when the user right-clicks it and picks a data type | Why people want a real one: it should change by itself. |

### macOS notch apps (the design benchmark for polish)

NotchNook is positioned as a functional control centre and file hub (lightweight, many features, recently also following AI coding sessions). Alcove is positioned on appearance: fluid animations, an iPhone-like feel. Boring Notch is the free music-centred option with a visualizer. Reviewers describe Alcove as the most polished and native-looking.

**Takeaway:** the market splits into *functional hubs* and *beautiful animation*. The best apps need both, and none of the Windows apps found combine a hub, deep themes and a phone remote.

### Customization suites (the "change your whole desktop" side)

- **Seelen UI:** a theming engine that reaches every shell surface (colours, fonts, borders, animations); tiling window manager; desktop widgets on the wallpaper layer; custom flyouts that replace volume and brightness; dock; scriptable toolbar; start menu; Alt+Tab switcher; per-monitor or per-workspace wallpaper collections; Rofi-style launcher. It adds a layer and does not modify system files.
- **YASB:** status bar styled with a CSS-like stylesheet and a config file with validation; blur, animation, rounded corners, opacity; large widget list (media, control center, notifications, pomodoro, audio visualizer, system stats, Komorebi workspaces); **Themes Manager with one-click install** from a website.
- **Rainmeter:** skins grouped into "suites" that share one look (clock, weather, system monitor, music). Reviewers now judge a skin by how well it fits a whole setup with the wallpaper, icons and taskbar. Frosted-glass and minimal-clock skins are popular; sci-fi HUD skins are the loud end.
- **Wallpaper Engine and Lively:** live wallpapers that pause for fullscreen games (Wallpaper Engine can pause per monitor, stop completely, follow app rules and pause on battery); audio-reactive wallpapers; slideshows and playlists; community sharing (Workshop).

## 2. Patterns that show up everywhere

1. **Three presentation sizes.** Apple's Live Activities define compact (a leading and trailing element that read as one piece of information), minimal (a tiny form when two activities share the space) and expanded (opened by touch-and-hold). Windows apps copy this with hover-to-expand.
2. **One glanceable thing in the collapsed state.** Everything else lives in the expanded card.
3. **Media is the hero module**, usually with art, dynamic colour, seekbar and lyrics.
4. **Utility modules that recur:** clipboard history, file shelf, timers/pomodoro, launcher, per-app volume, quick toggles, calendar, notes, weather, system stats.
5. **Awareness of context:** hide for fullscreen games or chosen apps, show FPS in games, hide from screen capture, privacy dots for camera and mic.
6. **Native feel and low idle cost** are repeated selling points.
7. **Themes are shared as packs** with one-click install (YASB), and good suites keep every component visually consistent.

## 3. Island design direction

### States *(adapted from Apple's three presentations)*

- **Hidden / ambient:** tiny dot or nothing; shows when something happens.
- **Compact pill:** one status. Left slot: icon or album art. Right slot: one short value (track name, timer, "Phone connected"). The two read as a single message.
- **Minimal:** a circle, about 28 px *(proposal; Apple uses a 28 pt circle for tight spaces)*, for when two things are active at once or the screen is small.
- **Expanded card:** opens on hover (after a short delay) or click. Height changes with content. Tabs or a swipeable row switch modules.
- **Full panel (Studio):** the separate window for settings, themes and the tool hub. The Island is not a settings app.

### Behavior rules

- Never take keyboard focus. Never move the pointer.
- Hover intent delay about 150 ms before opening; collapse about 400 ms after leaving *(proposal)*.
- Collapsed idle CPU near zero; no embedded web view.
- Auto-hide over fullscreen games and chosen apps; optional slim FPS strip.
- Lock-in-place option so it cannot be dragged away by accident.
- Dock to top (default), left or right; per-monitor choice.
- Hide from screen capture by default while recording; show a clear setting.
- Camera and microphone privacy dots.
- Do not add elements whose job is to draw attention to the Island (Apple's own guidance).

### Starting sizes at 100% scaling *(proposal)*

- Compact: 200–260 wide × 34 tall, fully rounded ends.
- Minimal: 28–32 circle.
- Expanded: 380–460 wide × 140–220 tall; corner radius 24–28; inner cards use a smaller nested radius (12–16).
- All sizes must scale with Windows display scaling (test 100, 125, 150, 200%).

### Motion *(proposal)*

- Open and close with a spring of 220–320 ms; content cross-fades in about 120 ms.
- One orchestrated motion at a time; reduce or remove animation when Windows animations are off.
- Real-time elements (seekbar, waveform) animate only while visible.

### Customization (owner requirement: the Island must be highly customizable)

Every item below is a setting in Studio with a live preview, and the phone can switch between saved profiles. Defaults match the current build: top centre, dark pill.

- **Position:** any screen edge (top is the default; left, right, bottom), alignment (centre, left, right), X/Y offset, per-monitor choice, drag with a lock option.
- **Size:** overall scale (for example 75–150%), compact width, and expanded size presets (small, medium, large).
- **Shape:** pill, rounded rectangle, notch-style flat edge against the screen top, circle for the minimal state.
- **Visibility:** always on, auto-hide, reveal when the pointer touches the edge, show only when active, hide over chosen apps and fullscreen.
- **Modules:** choose which appear, their order, and which sit in the compact pill (left and right slots) versus the expanded tabs.
- **Priority:** a ranked list for what the compact pill shows when several things are active (for example timer, then media, then phone status).
- **Interaction:** open on hover, click or hotkey; hover delay; swipe between modules.
- **Look:** theme, material (solid, glass, acrylic), opacity, blur, corner radius, border, glow, and accent source (fixed, album art or wallpaper).
- **Motion:** animation style (spring, fade, instant), speed, and a reduced-motion switch.
- **Profiles:** per-scene and per-monitor Island settings, plus export and import of a whole layout.
- **Safety:** a Reset to defaults button, and a safe mode that brings the Island back if a layout leaves it off-screen or unreadable.

## 4. Visual language

- **Base surface:** solid near-black or tinted dark by default (best legibility over any wallpaper), with an optional glass mode. Windows guidance: Mica is for base layers and tints with the wallpaper; **Acrylic is for transient surfaces such as flyouts**, which fits an Island that appears and disappears; Smoke is for modal dimming. Use real Windows backdrop materials, with an opacity slider, and fall back to solid when unavailable.
- **Geometry:** progressive rounding and nested radii; consistent gutters. Avoid customizing borders and shadows in ways that stop Windows from rounding corners.
- **Elevation:** a base layer, then cards, then pop-ups. Soft shadow only where something floats.
- **Colour:** one accent. Pull a dominant colour from album art or the wallpaper for the glow and progress bar (WinIsland does this). Keep contrast at 4.5:1 for text.
- **Type:** one UI family; sizes from a small fixed scale (about 11, 13, 15, 20, 28). Tabular figures for timers and stats.
- **Icons:** one set, one stroke weight. Windows icons favour softer geometry.
- **Light and dark:** follow the system or force one. Never let a panel fall back to transparent.
- **Accessibility:** keyboard navigation inside the card, visible focus, screen-reader names, reduced-motion and high-contrast modes.

### Windows 10 support (owner requirement)

Windows 10 and Windows 11 must both work, so the look cannot depend on Windows 11 materials.

- **Backdrop:** Mica is a Windows 11 material. On Windows 10, a Windows Island project’s notes say real blur needs version 1803 or newer and older builds stay opaque. Plan a fallback chain: Windows 11 backdrop, then Windows 10 blur, then solid.
- **Corners:** Windows 11 rounds windows by default; Windows 10 does not. Draw the Island’s own rounded shape on both so they look the same *(proposal)*.
- **Modules declare a minimum Windows version.** An unsupported module hides itself and says why; nothing silently fails.
- **Do not rely on Windows 11-only shell features.** Rainmeter, Wallpaper Engine, Lively, Seelen UI and YASB list Windows 10 support, so the Tool Hub can keep both.
- **Test matrix:** Windows 10 and Windows 11, each at 100%, 125% and 150% scaling, in light and dark.
- **To verify:** the planner should confirm the media, audio and notification APIs on Windows 10; I have not checked each one.

## 5. Theme system (the part the owner cares most about)

### What a theme is

A theme is a small, validated file (JSON) made of **tokens**, applied to every surface: Island, Studio window, widgets, flyouts, and the phone's Desktop tab.

- **Colour roles:** background, surface, surface-raised, text, text-muted, accent, success, warning, danger, glow.
- **Material:** solid / glass / acrylic; blur amount; opacity; noise.
- **Shape:** radii (small, medium, large, pill); border width and colour.
- **Type:** font family, sizes, weights.
- **Motion:** duration scale, spring strength, on/off.
- **Density:** compact, normal, roomy spacing.
- **Per-surface overrides:** only where a surface truly needs them.
- **Meta:** name, author, version, preview image, minimum app version.

### How users change themes

1. **Gallery** of theme cards with a live preview of a real Island and widget set, not a flat swatch.
2. **Instant apply** with an **auto-revert prompt** ("Keep this theme? Reverting in 10 s") for changes that touch Windows itself.
3. **Editor** with a handful of controls (accent, material, roundness, density), plus an advanced token view.
4. **Auto palette from wallpaper** (a Mica-like tint).
5. **Import and export** a theme file; **one-click install** from a link, as YASB does.
6. **Per-scene theme:** a Scene (below) can carry its own theme.
7. **Schedules:** day/night, or when a given app is in front.
8. **Validation:** broken themes are rejected with a plain message, never half applied.
9. **Phone control:** theme cards on the Android Desktop tab; tap to switch.

### Starter themes *(proposal; each must look good, not just exist)*

- **Midnight:** OLED black, one accent; the safe default.
- **Frost:** acrylic glass with a soft white border.
- **Paper:** light, warm neutral, soft shadows.
- **Terminal:** dark green-on-black, monospaced, sharp corners.
- **Aurora:** dark with an accent that follows album art or wallpaper.
- **Mocha:** a muted pastel dark scheme in the style of the popular Catppuccin palette.
- **Contrast:** high-contrast accessibility theme.

### Theme quality guarantee (owner requirement: a good theme however it arrives)

Built-in, custom and imported themes must all look good, so quality is enforced by the app and not left to the theme author.

- **Built-in themes** are designed by hand and reviewed as screenshots in every Island state and at every scale.
- **A validator checks every theme before it is applied:** text on surface at least 4.5:1 contrast, accent at least 3:1, minimum opacity for glass so text stays readable, minimum sizes and radii, and a fallback font. A failing value is corrected automatically or rejected with a plain message; a theme is never half applied.
- **Pick one colour, get a full theme.** A generator builds a coherent palette (surface, raised surface, text, muted text, accent, glow) from a single accent colour, so a user cannot make an unreadable theme by accident *(proposal)*.
- **Smart glass:** when the wallpaper behind a glass Island is too busy or too bright to keep text readable, the Island raises its opacity or goes solid *(proposal)*.
- **Preview, auto-revert and Reset to Midnight** are always available.
- **Automated check:** CI can render each theme’s Island states to images and fail on the contrast rules, since contrast is measurable. Whether a theme is beautiful still needs a human look.

## 6. Feature catalog: what each should look and feel like

| Feature | Looks like | Behaves like |
| --- | --- | --- |
| **Now playing** | Album art left, title and artist, seekbar, dominant-colour glow; optional synced lyrics (off by default) | Works with any player through Windows media APIs; click art to open the app; art-colour peek on track change, but never while the pad is in use |
| **Scenes** | A row of chips (Work, Game, Chill, Present) in the Island and as cards on the phone | One tap applies wallpaper, theme, tool states and layout together; failure rolls everything back |
| **Wallpapers** | Thumbnail grid; per-monitor; slideshow with interval | Pause or stop live wallpapers for fullscreen and on battery |
| **Widgets** | Glass or solid tiles on the desktop layer: clock (several faces), weather, calendar, system stats, notes, timers | Snap to a grid; resize in steps; edit mode with clear handles |
| **Launcher** | Spotlight-style bar, one text field, results list | Hotkey; apps, files, calculator, quick commands |
| **Control centre** | Grid of toggles (Wi-Fi, Bluetooth, night light, focus), sliders for volume and brightness, per-app volume | Reflect real state; unavailable controls show why |
| **Clipboard and shelf** | Scroll list with pins; file tray you can drop files onto | Text only by default; private items never stored; send to phone |
| **Timers and focus** | Big digits, circular progress, pomodoro presets | Appear in the compact pill while running |
| **Notifications** | Stacked cards with swipe to dismiss | Treat as optional (Windows needs package identity and user consent) |
| **Tool Hub** | Cards for Rainmeter, Wallpaper Engine, Lively, Seelen, YASB, Zebar, komorebi, GlazeWM, Windhawk, PowerToys, Flow Launcher and TranslucentTB: detected, version, Start/Stop where documented | Never guess CLI flags; unavailable actions say why; presets for each tool |
| **Gaming mode** | Slim strip with FPS, CPU, GPU; Island hides | Auto on for fullscreen; pause live wallpaper |
| **Privacy** | Small coloured dot when camera or mic is active | Always on; cannot be hidden by themes |
| **Phone remote (PC tab)** | Same chips, cards and themes as the PC | Secure channel only; shows PC connection state clearly |

### The app window: Atoll-style shell with phone linking and settings (owner requirement)

The owner loves Atoll’s interface (the screenshot shows the Atoll Labs Mac app, "Dynamic Island on your Mac") and also likes Seelen UI and YASB. Atoll’s own readme describes the pattern to copy: hover near the notch to expand, click to enter controls, use tabs inside the island (Media, Stats, Timers, Clipboard and more), and change layout, appearance and shortcuts in Settings. It also has an onboarding flow that walks through permissions, and layout, animation and hover-behavior options. Its Minimalistic Mode is credited to Alcove.

There are two surfaces, as in Atoll, and both are themed:

- **The Island:** quick, glanceable, tabbed. Suggested tabs: Now, Phone, Widgets, Tools, Timers, Clipboard and Shelf, Scenes.
- **The Studio window:** one normal window with a sidebar, where everything is configured. It is the single place for phone linking and settings.

| Studio sidebar page | What it holds |
| --- | --- |
| Home | Live status: phone connected or waiting, latency and jitter, what is running, quick scene chips |
| Phone | Pairing QR and PIN, paired devices, connect and forget, firewall help, which remote controls the phone may use, connection quality |
| Island | Every customization from section 3, with a live preview that is the real Island |
| Looks | The gallery of ready-made looks and the theme editor (section 5) |
| Widgets | Desktop widgets: add, place, resize, per-widget options |
| Wallpapers | Static and live wallpapers, slideshow, pause rules, per-monitor |
| Tools | The Tool Hub: Rainmeter, Wallpaper Engine, Lively, Seelen UI, YASB, Zebar, komorebi, GlazeWM and others |
| Scenes | Saved combinations of look, wallpaper, tool states and layout, with triggers |
| Settings | General, Behavior, Shortcuts, Privacy and permissions, Performance, Updates, Diagnostics, About |

**First run (onboarding):** pick a look, link the phone with the QR code, choose the modules to turn on, and grant each permission with a one-line reason. The app must be useful after these four steps with no other setup.

**Coexisting with other shell tools.** The owner’s current desktop runs WinOrbit with its own island at the top centre, and the PadRemote pill overlaps it in the screenshot. The app should detect another island or bar at the same spot, warn, and offer to move or hide one of them.

### Ready-made looks (out of the box, owner requirement)

A **look** is a complete style, not only colours: a theme, an Island layout, a set of desktop widgets, and optionally a wallpaper and a bar or dock preset. The Looks page opens first-run with a live preview of each, one click applies it, and any look can be tweaked and saved as "My look". Every look must pass the theme quality rules in section 5.

| Look | Character | Roots in the research |
| --- | --- | --- |
| Midnight | OLED-black pill, one accent, minimal; the default | Alcove-style minimalism; Atoll’s Minimalistic Mode |
| Frost | Acrylic glass, soft white borders, clean clock | Rainmeter Frost Glass lineage; WinOrbit glass |
| Amber Glass | Warm amber accent taken from album art, glass cards, large clock, media card with a round play button, segmented CPU, memory and GPU bars | The owner’s current WinOrbit desktop in their screenshot |
| Paper | Light, warm neutral, soft shadows | Windows light mode |
| Terminal | Dark green on black, monospaced, sharp corners | YASB and Rainmeter HUD skins |
| Aurora | Dark, accent follows album art or wallpaper | WinIsland’s dominant-colour glow |
| Mocha | Muted pastel dark scheme | The Catppuccin Mocha theme used with YASB |
| Contrast | High-contrast accessibility look | Accessibility requirement |

What the owner’s screenshot shows and is worth keeping: a big clock with the date in small spaced capitals, a media card with a round amber play button and skip controls, stat bars drawn as short segments, glass cards with a warm tint, and a handwritten-style quote line. These are style ideas, not features to copy exactly.

Seelen UI and YASB add two more ideas to borrow: a bar or dock preset that goes with each look (YASB’s bar, Seelen’s dock and toolbar), and shareable theme packs with one-click install.

### The phone’s PC tab: what it shows today and what it should become

**Seen on the owner’s phone on 12 December 2026** (real-device test, phone paired and connected):

- The top pill shows a green dot, the PC name and the delay (40 ms), so pairing and the connection work.
- The bottom bar has five tabs: Now, Pad, Apps, Modes, PC. Their labels are small.
- The PC tab shows a plain scrolling list of ten tools: Seelen UI, YASB, Zebar, Rainmeter, Wallpaper Engine, Lively Wallpaper, GlazeWM, Komorebi, PowerToys and Flow Launcher. Each row has only a name and a **Start** button, with no icon, no status and no grouping.
- From the screenshot I cannot tell whether those tools are installed, or whether Start works for each one.

**Problems this shows**

- Every tool looks the same, so an uninstalled tool, an installed one and a running one are indistinguishable.
- The list has no scenes, looks, wallpapers, Island controls or widgets, which are the features the owner wants from the phone.
- Start is shown even for tools that have no documented way to stop, so the user cannot tell what will happen next.
- One long list with no groups or search is slow to use on a phone.

**What it should become (proposals)**

1. **Top of the screen:** the connection pill, plus the name of the active look.
2. **Scenes row** of one-tap chips (Work, Game, Chill, Present), the quickest way to change the whole desktop.
3. **Looks:** a horizontal gallery of preview cards, one tap to apply. The phone itself uses the active look’s accent colour.
4. **Island card:** show or hide, dock position, profile, and the main toggles from section 3.
5. **Wallpapers:** a thumbnail grid with slideshow and pause controls.
6. **Tools, in groups, as cards:**
   - Wallpapers: Wallpaper Engine, Lively, Rainmeter.
   - Shells and bars: Seelen UI, YASB, Zebar.
   - Window managers: GlazeWM, Komorebi.
   - Launchers and utilities: PowerToys, Flow Launcher.
7. **Each tool card shows:** an icon, the name, a status chip (Not installed, Installed, Running), and one main button that matches the state: Start, Stop, or Install on PC. Where a tool has no documented stop command, show "Running" and say to stop it on the PC, never a button that does nothing.
8. **Not-installed tools** sit in a collapsed "Available to install" group. Installing goes through the PC’s on-screen confirmation.
9. **Feedback:** Start shows a spinner, then Running, or an error that says why in plain words.
10. **Touch size:** buttons at least 48 dp, readable tab labels, search once the list passes about ten items.

**Acceptance checks for this screen (real phone)**

- A tool that is not installed never shows a plain Start button.
- Starting and stopping a tool updates its status chip within a few seconds.
- A scene applies the look, wallpaper and tool states together, and a failure rolls all of it back.
- The screen looks correct at the phone’s default and largest font sizes.

## 7. Performance and safety guardrails (carry into the plan)

- Idle cost near zero; measure it and write the number down. Avoid web views.
- Pointer hot path untouched; jitter must not regress.
- Pause or hide for fullscreen apps and recording.
- Every system change goes through the journal with rollback; create a restore point before first use of risky features.
- Defaults off for anything that talks to the internet (lyrics, weather, updates).
- Third-party tools are launched and controlled only through documented interfaces.
- No telemetry. Diagnostics export is manual.
- Include a "smoothness report" (frame times, display scale, power mode) so users can attach it to bug reports.

## 8. Suggested build order *(proposal)*

1. **Fix and prove the Island:** opaque expanded card at all scales, working `--studio`, screenshot acceptance at 100/125/150%.
2. **Theme engine v1:** token file, three starter themes, live preview, auto-revert, import/export.
3. **Media and glance modules:** now playing with art colour, timers, clipboard and shelf, quick controls.
4. **Scenes with themes** and the phone Desktop tab matching the PC.
5. **Widgets on the desktop layer** with edit mode.
6. **Tool Hub presets** for Rainmeter, Wallpaper Engine, Lively, and then tiling tools.
7. **Gaming mode, privacy dots, launcher.**
8. **Theme gallery with one-click install.**

Each step should end with: automated tests, a real-device checklist with screenshots, and an owner sign-off.

## 9. Owner decisions (12 December 2026) and reference apps

The owner’s answers are below, followed by a recommendation for the reference apps, chosen from the research because the owner could not recall the name of the app they liked.

| Topic | Decision | Effect on the plan |
| --- | --- | --- |
| Audience | Personal use and friends | No store release. Share by direct download. Keep telemetry off. Code signing is optional. |
| Dock position | Customizable; default is the current one (top centre) | Position, edge and monitor are settings (see Customization in section 3). |
| Island | Highly customizable | Customization is a core feature, not an add-on. |
| First modules | Not decided | Suggested start: media, timers, clipboard and shelf, scenes. All must be switchable on and off. |
| Themes | A good theme however it arrives | Validator, palette generator and smart glass (see Theme quality guarantee in section 5). |
| Windows versions | Windows 10 and 11 | See Windows 10 support in section 4. |
| Reference app | Atoll (owner’s pick from screenshots), plus Seelen UI and YASB | See the recommendation below. |

### Recommended reference apps

No single app covers what PadRemote wants, so use a small set, each for one purpose. These come from the apps’ own pages and reviews; I have not run them, so look at screenshots before the planner copies anything.

1. **WinOrbit: the scope reference.** An Island plus a control centre with 12 toggles and per-app volume, 13 glass widgets and a launcher, with glass that works over Wallpaper Engine and Lively and no telemetry. It is the closest to "Island, widgets and themes in one app".
2. **Alcove (macOS): the polish and motion reference.** Reviewers call it the most polished and native-looking notch app, built around fluid animation and an iPhone-like feel. Use it to judge how the Island should open, close and morph.
3. **Atoll (Windows): the behavior reference.** Lock in place, hide over chosen apps, glass that turns solid while recording, FPS in games, and a smoothness report.
4. **NotchPixel and Dynamic Edge: the performance and docking reference.** Near-zero idle CPU and native rendering (NotchPixel); docking to top, left or right and multi-monitor (Dynamic Edge).
5. **Seelen UI and YASB: the theming reference.** Theme engines that reach every surface, and YASB’s one-click community theme install.

**Owner update, 12 December 2026:** the owner says they love Atoll’s interface, and that Seelen UI and YASB are also good. That makes **Atoll the primary reference for the app’s interface and shell** (item 3 above is demoted to behavior detail), with Seelen UI and YASB as the references for bars, docks and theming. Two products share the name: the Mac app from Atoll Labs, shown in the owner’s screenshot, and a separate Windows project. The planner should look at the Mac app’s screens first, since that is what the owner saw.

What PadRemote adds that none of them has: the phone as a remote control for scenes, themes and tools, over a paired and encrypted connection.

**If the owner wants to find the app they liked:** compare screenshots of WinOrbit, Dynamic Edge, NotchPixel, Isle Notch and Quiera, which are the Windows apps found in this research, and name the one that matches.

## 10. Sources

- Windows Central: Notchify articles (Aug 2026), windowscentral.com
- Product Hunt: NotchPixel, Dynamic Edge, Isle Notch, Quiera launch pages
- Clubic: Dynamic Edge article, clubic.com
- SourceForge: WinOrbit project page
- GitHub: Fuwni/dynamic-island-windows (Atoll) releases; devcode90/Dynamic-Island-for-Windows; FlorianButz/DynamicWin
- AlternativeTo: WinIsland, NotchNook, Boring Notch pages
- BetaNews: Rainmeter-based Dynamic Island widget (2022)
- Apple Developer: Human Interface Guidelines, Live Activities; ActivityKit documentation; WWDC23 session 10184
- Mac Observer, MacUpdate, SlashGear: notch app comparisons
- GitHub: eythaann/seelen-ui; seelen.io docs summaries (PositionIsEverything, TechBloat, Korben)
- GitHub: amnweb/yasb and its wiki
- Rainmeter roundups: Beebom, RankRed, TechRT, Laptops251, Technical Ustad
- Wallpaper Engine (Steam store, wallpaperengine.io, community FAQ); Lively Wallpaper GitHub and Chocolatey pages; Sucrose Wallpaper Engine (Microsoft Store)
- Microsoft Learn: Windows 11 design principles, signature experiences, Materials in Windows 11, best practices
- Wikipedia: Fluent Design System

Note: several figures above (hover delays, pixel sizes, motion timings) are starting proposals, not measurements from any source. The tools' feature lists come from their own pages and launch posts and have not been tested by me.
