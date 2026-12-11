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

If you prefer the console-only source mode, install Python 3.11 or later, then from the repository's `server` folder run:

```powershell
python -m pip install -r requirements.txt
python -m padserver
```

The tray icon and the automatic QR window start by default; `--no-tray` is the headless switch (`--tray` is still accepted for older shortcuts). The server starts without optional packages, but prints a plain-language note when a feature such as discovery, the tray, the QR window, media controls, or statistics is unavailable. One startup line says whether the tray and QR window started, and why not if they did not.

### Firewall and pairing

On startup, PadRemote adds inbound TCP and UDP rules for the local subnet when it already has permission to do so. If Windows refuses, the server prints the exact firewall commands; run those commands in an elevated PowerShell window, or allow the app on the Private network in Windows Firewall. Do not expose the ports to the public internet. Set the home Wi-Fi network to **Private** in Windows.

In the phone app, tap the status pill and scan the QR code or enter the displayed LAN IP and PIN. After the first pairing, the phone reconnects using its saved token. If discovery does not find the PC, use the displayed IP and PIN.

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

The one-file console executable is written to `server\dist\PadRemote.exe`. The regular GitHub Actions workflow runs the Python server tests and produces the same executable as the `PadRemote-windows` artifact.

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

## Limitations and troubleshooting

- Pairing and control are local-network only; guest Wi-Fi or router client isolation can block devices from reaching each other.
- If the phone cannot find the PC, check that both devices are on the same network, the Windows network is Private, and the firewall allows PadRemote on the local subnet. Manual IP and PIN pairing is available.
- If the cursor feels too fast and automatic pointer adjustment failed, use the manual fallback above; do not adjust the speed curve to compensate for Windows pointer settings.
- The server cannot control elevated (administrator) windows unless it is also run as administrator, and it cannot type on the Windows lock screen.
- For an APK build failure, open the failed GitHub Actions run and share the final error section. Do not change the pinned Android tool versions without checking first.
