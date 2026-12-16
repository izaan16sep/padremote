# PadRemote

PadRemote turns an Android phone into a wireless trackpad and PC control panel for a Windows 10/11 computer. The phone and PC must be on the same local network. Control traffic stays local; QR scanning uses Google Play services, while manual IP/PIN pairing is also available.

## What you need

- A Windows 10/11 PC.
- An Android phone running Android 8 or later (Android 10 or later is recommended).
- Both devices on the same Wi-Fi network. Use 5 GHz Wi-Fi when possible; Ethernet on the PC also works.

## Start the PC server

### Packaged Windows executable

Download and extract the `PadRemote-windows` artifact from a successful GitHub Actions run. Open PowerShell in the extracted folder and run:

```powershell
.\PadRemote.exe
```

Keep the PowerShell window open while using PadRemote. The server prints the PC name, LAN address, ports, pairing PIN, and any setup notes. On the first run (no paired phone) it opens the QR pairing window automatically; **Pair phone** in the tray menu opens it again. Use **Quit** in the tray menu or press Ctrl+C in PowerShell to stop normally and restore Windows settings.

## padstudio

The optional desktop app is named `padstudio`. It runs separately from the pointer hot path. Open it from the PadRemote tray with **Open padstudio**, or run:

```powershell
.\PadRemote.exe --studio
.\PadRemote.exe --island
```

`padstudio` uses a loopback-only JSON-lines API on `127.0.0.1:48652` and a local token. It provides live status, pairing, media, timers, stopwatch, notes, to-do, widgets, clipboard/Shelf/launcher tools, guarded desktop/display/wallpaper controls, a tool hub, built-in scenes and live pointer jitter. The Island shows a compact status page and can keep productivity and tool panels without taking the pointer hot path. The Android Desktop screen can control scenes, guarded toggles, wallpapers, tools, layouts, display settings, audio outputs and per-app volume, and monitor helpers over the secure protocol-v2 connection. These commands are unavailable in `--legacy` mode. The Island never activates keyboard focus or moves the pointer.

Desktop extras are local and bounded. Add `.bmp`, `.jpg`, `.jpeg` or `.png` wallpaper files to `%APPDATA%\PadRemote\wallpapers`. Optional key-combo macros are read from `%APPDATA%\PadRemote\macros.json`; entries contain an `id`, `name`, one allowlisted `key`, and optional `mods` (`ctrl`, `alt`, `shift`, `win`), never scripts or arbitrary commands. Clipboard text sync is off by default: enable it in padstudio, then explicitly request text from the phone; transfers are text-only, capped at 16,384 characters, are not logged or stored by the phone, and are not copied until the user taps Copy. Wake-on-LAN depends on the PC's firmware, NIC and network supporting wake packets.

### Studio pages and Looks

Studio has nine pages: Home, Phone, Island, Looks, Widgets, Wallpapers, Tools, Scenes and Settings. Studio remembers its window size and position.

The **Looks** page changes how Studio and the Island look:

- Eight built-in looks: Amber Glass, Aurora, Contrast, Frost, Midnight, Mocha, Paper and Terminal. A live Island Peek preview shows the selected look before you commit to it.
- Customize a look with a material (Solid or Glass), an accent colour and corner roundness. Acrylic is shown but disabled until a later update.
- Every change shows an **Undo** toast. Your choices are saved and restored when Studio restarts.
- Save your own look, export it to a file, import one, or delete a custom look. Imports are checked first: corrupt, oversized, wrong-format or remote-URL look files are rejected with a message and change nothing.

Look files are plain JSON and are never executed. The built-in looks live in `server/padstudio/data/looks`.

The **Island** page controls the redesigned Island:

- Show or hide the Island, choose a top-centre position and horizontal offset, and scale it from 75% to 150%.
- Choose Compact or Minimal while idle, Click or Hover to open it, and configure the hover delay and reduced-motion setting.
- Enable Phone, Now and System modules; reorder the enabled modules and keep at least one module enabled.
- Use the live preview to check the Island style and settings before leaving the page.

The Island settings appear in `PadRemote` settings and the Island process applies them within about one second.

If you prefer the console-only source mode, install Python 3.11 or later, then from the repository's `server` folder run:

```powershell
python -m pip install -r requirements.txt
python -m padserver
```

The tray icon and the automatic QR window start by default; `--no-tray` is the headless switch (`--tray` is still accepted for older shortcuts). The server starts without optional packages, but prints a plain-language note when a feature such as discovery, the tray, the QR window, media controls, or statistics is unavailable. One startup line says whether the tray and QR window started, and why not if they did not.

