# PadRemote Windows App: Improvement, Island and Desktop Studio Plan

Companion to PLAN.md · Builder: GitHub Copilot (coding agent) · Version 2.1 · 11 Dec 2026

## 0. How to use this plan

1. This file is saved as `PLAN-DESKTOP.md` next to `PLAN.md`. It continues the milestone numbering (**M11 to M26**) and uses the next available C-number entry. Section 2 rules 1–14 of PLAN.md, its change workflow and its status table still apply.
2. Implementation may span multiple milestones in one code PR branch when the user explicitly chooses continuous execution. The status table records the final milestone state, not a separate PR per milestone.
3. **Do not start M11 until M5, M6, M8, M9 and M10 are accepted.** "Accepted" means: the CI build is green **and** you tested it on your phone and PC. Two half-tested layers make bugs hard to place. Also fix the current QR and tray problem first (the server shows no QR window and no tray icon); M12 builds on that code.
4. Every protocol or behaviour change in this plan needs your approval first, one at a time (as C-18 did). Section 12 lists them.
5. Section 4 replaces any local Android tooling: **no Android Studio, no Gradle on your PC, no emulator.** Everything is built and tested by GitHub Actions.

## 1. Decisions this plan makes

1. **Studio is a separate process.** All customization work (wallpapers, registry, third-party tools, installs) runs in a new `padstudio` process. The pointer path in `padserver` is not touched. Smooth movement is the product; nothing here may cost it.
2. **The Island is the PC app's face.** A small Dynamic Island style pill at the top of the screen shows status, pairing (QR, IP, PIN), now playing and quick tools. It runs as its own small process that `padserver` starts, so pairing works even when Studio is not installed or not running. The tray icon stays as the fallback.
3. **Orchestrate, don't rebuild.** Seelen UI, Windhawk, Wallpaper Engine, Rainmeter, YASB and Zebar are large, maintained projects, several under GPL/AGPL licences. Studio detects, starts, stops, configures and switches presets for them through their own CLIs and config files. It never bundles, copies or patches their code. The same goes for the Island apps we take ideas from (Section 7.6): we reimplement ideas, never code, art or names.
4. **Native lite features** for what Windows already exposes simply: theme, accent, wallpaper, desktop icons, taskbar, display mode.
5. **Slots and Scenes.** Each kind of tool gets one slot (bar, live wallpaper, widgets, tiling, system mods). One active tool per slot. A Scene is a one-tap bundle of steps across slots.
6. **Security before reach.** Pairing hardening (M13) and an encrypted channel (M22) come before the phone gets any desktop control (M23).

## 2. Goals, non-goals, assumptions

**Goals:** (G1) a better PC app: Island, control window, installer, diagnostics, security; (G2) a Desktop Studio: tool hub, native tweaks, wallpapers, scenes; (G3) phone control of scenes and toggles; (G4) pointer smoothness never regresses.

**Non-goals:** writing a new shell, bar or wallpaper engine; Mac/Linux; bundling third-party tools; cloud sync; Microsoft Store release; copying features by copying other apps' code.

**Assumptions** (correct me):

- S1. Windows 11 is the main target; Windows 10 works for everything except Windows 11-only taskbar options.
- S2. `winget` (App Installer) is present. Studio checks and says so if not.
- S3. Python 3.11+ again. The GUI toolkit is **PySide6 (Qt)**, because the Island needs smooth anti-aliased rounded corners, per-pixel transparency and animations that CustomTkinter cannot do well. Cost: a bigger installer (roughly 100 MB or more, to be measured) and more memory. The fallback is CustomTkinter with a plain rectangle Island; see open question 1. All logic sits in `core/` with no UI imports, so the toolkit can change later.
- S4. Wallpaper Engine is paid (Steam) and the user owns it only if they say so. Lively is the free alternative.
- S5. Studio and the Island run as a normal user. Anything needing admin is an explicit, separate action.
- S6. The builder (GitHub Copilot) works on Linux or Windows cloud runners and cannot see your screen. Anything visual is checked by you from a manual checklist (Section 4).

## 3. Architecture and extra rules

```
Android phone ──UDP/TCP──► padserver (existing, pointer path untouched)
                              │  loopback only: 127.0.0.1:48652, JSON lines, local token file
                              │  (endpoint lives in padserver's asyncio thread, never the pointer thread)
              ┌───────────────┴────────────────┐
              ▼                                ▼
   padstudio --island (new, small)     padstudio (new, optional GUI)
   the Island pill; started by          core: guard · slots · catalog · runner · scenes · triggers
   padserver, BELOW_NORMAL priority     native: theme · wallpaper · desktop · taskbar · display · audio · wol
                                        adapters: one file per third-party tool
                                        ui: PySide6 windows
                              │
                              ▼
          Windows APIs / registry     third-party tools (CLI, config files, winget)
```

`padserver` hosts the loopback endpoint. The Island and Studio connect to it as clients with the local token and ask for status (phone connected, RTT, jitter, now playing). `padserver` forwards the phone's `desk` messages to Studio. If Studio isn't running, it answers `desk_unavailable` and nothing else changes. If the Island isn't running, nothing else changes either.

