# PadRemote

Turn an Android phone into a wireless trackpad and control panel for your Windows PC, over your local network.

## Features

- **Trackpad and controls:** pointer, scroll and keyboard buttons from your phone.
- **Secure pairing:** QR code or manual IP and PIN, TLS with certificate pinning, and authenticated UDP pointer packets.
- **padstudio:** an optional desktop app for pairing, media, timers, notes, widgets, wallpapers, scenes and settings.
- **Island:** a compact on-screen status and tool panel with configurable placement, shape and modules.
- **Awareness and privacy:** per-app and fullscreen hiding, capture exclusion, camera and microphone indicators, and optional game-mode wallpaper pause.
- **Looks:** eight built-in themes, plus custom themes you can import and export.

## Requirements

| Component | Requirement |
|---|---|
| PC | Windows 10 or 11 |
| Phone | Android 8 or later (10 or later recommended) |
| Network | Same local network; 5 GHz Wi-Fi or wired PC recommended |
| From source | Python 3.11 or later |

## Quick start

### 1. Start the PC server

Download the `PadRemote-windows` artifact from a successful GitHub Actions run, extract it, then run:

```powershell
.\PadRemote.exe
```

Keep the window open while you use PadRemote.

Or run from source, inside the `server` folder:

```powershell
python -m pip install -r requirements.txt
python -m padserver
```

### 2. Install the Android app

Download the `app-debug` artifact from a successful **Build APK** run and install the APK.

### 3. Pair

The QR window opens on first run. You can reopen it from **Pair phone** in the tray menu. In the app, tap the status pill and scan the code, or enter the IP, PIN and TLS SHA-256 fingerprint.

## padstudio and Island

Choose **Open padstudio** from the tray menu, or run:

```powershell
.\PadRemote.exe --studio
.\PadRemote.exe --island
```

Studio pages: Home, Phone, Island, Looks, Widgets, Wallpapers, Tools, Scenes and Settings.

Optional files:

- Wallpapers: `.bmp`, `.jpg`, `.jpeg` or `.png` files in `%APPDATA%\PadRemote\wallpapers`
- Key macros: `%APPDATA%\PadRemote\macros.json` (allowlisted keys only, no scripts)

Studio's Tool Hub detects tools such as Rainmeter, Wallpaper Engine, Lively, PowerToys and Komorebi. Available actions depend on what each tool documents.

## Security and privacy

- Control traffic stays on your local network. QR scanning uses Google Play services.
- **Never expose PadRemote's ports to the internet.** Use a Private Windows network profile.
- Clipboard sync, synced lyrics, weather and update checks are off by default.
- Legacy protocol v1 (`--legacy`) is unencrypted and disabled by default. The current Android app does not support it.

## Changes to Windows settings

While running, the server turns off **Enhance pointer precision** and sets pointer speed to 10 (the 1:1 position). This also affects your physical mouse. It may also adjust the power plan, Wi-Fi power saving and power throttling, and asks Windows to stay awake.

Original settings are restored on normal exit. After a crash, the next start attempts recovery. Stop the server with **Quit** in the tray menu or Ctrl+C.

## Building

**Windows executable**, from the `server` folder:

```powershell
python -m pip install -r requirements-build.txt
.\build_exe.bat
```

Output is written to `server\dist\PadRemote\`. The installer source is `installer\PadRemote.iss`.

**Signed release APK:** add these repository secrets, then run the **Build signed release APK** workflow:

- `PADREMOTE_KEYSTORE_BASE64`
- `PADREMOTE_KEYSTORE_PASSWORD`
- `PADREMOTE_KEY_ALIAS`
- `PADREMOTE_KEY_PASSWORD`

Never commit the keystore or passwords, and keep an offline backup. Uninstall the debug app before installing a release build. This clears its pairing and settings. The app is intended for sideloading, not Google Play in its current form.

## Testing

From the `server` folder:

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests
```

Some firewall tests require Windows.

Visual review of the Studio and Island windows:

```powershell
python tools/ui_review.py --scales 1 1.25 1.5 --out ui-review
```

## Troubleshooting

| Problem | What to try |
|---|---|
| Phone cannot find the PC | Check both are on the same network, set it to Private, and allow PadRemote through the firewall. Guest Wi-Fi and client isolation block connections. |
| Cursor feels too fast | If automatic adjustment failed, turn off **Enhance pointer precision** and set pointer speed to 6/11. |
| Cannot control admin windows | Run the server as administrator. Typing on the lock screen is not supported. |

## Project status

In active development. Automated checks cover the server, app and UI, but acceptance testing on a real Windows PC and Android phone is still pending, including the Island placement (M34) and awareness and privacy (M35) work.

See [PLAN-REDESIGN.md](PLAN-REDESIGN.md) and [docs/redesign/PROGRESS.md](docs/redesign/PROGRESS.md) for details.