### Firewall and pairing

On startup, PadRemote adds inbound TCP and UDP rules for the local subnet when it already has permission to do so. If Windows refuses, the server prints the exact firewall commands; run those commands in an elevated PowerShell window, or allow the app on the Private network in Windows Firewall. Do not expose the ports to the public internet. Set the home Wi-Fi network to **Private** in Windows.

In the phone app, tap the status pill and scan the QR code or enter the displayed LAN IP, PIN and TLS SHA-256 fingerprint. The default protocol uses TLS 1.2+ and pins the PC's self-signed certificate; the QR fingerprint is derived from the certificate's DER encoding. UDP pointer packets are authenticated with a per-session key delivered only inside the TLS welcome. Existing v1 pairing tokens are invalidated during the upgrade, so pair the phone again. After pairing, the phone reconnects using its saved token and certificate pin.

Protocol v1 is disabled by default. `python -m padserver --legacy` explicitly enables its unencrypted TCP/UDP transport for older clients; use it only on a trusted network. The current Android app requires secure protocol v2 and will not connect in legacy mode.

## Windows settings while connected

The server automatically turns off **Enhance pointer precision** and sets pointer speed to **10** (the 1:1 position) while it runs. The physical mouse also loses acceleration during that time. The server restores the original pointer settings when it exits normally; after a crash, the next server start attempts recovery from its backup file.

The server also makes best-effort performance changes while it runs: it requests that Windows keep the PC awake, disables power throttling for its own process, selects an existing Ultimate Performance or High performance plan when available, and sets Wi-Fi adapter power saving to Maximum Performance. It saves the original plan, Wi-Fi values, and throttling state and restores changed values on exit. If Windows refuses an operation, PadRemote logs/skips that step and continues. A hard crash is recovered on the next start.

For best network performance, use 5 GHz Wi-Fi or Ethernet for the PC. In **Device Manager**, open the Wi-Fi adapter's **Properties > Power Management** and clear **Allow the computer to turn off this device to save power**. Windows' Balanced or High performance power plan is suitable; PadRemote restores the plan it found before it started.

If automatic pointer adjustment is disabled or fails, the fallback is to turn off **Enhance pointer precision** and set pointer speed to **6/11** manually in Windows mouse settings. Do not compensate by changing PadRemote's speed curve.

## Build the Windows executable from source

Install Python 3.11 or later. From the `server` folder, run:

```powershell
python -m pip install -r requirements-build.txt
.\build_exe.bat
```