```
server/padstudio/
  __main__.py        GUI by default, --island for the Island, --headless for tests
  ipc.py             loopback JSON-line client (the server side lives in padserver/localipc.py)
  winapi/            thin wrappers for every Windows call (user32, registry, comtypes, winrt) + fakes for tests
  core/              pure logic, unit-tested, no UI imports
    guard.py         safe-settings journal: back up, apply, restore, panic reset
    slots.py         slot model and conflict rules
    catalog.py       loads and validates data/tools.json
    runner.py        the only place that starts processes
    scenes.py        scene model, executor, rollback
    triggers.py      schedule and event triggers
  island/            pill window, state machine, pages (status, pair, now, widgets, tools, clipboard, settings)
  native/            theme.py wallpaper.py desktop.py taskbar.py display.py audio.py wol.py
  adapters/          base.py rainmeter.py wallpaper_engine.py lively.py seelen.py windhawk.py yasb.py zebar.py glazewm.py komorebi.py ...
  ui/                one file per Studio window
  data/tools.json    built-in catalog (data, not code)
```

**Additional rules for the builder (R15–R27)**

- R15. Studio and Island code never run inside the `padserver` pointer thread. The only thing added to `padserver` is the small loopback endpoint (R23).
- R16. Processes start only through `core/runner.py`: argv list, `shell=False`, timeout, captured output. Never build a command string from phone-supplied data.
- R17. Every change to a Windows setting goes through `core/guard.py` (backup before, restore on request, recovery at next start, same pattern as C-02 and C-14). HKCU only; HKLM only inside an explicit elevated action.
- R18. Studio never installs, updates or removes a third-party tool without an on-screen confirmation that shows the exact command. The builder still follows rule 13: it installs nothing itself.
- R19. The phone sends IDs only (scene, tool, wallpaper, toggle). The server validates every ID against its own files.
- R20. Never bundle, copy, patch or re-host third-party code or binaries. Install only through the tool's official channel (winget ID, Steam, official release page).
- R21. Nothing restarts `explorer.exe` automatically. It is a labelled button.
- R22. Every adapter has a contract test with a `FakeRunner`. Real-tool checks go in a manual checklist the user runs.
- R23. The loopback endpoint in `padserver` runs in the asyncio control thread, binds `127.0.0.1` only, requires the local token, and if it fails `padserver` logs one line and carries on.
- R24. The Island never steals keyboard focus (no activation on click), never moves the pointer, never sends input, and has no taskbar button. Its animations pause while the pad is active (a pointer packet in the last 2 s). This is always on and not optional.
- R25. The Island never reads or sends typed text. Clipboard history is off by default, keeps text only, in memory only, honours the Windows "sensitive clipboard" markers, is capped in size and number, and is never logged or written to disk.
- R26. Online lookups (weather, lyrics, update check) are individually opt-in, off by default, send the minimum data, and are listed in the README. Nothing is sent without being listed.
- R27. For any idea taken from another Island or widget app: reimplement it from its public description. Do not read, copy or port its source code, images, icons or names. Check each licence before even looking at source.

## 4. How the builder works and how everything is tested (no Android Studio)

This section replaces any step that mentions Android Studio, a local Gradle build, an emulator or `adb`.

1. **Workflow.** GitHub Copilot works on the current feature branch and may implement the desktop plan continuously. It never pushes to `main`. The final handoff records what was built and the manual checklist for PC and phone. The milestone rows in the PLAN.md status table are set from verified evidence; only the user sets a row to *Accepted*.
2. **CI is the judge.** A PR is ready only when both existing jobs are green: `build` (the Android app) and `windows-server` (the Python server tests on a Windows runner). New server tests run in the `windows-server` job. The builder may add steps to `.github/workflows/build.yml` only when a milestone needs it, and must say so in the PR. It must not touch `release.yml` or any signing secret.
3. **Windows-only code is wrapped.** Every call to user32, the registry, `comtypes`, `winrt`, `winmm` or Qt screens sits behind a wrapper in `padstudio/winapi/` (or the existing `padserver` modules) with a fake. Logic tests use the fakes and must pass on any OS. Tests that need real Windows are marked `skipUnless(sys.platform == "win32")` and run in `windows-server`.
4. **GUI smoke tests.** Qt windows are constructed in CI with `QT_QPA_PLATFORM=offscreen`: the window builds, pages switch, no exception. If offscreen cannot run in CI, the test is skipped with a clear message, never silently deleted. What things *look* like is on your manual checklist.
5. **Android changes (M22, M23) are built only by GitHub Actions.** The builder never installs or runs Gradle, Android Studio, the Android SDK, an emulator or `adb`, and never asks you to. The pinned versions in PLAN.md Section 9 are frozen. Android unit tests (plain JUnit, no device) run in the `build` job; if that job doesn't run them yet, the builder adds `gradle testDebugUnitTest --no-daemon` before `assembleDebug` and says so in the PR. Screens and gestures are checked by you from the `app-debug` artifact on your phone.
6. **Installing.** Rule 13 still holds: the builder installs no system software and runs no long-running command (never start the server or the Island in its shell). It may add Python packages to `server/requirements.txt` with exact version pins and says so in the PR.
7. **Your manual check per milestone.** The PR lists exact steps ("start the server, click the pill, scan the QR"). You do them on your PC and phone and answer *OK* or paste the error.
8. **Secrets and keys.** No key, password, token file or `.jks` ever goes into the repository. Test fixtures use fake values only.

## 5. Part A: improving the Windows app itself