The onedir console build is written to `server\dist\PadRemote\`. The regular GitHub Actions workflow runs Python and Android tests and produces the Windows build as the `PadRemote-windows` artifact. `installer\PadRemote.iss` is the Inno Setup installer source; elevated startup and Island autostart are optional, with elevated startup off by default.

## Android APK

The ordinary **Build APK** workflow builds the debug APK and JVM tests. After pushing a commit, download the `app-debug` artifact from a green Actions run, extract it, and install the APK on the phone.

### Signed release APK

Release signing uses a long-lived keystore owned by the project maintainer. Never commit the keystore or its passwords. Generate a keystore locally and keep a separate offline backup:

```powershell
keytool -genkeypair -v -keystore "$env:USERPROFILE\padremote-release.jks" -storetype JKS -alias padremote -keyalg RSA -keysize 2048 -validity 10000
```

The `keytool` command comes with a JDK; if it is not recognized, install a Java 17 JDK (Android Studio is not needed).

In the GitHub repository, open **Settings > Secrets and variables > Actions** and create these repository secrets:

- `PADREMOTE_KEYSTORE_BASE64`: in PowerShell, copy the keystore's Base64 value to the clipboard with `[Convert]::ToBase64String([IO.File]::ReadAllBytes("$env:USERPROFILE\padremote-release.jks")) | Set-Clipboard`, then paste it into this secret.
- `PADREMOTE_KEYSTORE_PASSWORD`: the keystore password.
- `PADREMOTE_KEY_ALIAS`: `padremote` (or the alias chosen when creating the key).
- `PADREMOTE_KEY_PASSWORD`: the key password.

Then run **Build signed release APK** from the repository's **Actions** tab. It runs JVM tests and uploads `app-release.apk` as the `app-release` artifact. Android will not install this release over a debug-signed APK; uninstall the debug app first (this clears its saved pairing and settings), then pair again. Before future releases, increment `versionCode` in `app/build.gradle.kts` and sign with the same key. Keep the keystore and passwords safe: losing the key prevents updates to existing installs. Do not share the secrets or commit them.

PadRemote is currently for sideloading. Its battery-optimization permission is restricted by Google Play policy; do not publish this build on Play without first removing or redesigning that permission and its setup flow.

## Studio and Island compatibility

| Tool | Detection | Start/stop | Preset/action status |
|---|---|---|---|
| Rainmeter | Executable or App Paths | Start/stop | Presets require a manually documented bang |
| Wallpaper Engine | Executable or App Paths | Start/stop | Pause/play controls use the documented control interface |
| Lively | Executable or App Paths | Start/stop | Play/set-wallpaper actions use supported CLI calls |
| Seelen UI | Executable or App Paths | Start/stop | Resource API remains unverified until a real PC is tested |
| YASB | Executable or App Paths | Start | Stop CLI is unavailable unless the tool documents it |
| Zebar | Executable or App Paths | Start | Stop CLI is unavailable unless the tool documents it |
| GlazeWM | Executable or App Paths | Documented start/exit | Preset actions remain tool-configuration dependent |
| Komorebi | Executable or App Paths | Documented start/stop/reload | Preset actions remain tool-configuration dependent |
| Windhawk | Executable or App Paths | Start | Preset and Disable-all actions remain unavailable until a documented CLI is confirmed |
| PowerToys | Executable or App Paths | Start | Stop CLI is unavailable; terminate only from Tool Hub process ownership |
| Flow Launcher | Executable or App Paths | Start | Stop CLI is unavailable unless the tool documents it |
| TranslucentTB | Executable or App Paths | Start | Stop CLI is unavailable unless the tool documents it |

PadRemote never guesses third-party command-line flags. A catalog action stays unavailable until its tool documents that flag.

### Optional online lookups

- Clipboard text, Shelf paths and launcher actions do not use online lookup services.
- Synced lyrics, weather, and automatic update checks are off by default.
- Update check, when enabled, reads only the latest GitHub release tag over HTTPS and never downloads or applies a release silently.

### Pointer-target regression checklist

1. Start from a normal, non-elevated Windows desktop and pair a phone.
2. Move the cursor in a circle for 30 seconds; verify p99 jitter remains within 1 ms of the pre-Studio baseline.
3. Press each pointer, scroll and keyboard button; verify no QR payload or UDP hot-path format change.
4. Open and close Studio and the Island repeatedly; verify the phone pointer still responds.
5. Apply and restore a native setting; verify pointer speed and enhancement are unchanged outside the server baseline.
6. Kill Studio mid-change and restart; verify the settings journal restores the previous Windows setting.
7. Run a built-in scene, then deliberately fail a later native step; verify rollback and no partial scene state.

## Development and testing

Install Python 3.11 or later, then from the `server` folder:

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests
```

A few firewall tests need Windows and fail or skip on other systems; the GitHub Actions `windows-server` job runs them on Windows.

### Visual review harness

The Studio and Island windows are rendered offscreen and checked automatically (opaque surfaces, clipping, overlap, readable text, hit areas, focus rings and tab order, idle timers) for every page and look, at 1x, 1.25x and 1.5x scale, including large text:

```powershell
python tools/ui_review.py --scales 1 1.25 1.5 --out ui-review
```

CI runs the same harness. Committed review screenshots and reports for each milestone are in `docs/redesign/review/`. The review images use a placeholder text font, so they show layout rather than real wording.

### Redesign status

The Studio redesign is tracked in `PLAN-REDESIGN.md` and `docs/redesign/PROGRESS.md`. Milestones M27 to M31 are merged; M32 and M33 add the Island v2 implementation and Island settings page. Automated checks pass, but manual acceptance on a real Windows PC and a real Android phone is still pending.

## Limitations and troubleshooting

- Pairing and control are local-network only; guest Wi-Fi or router client isolation can block devices from reaching each other.
- If the phone cannot find the PC, check that both devices are on the same network, the Windows network is Private, and the firewall allows PadRemote on the local subnet. Manual IP and PIN pairing is available.
- If the cursor feels too fast and automatic pointer adjustment failed, use the manual fallback above; do not adjust the speed curve to compensate for Windows pointer settings.
- The server cannot control elevated (administrator) windows unless it is also run as administrator, and it cannot type on the Windows lock screen.
- For an APK build failure, open the failed GitHub Actions run and share the final error section. Do not change the pinned Android tool versions without checking first.