| # | Improvement | Why and how | Milestone |
| --- | --- | --- | --- |
| A1 | **Control Center window** | Dashboard (phone connected, RTT, packets/s, jitter p99, performance mode, firewall rules), Pair phone, tool hub, scenes, logs. Replaces console/tray-only use. | M11 |
| A2 | **Pairing hardening** | The PIN now stays valid for the whole run (C-17 point 3), so anyone on the Wi-Fi could try all 1,000,000 PINs. Change: PIN valid only while the Pair window or Island Pair page is open (`PAIR_WINDOW_S` 300), 5 wrong tries lock pairing for 60 s (doubling), new PIN after every success. | M13 |
| A3 | **Encrypted channel** | Keystrokes, typed text and power commands cross the Wi-Fi in clear text. TCP moves to TLS with a self-signed certificate made at first run; the QR carries its SHA-256 fingerprint and the phone pins it. UDP packets get a 4-byte truncated HMAC-SHA256 with a key from `welcome`, so the LAN cannot spoof pointer packets. Protocol `ver` 2; v1 only with `--legacy`. | M22 |
| A4 | **Installer and packaging** | Inno Setup installer. Switch from one-file to **onedir** PyInstaller: one-file unpacks to a temp folder on every launch (slow start, more antivirus false positives). The installer is the right place for the one-time admin step: firewall rules, Start Menu, optional Start with Windows (server and Island), and an uninstaller that restores pointer and performance settings and removes the Island autostart. | M25 |
| A5 | **Optional elevated mode** | Installer option creates a scheduled task that starts the server at logon with highest privileges, so input reaches admin windows (Task Manager, installers). Off by default; explain the trade-off. It still cannot type on the lock screen. | M25 |
| A6 | **Update check** | Read the latest GitHub release tag over HTTPS (no token) and show *Update available*. No silent self-update. Opt-in (R26). | M25 |
| A7 | **Diagnostics export** | One zip: log, settings (no tokens, no typed text, no clipboard), Windows build, monitors and scaling, firewall rule status, adapter status, last 60 s of jitter metrics, plus a self-test (loopback UDP + port check). | M25 |
| A8 | **Wake-on-LAN** | Server reports its NIC MAC addresses in `welcome`; the phone stores them and sends a magic packet when the PC is asleep or off. Needs the BIOS/NIC setting; reliable on Ethernet, patchy on Wi-Fi. | M24 |
| A9 | **Multi-monitor helpers** | List monitors (name, size, scale). Intents: centre cursor, send cursor to monitor N. | M24 |
| A10 | **Settings file** | `%APPDATA%\PadRemote\settings.json`, edited from the Control Center and the Island Settings page (ports, tray on by default, performance mode, log level, Island options). | M11 |
| A11 | **Dynamic Island** | The pill at the top of the screen: status, pairing QR, now playing, widgets, clipboard, quick tools (Section 7). Also replaces the missing QR window and tray as the main way to pair. | M12, M14–M16 |

## 6. Part B: Desktop Studio

### 6.1 Slot model

| Slot | Candidates | Rule |
| --- | --- | --- |
| Shell and bar | Seelen UI, YASB, Zebar | One active. Seelen UI also covers widgets, tiling, launcher and wallpaper; selecting it marks those slots *provided by Seelen UI*. |
| Live wallpaper | Wallpaper Engine, Lively, Seelen UI wallpaper | One active. Static wallpaper (native) is the fallback. |
| Desktop widgets | Rainmeter, Zebar widgets, Seelen widgets | Several allowed. |
| Window tiling | GlazeWM, Komorebi, Seelen tiling, PowerToys FancyZones | One active. |
| System mods | Windhawk | Curated mod IDs only. |
| Launcher | Flow Launcher, PowerToys Run, Seelen launcher, the Island launcher (M16) | One active; the Island launcher is off by default if another launcher is running. |
| Taskbar effects | TranslucentTB, Windhawk taskbar mods | Warn if combined with a bar replacement. |
| Island-style overlay | PadRemote Island, or a third-party Dynamic Island app | Warn if two island-like overlays run at the same top-centre spot. |

Starting a tool in an occupied slot stops the current one first. In the GUI the user confirms; inside a Scene the Scene's approval covers it.

### 6.2 Tool catalog (what Studio does with each)

| Tool | How Studio controls it | Notes and risk |
| --- | --- | --- |
| **Seelen UI** (winget `Seelen.SeelenUI`, AGPL-3.0) | Start/stop; `seelen-ui resource load` / `unload` with kinds theme, widget, plugin, icon-pack, wallpaper (app must be running); presets = resource folders. Settings are plain files, so presets can swap them after a backup. | Replaces taskbar and dock. Provide **Exit to default shell**. Prefer the winget/MSIX build; the setup.exe can trigger antivirus. |
| **YASB** (winget `AmN.yasb`) | Config `%USERPROFILE%\.config\yasb\config.yaml` + `styles.css` (or `YASB_CONFIG_HOME`); it reloads when the files change; `yasbc` CLI. Presets = swap those two files. | Python + Qt6 bar. |
| **Zebar** (winget `glzr-io.Zebar`) | Widget packs in `%USERPROFILE%\.glzr\zebar\<pack>\zpack.json`; widgets can run on startup from its tray. Presets = which packs are enabled. | Needs the WebView2 runtime. |
| **Rainmeter** (winget `Rainmeter.Rainmeter`, GPL-2.0) | `Rainmeter.exe` bangs: `!ActivateConfig`, `!DeactivateConfig`, `!LoadLayout`, `!Refresh`. Presets = saved Rainmeter layouts by name. | Light on resources. Skins live in Documents\Rainmeter\Skins. |
| **Wallpaper Engine** (Steam, paid) | `wallpaper64.exe -control` with `pause`, `play`, `stop`, `mute`, `unmute`, `openWallpaper -file <project.json>`, `applyProperties`; also profile and playlist commands (check the official command-line page for exact names). | Not on winget: detect through the Steam library folders; Studio cannot install it. GPU-heavy: use Smooth Guard. |
| **Lively Wallpaper** (winget `rocksdanister.LivelyWallpaper`, free; verify ID) | `livelycu.exe setwp --file <path or random> --monitor N`, `closewp --monitor N`, `setprop`, `app --play`, `app --volume`. | The CLI works with the installer build only, not the Store build. |
| **Windhawk** (winget `RamenSoftware.Windhawk`, GPL-3.0) | Windhawk 2.x ships `windhawk-cli.exe` (install, enable, disable mods; read and change mod settings). Presets = lists of approved mod IDs. | Mods are code injected into other processes, including explorer.exe. Curated list only, never auto-enabled, with a **Disable all mods** button. Some changes apply after the target process restarts. |
| **GlazeWM** (winget `glzr-io.GlazeWM`) | `glazewm.exe start`, `glazewm.exe command wm-exit`; config `%USERPROFILE%\.glzr\glazewm\config.yaml` (presets = swap file after backup). | Tiling. Often paired with Zebar. |
| **Komorebi** (winget `LGUG2Z.komorebi`; verify ID) | `komorebic start`, `stop`, `reload-configuration`. | Source-available licence with restrictions: fine for personal use, re-check before sharing. |
| **PowerToys** (winget `Microsoft.PowerToys`) | Start/stop; open its settings. FancyZones, PowerToys Run, Keyboard Manager stay configured in its own UI. | Config JSON is read-only for Studio in v1. |
| **Flow Launcher**, **TranslucentTB** (verify IDs) | Start/stop; phone can send the launcher hotkey as a key combo. | TranslucentTB conflicts with bar replacements. |

Winget IDs for Seelen UI, Windhawk, Rainmeter, YASB, Zebar, GlazeWM and PowerToys appear on public listings. For the rest, treat the ID as a guess: Studio runs `winget show --id <id> -e` and only offers *Install* if it succeeds. Every adapter logs the tool's version and shows a plain message when a command fails, because these tools change their flags between releases.

### 6.3 Integration levels

- **L0 Detect:** installed or not, version (winget list, uninstall registry keys, known folders, Steam libraries for Wallpaper Engine).
- **L1 Run:** start, stop, restart, running state.
- **L2 Control:** the CLI or bang commands in the table above.
- **L3 Presets:** swap config folders or files, with backup and restore.
- **L4 Install:** winget with an on-screen confirmation.

M18 builds L0, L1 and L4. M19 and M20 add L2 and L3 per tool.

### 6.4 Native lite features (no third-party tool)

| Feature | How | Notes |
| --- | --- | --- |
| Light/dark mode | `AppsUseLightTheme` and `SystemUsesLightTheme` under `HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize`, then broadcast `WM_SETTINGCHANGE` (`ImmersiveColorSet`) | Instant for most apps |
| Accent colour, transparency | `EnableTransparency` (same key); accent under `HKCU\Software\Microsoft\Windows\DWM` | Label *may need sign-out* where true |
| Static wallpaper, slideshow | `IDesktopWallpaper` through `comtypes` (per monitor, fit mode); fall back to `SystemParametersInfoW` | Library folder plus user-added folders; 256 px JPEG thumbnails cached |
| Accent from wallpaper | Pillow colour quantize | Optional |
| Desktop icons show/hide | Toggle command sent to the desktop `SHELLDLL_DefView`; read state from the list view's visibility | Idempotent: set, don't toggle blindly |
| Taskbar auto-hide | `SHAppBarMessage` with `ABM_SETSTATE` |  |
| Taskbar alignment and buttons (Windows 11) | `TaskbarAl`, `ShowTaskViewButton`, `TaskbarDa` under `Explorer\Advanced` | Some need an Explorer restart: separate button (R21) |
| Virtual desktops | Ctrl+Win+Left/Right through the existing key injection | No undocumented COM |
| Display mode | `DisplaySwitch.exe` with `/internal`, `/clone`, `/extend`, `/external` | Good for projectors |
| Window layouts (lite) | Save and restore window positions by exe and monitor; halves/thirds/quarters via `SetWindowPos` | M24; FancyZones or a tiling tool is the heavy option |

Skipped on purpose: Night light and Do Not Disturb (no stable public API).

### 6.5 Scenes

A scene is a JSON file in `%APPDATA%\PadRemote\studio\scenes\` with `id`, `name`, `icon`, `steps`, `triggers`, `on_error` (`continue` or `rollback`).

- **Steps:** `wallpaper`, `theme`, `desktop_icons`, `taskbar`, `display`, `tool` (start/stop/preset), `performance`, `layout`, `island` (show/hide, choose pages). Executed in order; native steps time out at 10 s, tool steps at 20 s; each result is recorded; rollback uses the guard journal.
- **Triggers:** manual (Studio, tray, Island, phone); time of day; phone connected or disconnected; a chosen process starts or stops (poll every 2 s); power source changes; pad idle for N seconds.
- **Built-ins:** *Smooth* (pause live wallpaper, stop heavy widgets, performance mode on) and *Restore Windows defaults* (panic: stop all third-party tools, restore every guard backup).
- **Examples to ship as templates:** Work, Night, Game, Presentation (hide icons, auto-hide taskbar, hide the Island), Clean.

### 6.6 Smooth Guard (optional)

Off by default. When the pad has been active for 2 s the chosen live wallpaper pauses; it resumes `SMOOTH_GUARD_IDLE_S` (10 s) after the last pointer packet. The dashboard always shows jitter p99, so you can see what each tool costs. (The Island's own animation pause, R24, is separate and always on.)

## 7. Part C: the Dynamic Island

### 7.1 What it is

A small always-on-top pill at the top of the screen (default: top centre of the main monitor). It is the PC app's face: status at a glance, pairing, now playing, widgets and quick tools. It runs as its own process (`padstudio --island`) started by `padserver` (setting `ISLAND_ENABLED`, default on). If it crashes, `padserver` restarts it (at most 3 times a minute) and then leaves it off with one log line. The tray icon stays: it has *Show/Hide island*, *Reset island position*, *Pair phone* and *Quit*, so you can never lose control of the app.

### 7.2 States and behaviour

| State | What the user sees | Rules |
| --- | --- | --- |
| Hidden | Nothing | While a full-screen game, video or presentation is running (check `SHQueryUserNotificationState`); when the user hides it; optionally when idle. |
| Collapsed | A small pill or dot: green phone connected, amber waiting, red problem. A tiny waveform when music plays (optional). | No timers faster than 1 Hz. |
| Peek | Expands for `ISLAND_PEEK_S` (3 s) on an event: phone connected, track changed, timer finished, pairing success. | Never peeks while the pad is active. |
| Expanded | A card with pages. Scroll the mouse wheel (or click the dots) to change page. | Opens on click by default (hover is an option), by a configurable hotkey, or from the tray. Closes on Esc, click outside, or `ISLAND_CLOSE_DELAY_MS` after the mouse leaves. |

**Window rules (hard):** no focus stealing (non-activating tool window, no taskbar button); always on top; per-monitor DPI aware; anti-aliased rounded shape with transparency; follows the Windows "show animations" setting (reduced motion = no animation); positions top centre, left, right or bottom with an offset; one island on a chosen monitor or on every monitor; draggable position that can be reset; the pad's pointer path is never touched.

### 7.3 Pages

| Page | Content | Milestone |
| --- | --- | --- |
| Status | Phone connected and name, RTT, packets/s, jitter p99, performance mode, firewall rule status | M12 |
| Pair | QR code, LAN IP, PIN, *Forget all phones*. From M13 the PIN and QR exist only while this page is open, with a countdown and lockout message. | M12, M13 |
| Now | Now playing (Section 7.4) | M14 |
| Widgets | Clock and date, battery, network, CPU and RAM, timers and stopwatch, notes and to-do, optional weather | M15 |
| Clipboard and Shelf | Clipboard history (opt-in), file Shelf, launcher | M16 |
| Tools | Scene chips, quick toggles (dark mode, desktop icons, taskbar hide, wallpaper pause), start/stop for catalog tools. Appears once Studio has these features. | M21 |
| Settings | Position, monitor, open mode (click/hover), hotkey, theme, pages on/off and order, start with Windows, Quit | M12 |

### 7.4 Now playing (M14)

- Reads the Windows media session, so it works with Spotify, browsers, VLC, Apple Music and anything that publishes to Windows. `padserver` already reads it for the phone's Now tab; the Island asks `padserver` over the loopback endpoint so there is one reader, not two.
- Shows album art, title, artist and the source app's name. Play/pause, previous, next, volume wheel.
- Seekbar with local interpolation between updates, so it moves smoothly without polling fast; click or drag to seek where the app allows it.
- Accent colour taken from the album art; a tiny waveform (decorative, off by default because it costs CPU).
- Click the album art to open the source app (the app ID comes from Windows, never from the phone).
- Auto-peek when the track changes.
- **Optional, off by default, needs your approval:** synced lyrics line by line. They need an online lookup that sends the song title and artist to a service (R26); lyrics are never stored or bundled.
- **Not planned:** a "Next Up" queue. Windows media sessions do not expose one, and scraping web players is fragile. Revisit only if a source exposes it.

### 7.5 Widgets and productivity (M15, M16)

**M15 widgets:** clock and date (12 or 24 hour); battery (laptops); network name and signal; CPU and RAM from the existing stats module; timers and stopwatch (the island peeks when one ends); notes and to-do (a local file `%APPDATA%\PadRemote\island\notes.json`); weather (optional, off by default, a keyless public weather service chosen at approval time).

**M16 productivity:**

- *Clipboard history:* off by default, text only, in memory only, capped (`CLIP_MAX_ITEMS`, `CLIP_MAX_CHARS`), skips items that password managers mark as sensitive, has a *Clear* button, never logged (R25).
- *File Shelf:* drag files onto the island to park them for later; the Shelf stores paths only and never uploads. Sending to the phone is **not** in this plan: it needs a new file-transfer protocol and Android storage permissions, so it would be its own change request later.
- *Launcher:* a Spotlight-style box with a configurable hotkey (Alt+Space is taken by Windows), searching the Start Menu and the server's own `apps.json`, plus a small calculator and timer commands. No whole-disk file indexing in v1 (heavy and a privacy risk).
- *Notifications and quick controls:* mirroring Windows notifications and toggling Wi-Fi or Bluetooth use Windows APIs that may require an app with package identity. The builder first checks in a tiny proof of concept whether they work for a normal installed app. If not, skip them and say so; do not hack around it.

### 7.6 Where the ideas come from

Descriptions are taken from each app's public page. We reimplement the ideas (R27) and add our own PC and phone integration.

| Idea | Seen in | Plan |
| --- | --- | --- |
| Pill at the top that expands into a small window; scroll or switch tabs inside | Notchify, Quiera, NotchPixel, Cubby | M12 |
| Hover to reveal at the top edge, even in full screen | Notchify, Cubby | Option `ISLAND_OPEN_ON=hover`; full-screen hiding stays on by default |
| Always on top, an island on every monitor, multi-monitor and high-DPI fixes | WinIsland, Notchify, Windhawk mod | M12 |
| Positions (top centre, left, right, bottom) with offsets, classic simple mode, chosen monitor, autostart | Windhawk Dynamic Island mod, Ghostly | M12 |
| Hides itself in games and videos | Isle, Windhawk mod, Notchify | M12 |
| Now playing from any app, album art, click art to open the source app | WinIsland, Quiera, Cubby | M14 |
| Smooth seekbar with local interpolation, click to seek | Cubby, WinIsland | M14 |
| Colour accent from the album art, waveform | WinIsland, Cubby | M14 |
| Synced lyrics | Quiera | M14, opt-in |
| Volume wheel (per-tab volume in Music Island) | Music Island | M14 master volume; per-app volume in M24 |
| Timers, notes, to-do, clock, system status, quick app launcher | DockBar, Quiera, NotchPixel | M15, M16 |
| Weather, 24-hour clock | NotchPixel | M15, weather opt-in |
| Clipboard history | Notchify, Quiera | M16, opt-in and in memory only |
| File tray / Shelf | DynamicWin, Quiera | M16, local only |
| Spotlight-style launcher | Quiera | M16 |
| Notifications, quick controls (Wi-Fi, Bluetooth, audio output) | Quiera | M16 if Windows allows it, audio output in M24 |
| Themes, island-or-notch shape switch | Music Island, NotchPixel | M12 (2 themes), more later |
| Meeting "Join" button, webcam mirror, AI coding-tool approvals, animated face | Quiera, Isle | Skipped for now (needs calendar access or camera, or off topic) |
| Desktop widget engine | XWidget | Not built: Rainmeter and Zebar cover it through the tool hub |

PadRemote's own additions: pairing QR and status on the island, phone connected peek, scene chips, and phone toggles for the island itself.

## 8. Phone side: a Desktop screen

Entry is a **Desktop** card on the PC tab. No sixth tab; the bottom bar is already full. Sections:

- **Scenes:** chips; tap applies, long-press runs Restore.
- **Quick toggles:** dark/light, desktop icons, taskbar hide, wallpaper pause/play, mute, show/hide the Island.
- **Wallpapers:** grid of names and thumbnails, next/previous.
- **Tools:** list with running state and start/stop, only for catalog entries marked `phone: true`.
- **Extras (M24):** display mode, Wake PC, audio output, per-app volume.

**Protocol additions** (approval needed; IDs only):

| Direction | `t` | Fields |
| --- | --- | --- |
| phone→PC | `desk` | `a` (scenes/scene/toggle/wp/tool/layout/display/island), `id`, `v` |
| PC→phone | `desk_state` | `scenes` (id, name, active), `toggles`, `tools` (id, name, state), `wallpapers` (id, name) |
| PC→phone | `desk_thumb` | `id`, `jpg` (base64, at most `THUMB_MAX_BYTES`), sent on request only |
| PC→phone | `desk_result` | `a`, `ok`, `msg` in plain words |
| PC→phone | `desk_unavailable` | Studio is not running |

Guards: at most one scene per `DESK_RATE_LIMIT_S`; stopping a shell or running Restore needs hold-to-confirm like Restart; everything waits for M22 (encrypted channel). The phone can show or hide the Island but can never open the pairing page or read the PIN.

## 9. Milestones

| # | Build | Accept when |
| --- | --- | --- |
| M11 | `padstudio` foundation: `padstudio` package, loopback endpoint in `padserver` with local token, single-instance guard, *Open padstudio* in the tray, PySide6 Dashboard with live status, settings file (A1, A10), `--headless` | Dashboard shows live phone status; with padstudio open or closed, pointer jitter p99 stays within 2 ms of baseline; `padserver` works with padstudio not running; CI green |
| M12 | **Island v1**: pill window, state machine, Status, Pair (QR, IP, PIN; reuse the existing QR payload from `qrwindow.py`, do not change the format the phone scans) and Settings pages, positions and monitor choice, full-screen hiding, tray fallback, `padserver` starts and restarts it (A11) | Pill shows top centre; click opens it; scanning the QR on the phone pairs it; IP and PIN match the console banner; clicking the island does not take focus from Notepad; hidden during full-screen video; *Quit* restores pointer settings; jitter p99 within 2 ms with the island visible |
| M13 | Pairing hardening (A2), wired to the Pair page | PIN rejected when the Pair page is closed; 5 wrong PINs lock pairing 60 s; already-paired phones reconnect unchanged; tests |
| M14 | **Island media**: Now page, seekbar, controls, art colour, peek on track change, optional synced lyrics (approval first) | Spotify and a browser video show art, title, artist; seekbar moves smoothly; buttons work; track change peeks; no peek while the pad is in use |
| M15 | **Island widgets**: clock and date, battery, network, CPU and RAM, timers, notes and to-do, optional weather | Each widget works on its own checklist line; island idle CPU under 1% |
| M16 | **Island productivity**: clipboard history (opt-in), file Shelf, launcher, plus the notifications and quick-controls proof of concept | Clipboard stores nothing when off and skips password-manager copies when on; Shelf keeps paths only; launcher opens an app from `apps.json`; proof-of-concept verdict written in the PR |
| M17 | `guard.py` and native tweaks: theme, accent, wallpaper and slideshow, desktop icons, taskbar, display mode, virtual desktops; *Desktop* page in the GUI | Each tweak applies; **Reset to Windows defaults** restores all; kill Studio mid-change and the next start restores from the journal |
| M18 | Tool Hub core: catalog and validator, detection, `runner.py`, slots and conflict prompt, winget install with confirmation and live log | Catalog loads; installed/not installed is correct for the tools on this PC; start/stop works for a tool you have; conflict prompt appears; FakeRunner tests pass |
| M19 | Adapters 1: Rainmeter, Wallpaper Engine, Lively | For each tool you have: apply a preset, pause/play, status shown (manual checklist) |
| M20 | Adapters 2: Seelen UI, YASB, Zebar, GlazeWM, Komorebi, Windhawk (curated list, Disable all), PowerToys, Flow Launcher, TranslucentTB | Start/stop each installed tool; preset swap and restore; **Exit to default shell** brings the taskbar back |
| M21 | Scenes: engine, editor, triggers, built-ins, Smooth Guard, jitter readout, Island *Tools* page | Night scene fires at its time; Game scene fires when the chosen exe starts; failure rolls back; native steps finish in 3 s; scene chips work from the island |
| M22 | Encrypted channel (A3): TLS with pinned fingerprint, UDP MAC, protocol v2, Android changes (built by GitHub Actions only, Section 4) | A packet capture shows no readable keys or text; jitter p99 within 1 ms of before; old tokens need a re-pair (documented); the `build` job and the APK from `app-debug` work on your phone |
| M23 | Phone Desktop screen and `desk` protocol (Section 8) | On the phone: apply a scene, toggle dark mode, next wallpaper, start/stop a tool, show/hide the island; with Studio closed the phone shows a plain message |
| M24 | Extras: per-app volume and output device, Wake-on-LAN (A8), monitor helpers (A9), clipboard text sync to the phone (opt-in, text only, size cap, never logged), custom macro buttons from a server-owned `macros.json` (key combos only), window layouts lite | Each feature works on its own checklist line |
| M25 | Packaging and ops: Inno Setup, onedir build, elevated option, update check, diagnostics export (A4–A7), Island autostart and removal | On a fresh Windows user account: install, pair from the island, run a scene, uninstall; no startup entry, firewall rule or changed setting is left |
| M26 | Docs and regression: Studio and Island README (including the list of online lookups from R26), tool compatibility table checked on this PC, full pointer-target re-test (PLAN.md Section 11) | All earlier acceptance tests still pass |

For a continuous desktop-plan implementation, the builder delivers the complete code change, tests, PLAN.md status rows and C-number entries on the current feature branch. The user may instead request one-PR-per-milestone mode.

## 10. Targets and tunables

**Targets** (starting values; measure on this PC and adjust): pointer jitter p99 within +2 ms of the pre-Studio baseline while Studio is idle, the island is expanded, and a scene runs; Island collapsed CPU under 0.5% and expanded under 3%; Island memory under 150 MB and Studio window under 250 MB (Qt costs more than a small toolkit); native scene steps under 3 s; no setting left changed after Quit or uninstall.

| Tunable | Start value |
| --- | --- |
| `STUDIO_IPC_PORT` | 48652 (127.0.0.1 only) |
| `SCENE_STEP_TIMEOUT_S`, `TOOL_START_TIMEOUT_S`, `WINGET_TIMEOUT_S` | 10, 20, 600 |
| `TRIGGER_POLL_S` | 2 |
| `PAIR_WINDOW_S`, `PIN_MAX_TRIES`, `PIN_LOCK_S` | 300, 5, 60 |
| `SMOOTH_GUARD_IDLE_S` | 10 |
| `THUMB_MAX_BYTES`, `DESK_RATE_LIMIT_S` | 20480, 2 |
| `ISLAND_ENABLED`, `ISLAND_POSITION`, `ISLAND_OFFSET_DP` | true, top_center, 8 |
| `ISLAND_OPEN_ON`, `ISLAND_CLOSE_DELAY_MS`, `ISLAND_PEEK_S` | click, 600, 3 |
| `ISLAND_FPS_EXPANDED`, `ISLAND_IDLE_TICK_S`, `ISLAND_HIDE_FULLSCREEN` | 30, 1, true |
| `ISLAND_PAD_ACTIVE_S` (animations pause after a pointer packet) | 2 |
| `CLIP_ENABLED`, `CLIP_MAX_ITEMS`, `CLIP_MAX_CHARS` | false, 25, 2000 |
| `LYRICS_ENABLED`, `WEATHER_ENABLED`, `UPDATE_CHECK_ENABLED` | false, false, false |

## 11. Risks and safe defaults

| Risk | Mitigation |
| --- | --- |
| Windhawk mods crash Explorer or hook other processes | Curated mod IDs, never auto-enabled, Disable all mods button |
| A shell replacement hides the taskbar | **Exit to default shell** action and an always-available tray menu |
| Two tools fight for one slot | Slot rules (6.1) |
| Live wallpapers use GPU and could affect pointer feel | Smooth Guard, jitter readout, *Smooth* scene |
| The Island costs pointer smoothness | Own process at BELOW_NORMAL, animations pause while the pad is active (R24), 1 Hz idle tick, jitter readout on the Status page, and a *Hide island* toggle |
| The Island covers window title bars or buttons at the top | Small size, draggable position, side/bottom positions, hover-reveal option, auto-hide in full screen |
| The Island steals focus while you type or game | Non-activating window (R24), checked on the manual list |
| Clipboard history captures passwords | Off by default, memory only, skips sensitive items, Clear button, never logged (R25) |
| Online lookups leak what you play or where you are | Opt-in only, minimal data, listed in the README (R26) |
| PySide6 makes the installer and memory larger | Measure in M11; onedir build; fallback to CustomTkinter with a plain rectangle Island |
| Windows notification or quick-toggle APIs need package identity | Proof of concept first (M16); skip if unsupported |
| Antivirus flags a one-file PyInstaller exe | onedir plus installer; code signing later if wanted |
| Registry changes survive a crash | Guard journal and recovery at next start |
| Tools change CLI flags in updates | Version logged; plain error message; adapters isolated |
| winget missing or blocked | Detect and show manual download links; no silent fallback |
| More remote power on the phone | M13 and M22 first; IDs only; rate limit; hold-to-confirm |
| The builder cannot run Windows or see the screen | Wrapped Windows calls with fakes, Windows CI job, offscreen Qt smoke tests, your manual checklist (Section 4) |
| Third-party Island apps are copyrighted or GPL | Ideas only, no code or assets (R27) |

## 12. Open questions and approvals (defaults in brackets)

1. GUI toolkit: PySide6 (Qt) \[yes, for the smooth Island\], or CustomTkinter (smaller, plainer Island)?
2. Does the Island open on click or on hover? \[click; hover is an option\]
3. Which Island pages do you want on first? \[Status, Pair, Now, Widgets\]
4. Allow the opt-in online features (weather, synced lyrics, update check)? \[all off until you switch them on\]
5. Clipboard history in the Island? \[available, off by default\]
6. Which tools do you actually own or want? Windows 11? Wallpaper Engine bought? \[Windows 11; Lively instead\]
7. May Studio install tools through winget after an on-screen confirmation? \[yes\]
8. Approve the protocol and behaviour changes one by one: PIN window (reverses C-17 point 3) \[yes\], TLS and UDP MAC \[yes\], `desk` messages \[yes\].
9. Elevated-mode option in the installer? \[available, off by default\]
10. Clipboard sync to the phone? \[text only, off by default\]
11. Scenes you want first? \[Work, Night, Game, Presentation, Clean\]
12. Island text languages? \[English first; strings kept in one file so Urdu can be added\]

## Appendix A: C-21 entry for PLAN.md

```
- C-21, 11 Dec 2026: Windows app improvement, Dynamic Island and Desktop Studio. The plan lives in PLAN-DESKTOP.md and continues the milestones as M11 to M26. PLAN.md Section 2 rules 1-14 still apply; PLAN-DESKTOP.md adds R15-R27 and Section 4 (the builder is GitHub Copilot, one PR per milestone, CI is the judge, no Android Studio and no local Gradle). The Island (padstudio --island) is started by padserver and shows status, pairing QR, now playing and widgets; Studio is a separate optional process; both talk to padserver over a loopback-only endpoint; the pointer path is unchanged. No protocol or behaviour change is made by this entry: PIN window (reverses C-17 point 3), TLS plus UDP MAC and the desk messages each need approval when their milestone starts. Touches Sections 0.1, 3, 8, 10 and 13.
```

## Appendix B: Kickoff prompts for GitHub Copilot

**Any milestone (paste into the Copilot task or issue):**

```
Read PLAN.md and PLAN-DESKTOP.md fully, including PLAN-DESKTOP.md Section 4. Do only Milestone M<number> from PLAN-DESKTOP.md. Do not start any other milestone. Follow PLAN.md Section 2 rules 1 to 14 and PLAN-DESKTOP.md rules R15 to R27. Work on a branch named desktop-m<number> and open one pull request. Do not use or ask for Android Studio, Gradle on my PC, an emulator or adb: the Android app is built only by GitHub Actions. Do not touch release.yml or any signing secret, and put no key, password or token file in the repository. Build it, run the tests, make sure the CI jobs "build" and "windows-server" are green, update the status table in PLAN.md and add a C-number entry. In the PR description write: what you built, how to run it, how you tested it, known issues, and a numbered checklist of the manual checks I must do on my PC and phone. If anything is unclear or missing, or a protocol or behaviour change needs my approval, stop and ask me instead of guessing.
```

Replace `<number>` with the real number before sending.

**Adding or changing a tool adapter later:**

```
Read PLAN.md and PLAN-DESKTOP.md. Apply change C-<number> only: add or change the adapter for <tool>. Keep it to adapters/<tool>.py, its entry in data/tools.json and its FakeRunner contract test. Do not install the tool. Open one pull request and make sure CI is green.
```

**Changing the Island later (new page, widget or option):**

```
Read PLAN.md and PLAN-DESKTOP.md Sections 3, 4 and 7. Apply change C-<number> only: <describe the Island change>. Follow rules R24 to R27. Do not read or copy any other Island app's code. Add tests, open one pull request, make sure CI is green, and list the manual checks I must do.
```
