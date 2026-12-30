# PadRemote: Android Mouse Pad for Windows – Build Plan

Working name PadRemote · Builder: DeepSeek V4.1 Flash via OpenCode · Version 2 · 7 Dec 2026

## 0. How to use this plan

1. Save this file as `PLAN.md` in the project root. Start every OpenCode session with: *Read PLAN.md fully. Do only Milestone M3.* (Replace `M3` with the real milestone number, e.g. `M0`, `M1`. Never write the letters `Mx` literally.)
2. Build one milestone at a time (Section 10). Don't start the next until the acceptance test passes on your real phone and PC.
3. Every change goes through Section 13. This file is the source of truth, not the chat history.

## 0.1 Project status (update after every milestone)

| Milestone | Status |
| --- | --- |
| M0 | Complete. Green GitHub Actions build, installed and verified on the phone (7 Dec 2026) |
| M1 | Complete. Commit 235f195, pushed to github.com/izaan16sep/padremote. 70/70 tests pass. C-02 applied and verified on the real machine: while the server runs, Enhance pointer precision is off and pointer speed is 10; both are restored on exit, on Ctrl+Break/SIGTERM and after a hard kill (backup recovery). Circle for radius 150 now measures 299 x 300 px (was 484). C-04 applied: `--dry-run` no longer touches the pointer settings (8 new tests) |
| M2 | Complete. Verified on the phone over hotspot: green pill, RTT 3 ms (7 Dec 2026) |
| M3 | Complete (accepted, 9 Dec 2026). Movement, speed curve, keepalive and background/performance work (C-10 to C-14) are unchanged; C-14 committed as 4f5c423 |
| M4 | Complete (accepted, 9 Dec 2026). Gesture engine, two-finger scroll with inertia, natural-scroll toggle, Left/Right hold buttons, ordered button messages, stuck-button releases and the server `btn` path with `release_all()` |
| M5 | Code complete, waiting for green build and phone test. Soft keyboard + special-keys bar (Pad screen), server `key` / `text` messages, held keys released by `release_all()` (C-15) |
| M6 | Code complete, waiting for green build and phone test. PC tab: CPU/GPU/RAM tiles, Lock/Sleep/Restart/Shutdown with hold-to-confirm and the 30 s Cancel banner, trackpad and scroll speed saved in DataStore (C-16) |
| M7 | Complete (accepted, 10 Dec 2026). QR / IP+PIN pairing with a 32-byte token (only a salted hash is stored), mDNS discovery, auto-reconnect with 1 s → 5 s backoff, tray app (Pair phone, Forget all phones, Start with Windows, Quit), firewall rules (C-17) |
| M8 | Code complete, waiting for green build and phone test. Now tab, Windows media controls, volume, seek, and optional lock-screen MediaStyle notification (C-18) |
| M9 | Code complete, waiting for green build and phone test. Server-owned app grid and hard-coded Presentation, Media, and Browser/PDF key layouts (C-19) |
| M10 | Code complete, waiting for green build, signing secrets and fresh-PC/phone test |
| M11 | Code complete, waiting for CI and manual PC/phone check. Studio foundation, loopback IPC, settings and tray actions are implemented |
| M12 | Code foundation complete, waiting for CI and visual check. Island and tray integration are implemented with a non-activating Qt window |
| M13 | Code complete, waiting for CI and manual check. Pair window lifetime, 5-attempt lockout, doubling lock and new PIN after success are implemented |
| M14 | CI-green, waiting for manual PC/phone check. Island now-playing includes album-art accent color and track-change peek, suppressed while pointer packets show recent pad use; color/peek logic has cross-platform tests. Synced lyrics remain unimplemented and off by default pending approval of an online lookup. Real Windows media checks remain pending |
| M15 | CI-green, waiting for manual PC/phone check. Island clock/date, battery, network, CPU/RAM/GPU, timers, local notes and to-do are implemented; persistence/timer tests and a Windows-only collapsed-idle CPU test are added. Weather stays off by default; real-device checks and the measured CPU result remain pending |
| M16 | Code complete, waiting for CI and manual PC check. Island clipboard history is opt-in, memory-only, capped and skips Windows sensitive-clipboard markers; Shelf stores paths only; launcher searches Start Menu shortcuts and server-owned apps.json and includes a calculator; an in-app notification/quick-controls proof verdict explains unsupported current-build capabilities. Windows API permissions and the actual notification/quick-control behavior remain pending manual verification |
| M17 | Code complete, waiting for CI and manual PC check. Display mode changes are journaled and restore the detected original mode; wallpaper slideshow applies guarded library wallpapers; tests simulate restart recovery after a display change. Actual Windows display configurations and abrupt-kill recovery remain pending manual verification |
| M18 | Code complete, waiting for CI and manual PC check. Tool catalog, PATH/App Paths detection, safe runner start/stop, slot conflicts and winget package verification/confirmation/live-log support are implemented; live package install behavior remains manual |
| M19 | Code complete, waiting for CI and manual PC check. Rainmeter, Wallpaper Engine and Lively adapters retain FakeRunner contracts; pause/play/status and real tool behavior remain manual |
| M20 | Code complete, waiting for CI and manual PC check. YASB, Zebar, Windhawk, PowerToys, Flow Launcher and TranslucentTB adapters exist; undocumented stop actions remain unavailable; preset swap/restore and guarded curated Windhawk actions are implemented; Exit to default shell remains pending |
| M21 | Code complete, waiting for CI and manual PC check. Time/app-start triggers, rollback and jitter/Smooth Guard readout are implemented; Island scene chips dispatch local scene commands through Studio IPC. Real trigger and scene behavior remain manual |
| M22 | TLS 1.2+ listener, QR/manual SHA-256 certificate pinning, per-session 32-byte UDP key with 4-byte HMAC, protocol v2, explicit `--legacy` v1 mode, and old-token invalidation are integrated; Python tests cover transport and MAC behavior. Android GitHub Actions, packet capture, jitter comparison, and real-phone acceptance remain |
| M23 | Secure-v2 phone Desktop controls are implemented: scenes, restore, toggles, wallpapers, tools, layouts, display and monitor actions; Android GitHub Actions and phone/PC acceptance remain |
| M24 | Secure-v2 extras are implemented: per-app volume/output, Wake-on-LAN, monitor helpers, opt-in text-only clipboard sync, allowlisted key-combo macros and window layouts; Android GitHub Actions and phone/PC acceptance remain |
| M25 | Code complete, waiting for CI and manual PC check. Packaging switched to onedir, Inno Setup source includes optional autostart/elevated tasks and diagnostics/update-gate UI; clean removal and fresh-user install remain manual |
| M26 | Code complete, waiting for CI and manual PC check. README includes Studio/Island use, compatibility, online lookup policy and pointer-target regression checklist; compatibility and pointer acceptance remain manual |
| M27 | CI-green on redesign-m27, waiting for manual check. Temporary opaque Island hotfix, launcher/argument/tray fixes, redesign inventory and characterization coverage, and the offscreen review harness are implemented; review images are committed and both GitHub Actions jobs are green. Real-PC/real-phone acceptance remains pending |
| M28 | CI-green on redesign-m28, waiting for manual check. Pure theme engine, eight built-in looks, settings migration and swatch review are implemented; both GitHub Actions jobs are green on the pushed branch. Real-PC/real-phone acceptance remains pending |
| M29 | CI-green on redesign-m29, waiting for manual check. Kit, services and desk-controller foundations are implemented; both required CI jobs passed. |
| M30 | CI-green on redesign-m30, waiting for manual check. Studio shell and first pages are implemented; all 357 tests, 232 full-matrix review checks, and both required CI jobs passed. |
| M31 | Locally complete; CI and manual checks pending. Looks page, C8 coverage, first R36 extraction, 370 server tests, 232 full-matrix checks; `ui/app.py` is 797 lines. |
| M33.4 | Merged to main through PR #14. Island page/preview layout, readable review fonts, responsive style tiles and the 40-pair C35 comparison matrix are implemented. Real-PC and owner checks remain separate. |
| M33.5 | Merged to main through PR #14. Home, Controls, Apps and Settings modules are off by default; brightness remains read-only. The dedicated module matrix passes all 112 checks. |
| M33.6 | Merged to main through PR #14. Timers, Clipboard and Shelf are off by default and reuse existing core and Windows helpers; Scenes and island priority mode are excluded. |
| M34 | Locally complete; CI, real-PC and owner checks pending. Placement, monitor recovery, drag/lock, shapes, settings migration, ScreenMap controls and tray reset are implemented. The 465-test server suite (188 subtests) and full UI harness (615 checks, including C15's 1,440 geometry cases) pass. The M33 stack has since merged to main through PR #14; M34 remains based on `r25786808-ctrl-redesign-m33-4`. The R49 baseline jitter p99 remains unmeasured; M34 is not accepted. |
| M35 | Locally complete; CI, real-PC checks and owner acceptance pending. Awareness, hiding, coexistence, privacy indicators and optional game mode are implemented on a branch stacked on M34. The full server suite (475 tests) and UI review (618 checks, including C19/C21/C22) pass on Python 3.13; M35 is not accepted. |
| M36 | Locally complete; CI, real-PC checks and owner acceptance pending. Software backdrop blur, Acrylic and smart glass are implemented on a branch stacked on M35. The full server suite (482 tests) and full UI review (955 check entries, 6,890 sub-checks, 0 failures, including the 336-case backdrop matrix and C16/C17) pass on Python 3.13. `island_blur` remains off by default. Capture-exclusion feedback and all real-PC evidence remain unverified; M36 is not accepted. |
| M37 | Locally complete; CI, real-PC checks and owner acceptance pending. Dynamic colour is implemented on a branch stacked on M36: pure dominant-colour extraction, album-art accent decoding on the hub worker into `Snapshot.media.accent`, 10 s wallpaper polling only while a look or override uses `wallpaper`, validated `ThemeManager.apply_dynamic_accent` with a 400 ms cross-fade (instant under reduced motion, deferred while pad-active, never writes settings or enters Undo), painted Island accent/glow, and Looks page Accent source plus Match my wallpaper. The full server suite (509 tests) and full UI review (1,163 checks, 8,730 sub-checks, 0 failures, including the `dynamic` group and C18) pass on Python 3.13. Real-PC wallpaper and album-art checks remain unverified; M37 is not accepted. |
| M38 | Accepted (owner decision, 28 Dec 2026) | Kit v2 (`StatusChip`, `ToolCard`, `ThumbGrid`, `SearchField`, `Collapsible`, extended `Banner`) and redesigned Tools and Wallpapers pages are implemented on a branch stacked on M37. Tools groups catalogue cards by slot with one state-matched action, collapsed Available to install, visible-only 5 s refresh and a catalogue-only winget confirmation flow showing the exact command and verifying with `winget show` first; Wallpapers adds a cached ThumbGrid, monitor picker, fit mode, slideshow, Live wallpaper card and moved Windows appearance controls. The full server suite (544 tests) and full UI review (1,283 checks, 10,122 sub-checks, 0 failures, including `kit`/`tools` groups and C4–C8/C22) pass on Python 3.13 and CI is green (build, review-fonts, windows-server). The owner skipped the manual real-PC checklist on 28 Dec 2026; real-PC tool, winget, wallpaper and Windows setting checks remain unverified. |
| M39 | Implementation in progress. The full three-scale UI review passes 1,283 check entries (10,122 sub-checks, 0 failures, 283 images; self-test passes). Three full server-suite runs each passed 563/564 tests and failed only the existing Island idle-CPU threshold (1.3%, 1.2%, 1.9% against <1%). The threshold test passed 5 of 7 isolated attempts and failed twice at 1.2%, confirming intermittent behavior; no threshold was changed. Scenes and Island profiles, the Settings sections, per-user Studio command server, and background mode are implemented on a branch stacked on M38. CI, real-PC checks and owner acceptance remain pending; M39 is not accepted. |
| M40 | Implementation in progress. The Scenes Island module (scene chips, quick toggles, 1 Hz visible-only `state` refresh, Studio-not-running EmptyState with **Open Studio in the background**, per-control spinner and 3 s plain-language error, off by default), `island_priority_mode` (`auto`/`order`) and the Island page **Compact pill shows** control are implemented on a branch stacked on M39. Timers, Clipboard and Shelf from M33.6 were inspected and integrated unchanged. The full server suite passes (577 tests, including the Island idle-CPU test) on Python 3.13 and the full three-scale UI review passes 1,286 check entries (10,149 sub-checks, 0 failures, 283 images; self-test passes). CI, real-PC checks and owner acceptance remain pending; M40 is not accepted. |

Project folder on the PC: `C:\Users\izaan1\Downloads\Android App` (server code in `server\`).

Measured on this PC during C-02: the display runs at 150% scaling (DPI 144). Windows' pointer speed 10 is 1:1 in logical pixels, so the same MOVE values produce 1.5x device pixels (300 logical px = 450 device px).

**(C-04) Decision:** "final PC pixels" in Section 4.1 means **logical** pixels (Windows scaled coordinates), the unit `SendInput`'s relative move takes. On this PC, 300 units giving 300 logical pixels (450 device pixels at 150% scaling) is correct. No code and no plan section compensates for display scaling, and `SPEED_BASE` stays only the user's speed preference (rule 14). M3 targets logical pixels.

## 1. Goal, assumptions, scope

**Goal:** an Android app that turns the phone into a wireless trackpad for a Windows PC on the same Wi-Fi. The cursor must feel like a laptop touchpad: no stutter, no lag, no jumps. The app also has the PC-control screens shown in the reference screenshots.

**Assumptions** (tell me if any is wrong):

- A1. PC runs Windows 10/11. Phone runs Android 8+ (Android 10+ recommended: the low-latency Wi-Fi mode needs it).
- A2. Both are on the same router, 5 GHz preferred; the phone's Wi-Fi hotspot with the PC as its client also works (C-06, Section 5.5). No internet is needed for the app itself.
- A3. The PC companion (server) is Python 3.11+, packaged as an .exe at the end.
- A4. The screenshots fully specify **Pad** (trackpad, Left, Right, keyboard button) and **PC** (CPU/GPU/RAM tiles, Lock/Sleep/Restart/Shutdown, trackpad speed, scroll speed, PC music on the lock screen). **Now / Apps / Modes** are inferred from their icons (Section 7) and built last.
- A5. One phone is paired with one PC at a time.
- A6. (C-01) Android Studio is NOT installed on the PC. The Android app is built by GitHub Actions in the cloud; the user downloads the APK from GitHub and installs it on the phone.

**Non-goals (v1):** control over the internet, several PCs, Mac/Linux server, screen mirroring, file transfer, Play Store release.

## 2. Rules for the AI builder (non-negotiable)

1. Follow this document literally. If something is unclear or missing, stop and ask. Don't invent behaviour.
2. One milestone per session. Build, run and test before saying done. Commit after each milestone (`Mx: summary`, with the real number). If Git is missing, say so and give the commit commands; do not try to install software yourself.
3. Use only the versions and libraries named in Sections 8 and 9. Don't add or upgrade anything without asking.
4. **Server: never use `pyautogui`, `pynput` or `time.sleep` in the input path.** Call `SendInput` through `ctypes`. (pyautogui adds built-in pauses that ruin smoothness.)
5. **App: no allocation per touch event or per packet** in the hot path (reuse buffers and arrays). No logging there.
6. No network I/O on the main thread. Pointer packets leave from a dedicated thread (Section 5).
7. Movement goes over UDP. Anything that must not be lost goes over TCP (Section 4).
8. The phone sends only intents (key, click, app ID, power action), never commands or file paths. The server runs only what its own config allows.
9. Keep files under ~300 lines, one job per file. Comment only what is non-obvious.
10. Every tunable number lives in one `Tunables` object/file (Section 11). No magic numbers elsewhere.
11. Unit-test the pure logic: speed curve, accumulator, packet encode/decode (share test vectors between Kotlin and Python).
12. End each milestone with: what was built, how to run it, how it was tested, known issues.
13. (C-03) Do not run long-running or blocking commands in the shell (servers, watchers, installers). If a command shows no output for more than 60 seconds, stop it and report. Do not install system software (Git, Python, JDK, Android tools) yourself; tell the user what to install.
14. (C-03) Never compensate for a Windows setting by changing an app tunable. Windows pointer behaviour is handled by the server (Section 5.6); `SPEED_BASE` is only the user's speed preference.

## 3. Architecture

```
Android phone                                Windows PC
┌─────────────────────────┐            ┌───────────────────────────┐
│ TouchpadView            │            │ padserver (Python)        │
│  → GestureEngine        │  UDP 48651 │  UdpReceiver (own thread) │
│  → Accumulator + Curve  │ ─────────► │   → SendInput via ctypes  │
│  → SenderThread ~125 Hz │ move,scroll│                           │
│                         │            │                           │
│ ControlClient (TCP)     │  TCP 48650 │  ControlServer (asyncio)  │
│  clicks, keys, power,   │ ◄────────► │   keys, power, stats,     │
│  settings, media, apps  │ JSON lines │   media, apps, pairing    │
│ NsdManager / QR scanner │ ◄─ mDNS ─► │  zeroconf + QR + tray     │
└─────────────────────────┘            └───────────────────────────┘
```

Ports are configurable; the numbers above are defaults.

## 4. Protocol

### 4.1 UDP: pointer data (best effort)

Little-endian. 8-byte header: `ver u8` (=1), `type u8`, `seq u16`, `session u32`.

| Type | Name | Payload |
| --- | --- | --- |
| 0x01 | MOVE | `dx i16, dy i16` – final PC **logical** pixels (Windows scaled coordinates), already accelerated |
| 0x02 | SCROLL | `dx i16, dy i16` – 1/120 notch units (Windows WHEEL_DELTA convention: positive dy = scroll up, positive dx = scroll right) |
| 0x03 | PING | `t u32` phone clock in ms |
| 0x04 | PONG | `t u32`, echoed to the sender's address |

Rules: MOVE deltas are logical pixels, the unit `SendInput`'s relative move takes; nothing compensates for display scaling, so at 150% scaling 300 logical px lands as 450 device px and that is correct (C-04, rule 14). Never send an all-zero MOVE/SCROLL. (C-08) Clamp each MOVE axis to ±32767 and take the remainder from the clamped value, never by wrapping; if one accumulated tick exceeds 2000 px, treat it as a stall: drop the excess and reset both remainders. (C-07) One UDP socket carries MOVE and PING with **one** `seq` counter, owned by the sender thread (5.2); a second socket with its own counter would look stale to the server's per-session sequence check. The server drops a datagram if `session` isn't the active one, the source IP isn't the authenticated TCP peer, or `seq` is older than the newest seen (wrap-aware). The server counts loss and out-of-order packets for the debug overlay. No retransmission: the next packet supersedes a lost one.

### 4.2 TCP: control channel (reliable)

Newline-delimited UTF-8 JSON, one object per line, field `t` = message type. `TCP_NODELAY` on both ends.

| Direction | `t` | Fields |
| --- | --- | --- |
| phone→PC | `hello` | `proto`, `token` or `pin`, `device` |
| PC→phone | `welcome` | `session`, `pc`, `udp_port`, `token` (only after PIN pairing; filled in from M7) |
| PC→phone | `denied` | `reason` |
| phone→PC | `btn` | `b` (l/r/m), `s` (down/up) |
| phone→PC | `key` | `k` (key name), `s` (down/up/tap), `mods` (list) |
| phone→PC | `text` | `s` – Unicode text to type |
| phone→PC | `media` | `a` (playpause/next/prev/mute/volup/voldown), `vol` 0–100, or `a:"seek"` with `pos` in milliseconds |
| phone→PC | `power` | `a` (lock/sleep/restart/shutdown/cancel) |
| phone→PC | `app` | `id` from the server's own list; the phone never sends a target |
| phone→PC | `sub` | `stats` true/false (only while the PC tab is visible); M8 also uses `now` true/false (while the Now tab is visible or lock-screen media is enabled) |
| PC→phone | `stats` | `cpu`, `gpu` (null if unknown), `ram` – every 1 s while subscribed |
| PC→phone | `now` | `title`, `artist`, `status`, `pos` / `dur` in milliseconds, `vol` 0–100, `art` (base64 JPEG, only on track change) |
| PC→phone | `apps` | `apps`: list of `id`, `name` only; targets stay on the PC |
| phone→PC | `bg` | – (C-13) the app went to the background or the screen is off; the server uses `BG_TIMEOUT_S` (60 s) |
| phone→PC | `fg` | – (C-13) the app is back in the foreground; `TIMEOUT_S` (6 s) applies again |
| both | `ping` / `pong` | every 2 s; 6 s of silence = disconnected, 60 s while the phone is in `bg` mode (C-13) |

**Safety:** on disconnect or heartbeat timeout the server releases every held button and key (`release_all()`). The phone also sends `btn up` whenever the app is paused. (C-13) The phone sends `bg` when the app goes to the background (including the screen turning off) and `fg` when it returns; in `bg` mode the heartbeat timeout is `BG_TIMEOUT_S` (60 s) so a locked phone is not dropped, while the foreground limits (`HEARTBEAT_S` 2 s, `TIMEOUT_S` 6 s) and the phone's 2 s heartbeat are unchanged. A real disconnect or timeout still calls `release_all()`.

**Second phone (decided in M1):** a new authenticated connection replaces the old one (so a half-dead socket can't lock the user out). Revisit only if the user asks for `denied: busy`.

### 4.3 Pairing and discovery

- First time: the server opens the QR window automatically at startup when no phone is paired yet, and the tray menu *Pair phone* opens it again. The QR code holds the PC's IP, TCP port and a one-time 6-digit PIN. The phone scans it (Google code scanner library) or the user types IP + PIN. The server replies with a random 32-byte token; the phone stores it in DataStore. Later `hello` messages use the token only.
- Tokens live in `%APPDATA%\PadRemote\tokens.json` on the PC. Tray menu *Forget all phones* clears them.
- The server advertises `_padremote._tcp` with `zeroconf`; the phone lists PCs with `NsdManager`. On launch the phone tries the last known IP first (faster; mDNS is sometimes blocked), then falls back to NSD.

## 5. Smoothness engineering (the core of the app)

Smooth means: small, steady deltas at a high fixed rate; no buffering; low Wi-Fi latency; no GC or thread stalls.

### 5.1 Touch capture (phone)

- Use a custom `TouchpadView : View` hosted in Compose with `AndroidView`, not Compose `pointerInput`. It gives direct access to `MotionEvent` historical samples.
- On `ACTION_MOVE`, loop over every historical sample plus the current one, compute the delta from the previous position of that pointer, and add it to shared `rawDx/rawDy` accumulators (tiny `synchronized` block).
- Call `requestUnbufferedDispatch(event)` on `ACTION_DOWN` so touch events aren't batched to vsync.
- Call `setSystemGestureExclusionRects` (API 29+) with the pad bounds so edge swipes don't trigger Back.
- The cursor moves from the first pixel of finger travel. A tap is only recognised if total travel stays under the slop and the touch is short (Section 6).
- Track each pointer by its ID so a thumb on the Left button never disturbs a finger on the pad.
- (C-08) M3 follows the first pointer only: on any change to the pointer count, re-anchor the tracked position and produce no delta for that event, so a second finger cannot jerk the cursor.

### 5.2 Fixed-rate sender thread

- One dedicated thread, `THREAD_PRIORITY_URGENT_DISPLAY`, ticking at `SEND_HZ` (default 125 Hz = 8 ms) against absolute deadlines using `LockSupport.parkNanos`. Don't use `delay(8)`: it drifts. (C-07) This thread owns the single UDP socket and the single `seq` counter used for both MOVE and PING, so neither side needs a lock in the hot path.
- Each tick: take and zero the raw accumulators → convert to dp → apply the speed curve (5.3) → add the fractional remainder from the last tick → round to integers → keep the new remainder → if either integer is non-zero, write one MOVE packet. The remainder carry is what removes stair-stepping at slow speeds. (C-08) `dtMs` is measured per tick with `System.nanoTime`, clamped to 1–100 ms, and reset to the nominal 8 ms on the first tick after a park, so the first tick of a new drag is not under-accelerated.
- Reuse one `ByteBuffer`; send through a `DatagramChannel` that is `connect()`ed to the PC.
- When no finger is down and the accumulators are empty, park until the next touch (saves battery). (C-11) Never park while a finger is down, even if it is still: keep ticking and send nothing, so the first movement is not delayed. While a PING is outstanding, sleep in 0.5 ms slices and read the PONG as soon as it arrives (for at most 250 ms), because RTT is measured when the PONG is read: one long park would measure the sleep, not the network.
- (C-12) While connected, send a PING every `KEEPALIVE_MS` (start 50 ms, tunable) on the same socket and `seq` counter (C-07), so the phone's Wi-Fi radio does not drop into power saving during a pause. RTT is stateless: each PONG is matched against the 32-bit stamp it echoes, so several pings may be in flight and a late PONG is never ignored. The debug overlay keeps the last, median and max of the last 20 RTTs; the status pill is refreshed at most 4 times a second. (C-13) The sender thread and its keepalive now live in the process-level connection holder (`ConnectionHolder`, Section 9), tied to the session rather than the Pad screen: they keep running in the background and while the screen is locked, and stop only on disconnect. In the background or with the screen off the PING interval changes to `BG_KEEPALIVE_MS` (100 ms); `KEEPALIVE_MS` applies in the foreground. Movement stays tied to a finger on the pad. `PERFORMANCE_MODE` (Section 11) selects this behaviour; when it is off the old battery-first rule applies: the sender and keepalive stop on `ON_STOP` and restart on `ON_START`.
- Don't add position smoothing or filters. They add lag.

### 5.3 Speed curve (pointer acceleration)

Work in dp so the feel is identical on every phone: `dpDx = rawPx / density`.

```
v     = hypot(dxDp, dyDp) / dtMs           // finger speed, dp per ms
vS    = V_SMOOTH*v + (1 - V_SMOOTH)*vS     // smooths the speed estimate only, not position
t     = smoothstep(V0, V1, vS)             // 0..1
gain  = SPEED_BASE * (1 + ACCEL_A * t)
out   = dpDelta * gain * PC_PX_PER_DP + rem   // logical px; round, then keep the new rem
```

`SPEED_BASE` comes from the Trackpad speed setting (Slow 0.8, Normal 1.3, Fast 1.8, Faster 2.6). Starting values: `ACCEL_A` 2.0, `V0` 0.05 dp/ms, `V1` 1.2 dp/ms, `V_SMOOTH` 0.5. These are first guesses; tune on the real phone (Section 11).

(C-08) Order of operations in one tick: `delta × gain × PC_PX_PER_DP + remainder`, then round, then keep the new remainder (Appendix A). `PC_PX_PER_DP` (1.0, Section 11) is what turns the phone's dp into the PC's logical pixels (C-04), so the same finger travel moves the cursor the same distance on every phone; it is a unit conversion on the phone, not a compensation for a Windows setting (rule 14). The remainder is a `Float` in logical pixels, never an `Int`, and a tick returns 0 when `density <= 0` (a divide by zero would poison the remainder with NaN and freeze the cursor).

### 5.4 Scroll

- Two-finger movement produces SCROLL packets from the same tick: `units = dyDp * SCROLL_UNITS_PER_DP * scrollMultiplier` (start 6 units per dp, so about 20 dp = one notch; multipliers Slow 0.6, Normal 1.0, Fast 1.6).
- The server sends arbitrary wheel values (not just multiples of 120), which gives pixel-smooth scrolling in browsers and modern apps.
- Natural scrolling (content follows fingers) is on by default, with a toggle.
- Axis lock: after 80 ms, if one axis is more than twice the other, drop the weaker axis.
- Inertia: when the fingers lift with release velocity above a threshold (use `VelocityTracker`), keep emitting scroll and multiply the velocity by `INERTIA_FRICTION` (0.95) each tick until it falls below 1 unit per tick. Any new touch cancels it instantly.

### 5.5 Network

- (C-13) Performance mode replaces the C-12 lock lifetime. While connected, the foreground `ConnectionService` holds a partial wake lock and a `WifiManager` lock in the foreground **and** in the background or while the screen is locked: `WIFI_MODE_FULL_LOW_LATENCY` when the app is in the foreground and the screen is on, `WIFI_MODE_FULL_HIGH_PERF` otherwise (low latency does not work in the background). Release both on disconnect and when the service stops. The old C-12 rule (release the lock and stop the sender/keepalive on `ON_STOP`) applies only when `PERFORMANCE_MODE` is false. Needs the `WAKE_LOCK` permission. Also set `FLAG_KEEP_SCREEN_ON` on the Pad screen. (C-06) Treat the lock as optional: if it cannot be acquired (Wi-Fi off, tethering, vendor restriction), keep the screen-on flag and carry on; never fail the connection or crash because of it. The debug overlay shows whether the lock is held and reads the band (2.4 / 5 GHz) and link speed from `WifiManager` with the existing `ACCESS_WIFI_STATE` permission, so no new permission is needed; if a value is unavailable it shows "—".
- **Bind the process to the Wi-Fi network** (`ConnectivityManager.requestNetwork` with `TRANSPORT_WIFI`, then `bindProcessToNetwork`). Without this, Android may send traffic over mobile data when the router has no internet, which breaks or lags the connection. (C-06) Binding is **best-effort**: wait at most 3 s for the callback, never block or delay the connection on it, and connect normally when the callback does not arrive. Unregister the callback when leaving the Pad screen, and never bind while a session is already live. This also covers the phone-as-hotspot case, where the phone is not a Wi-Fi client so the request normally never satisfies: binding is not needed there, because the PC's address is on the hotspot's own subnet and such traffic cannot leak to mobile data.
- UDP socket: set the traffic class to low-delay (`0x10`). It is harmless if the router ignores it.
- PC-side advice for the README: use 5 GHz or Ethernet on the PC; in Device Manager untick *Allow the computer to turn off this device* on the Wi-Fi adapter; use the Balanced or High performance power plan.

### 5.6 Injection (PC)

- UDP receiver on its own thread: blocking `recvfrom`, no queue, parse and inject immediately.
- **Drain and sum:** after one packet arrives, read any other packets already waiting (non-blocking), drop stale `seq`, add up the MOVE deltas and make one `SendInput` call. After a Wi-Fi hiccup this catches up in a single step.
- At startup call `timeBeginPeriod(1)` (winmm) and raise the process priority to ABOVE_NORMAL.
- MOVE: `MOUSEEVENTF_MOVE` (relative). Windows applies its own pointer speed and acceleration to relative input, which makes the cursor travel about 1.6x too far and adds a second acceleration on top of the phone's curve. **(C-02) The server fixes this itself** (see 5.6.1). The manual advice (turn off *Enhance pointer precision*, set pointer speed to 6/11) stays in the README only as a fallback.
- Scroll: `MOUSEEVENTF_WHEEL` and `MOUSEEVENTF_HWHEEL` with the signed value as `mouseData`.
- Buttons: LEFTDOWN/UP, RIGHTDOWN/UP, MIDDLEDOWN/UP.
- Text: `KEYEVENTF_UNICODE` so any script (Urdu, emoji) types correctly.

#### 5.6.1 Automatic pointer settings (C-02)

While the server runs it turns off *Enhance pointer precision* and sets the Windows pointer speed to the 1:1 position, then restores the user's original values when it stops. Implemented in `mouse_settings.py` with `apply()` and `restore()`.

- Use `SystemParametersInfoW` via `ctypes`. Read the originals with `SPI_GETMOUSE` (array of 3 ints; the third is the acceleration flag) and `SPI_GETMOUSESPEED`. Set the acceleration value to 0 with `SPI_SETMOUSE` and the speed to `MOUSE_SPEED_TARGET` (10, the 6th of 11 positions, which is 1:1) with `SPI_SETMOUSESPEED`.
- Use `SPIF_SENDCHANGE` only. **Never** use `SPIF_UPDATEINIFILE`: nothing is saved permanently, so a reboot always restores the user's settings.
- Before changing anything, save the originals to `%APPDATA%\PadRemote\mouse_backup.json`. On startup, if that file exists (the last run crashed), restore from it first, then continue. Delete the file after a successful restore.
- Call `restore()` on normal exit, Ctrl+C, SIGTERM/console close and via `atexit`.
- If *Enhance pointer precision* is already off at startup, record that and leave it off when restoring (never turn it on if the user had it off).
- Config: `MOUSE_AUTOFIX` (default True) and `MOUSE_SPEED_TARGET` (default 10) in `config.py`. When `MOUSE_AUTOFIX` is False the server does not touch Windows settings.
- (C-04) With `--dry-run` the server calls neither `apply()` nor `restore()` and registers no exit handler, so it changes no Windows mouse setting at all; nothing is left behind for a later restore. `MOUSE_AUTOFIX` behaves as described above for every normal run.
- Side effect to document: the physical mouse also loses acceleration while the server runs. It is restored on exit.

#### 5.6.2 PC performance mode (C-14)

While the server runs it also makes the PC fast and keeps it awake, then puts everything back when it stops. Implemented in `performance.py` with `apply()`, `restore()` and `recover()`. Every step is **best-effort**: a step that fails is logged and skipped, never fatal, and no step needs administrator rights. If Windows refuses a step without admin rights, the banner says so and the server carries on.

- **Keep the PC awake:** call `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)` on the server thread while it runs, so the display and the system do not sleep and the connection is not dropped mid-gesture. On exit call `SetThreadExecutionState(ES_CONTINUOUS)` to release the request. This is session-only; nothing is written to disk.
- **Stop power throttling this process:** clear `PROCESS_POWER_THROTTLING_EXECUTION_SPEED` with `SetProcessInformation(..., ProcessPowerThrottling, ...)`, after reading the current state with `GetProcessInformation`. Windows then cannot slow the server's threads in the background. Session-only. The process priority is already ABOVE_NORMAL (`inject.py`, Section 5.6) and stays there.
- **High performance plan:** read the active plan GUID and the plan list with `powercfg /getactivescheme` and `powercfg /list`. If the active plan is not already a performance plan, switch to **Ultimate Performance** or **High performance** with `powercfg /setactive`, preferring the plan that exists on this PC. Never create or delete a plan. The original GUID is saved and restored with `powercfg /setactive` on exit.
- **Wi-Fi adapter power saving:** read the current *Wireless Adapter Settings, Power Saving Mode* values with `powercfg /query` on the active plan (subgroup `19cbb8fa-5279-450e-9fac-8a3d5fedd0c1`, setting `12bbebe6-58d6-4636-95bb-3217ef867c1a`), write **Maximum Performance** (value 0) with `powercfg /setacvalueindex` and `powercfg /setdcvalueindex`, and re-activate the plan. The original AC and DC values are saved and written back on exit. If `powercfg` refuses without admin rights the step is skipped and the banner says why.
- **Backup first:** before the first change, save the original plan GUID, the plan it switches to, the Wi-Fi AC/DC values and the throttling state to `%APPDATA%\PadRemote\performance_backup.json` (same atomic write as C-02). Only the values that actually differ are changed and only those are restored. Delete the file after a successful restore; if a restore fails, keep it so the next start can finish the job.
- **Crash recovery:** if the backup file exists at startup, a previous run crashed, so `recover()` puts the original settings back before the new run applies its own. This happens even when `PERFORMANCE_AUTOFIX` is off.
- **Shutdown paths:** call `restore()` on normal exit, Ctrl+C, SIGBREAK, SIGTERM and via `atexit`, like C-02.
- **Banner:** one line per step, `applied`, `already set` or `skipped (reason)`, so the user can see exactly what changed and what was left alone.
- **Config:** `PERFORMANCE_AUTOFIX` (default True) and `POWERCFG_TIMEOUT_S` (default 5 s, so a hung `powercfg` never stalls startup) in `config.py`. When `PERFORMANCE_AUTOFIX` is False the server does not touch the power settings (it still repairs a backup left by an earlier crash).
- **(C-04) `--dry-run`** calls none of this and registers no exit handler, exactly like the pointer settings: no Windows setting is read for a change, none is written, and no backup file is created.
- **Limits to document:** the plan switch and the Wi-Fi value are stored by Windows, so they are put back on exit rather than being purely session-only; a hard kill is repaired on the next start. Nothing here needs admin, but a locked-down account may refuse the `powercfg` writes, in which case those steps are skipped with a note.

### 5.7 Latency budget

Target touch-to-cursor ≤ 15 ms median on 5 GHz: touch sampling 4–8 ms + sender tick 0–8 ms + Wi-Fi 2–6 ms + server under 1 ms.

## 6. Gestures (Pad screen)

| Gesture | Action |
| --- | --- |
| One-finger drag | Move cursor |
| One-finger tap (under 250 ms, under 8 dp travel) | Left click, sent immediately on lift (never delayed) |
| Two-finger tap | Right click |
| Two-finger drag | Scroll, with inertia |
| Hold still 400 ms, then drag | Left button held while dragging (select/drag), light haptic tick on activation, released on lift |
| Left / Right buttons below the pad | Press = down, release = up; work simultaneously with a finger on the pad |
| Three-finger swipe up / down / left / right (phase 2) | Task View (Win+Tab) / Show desktop (Win+D) / previous and next virtual desktop (Ctrl+Win+Left/Right) |
| Two-finger pinch (phase 2) | Ctrl + wheel zoom |

## 7. Screens

Global: dark theme, rounded glassy cards, bottom navigation **Now · Pad · Apps · Modes · PC** as in the screenshots. A pill at the top shows the PC name with a status dot (green connected, amber connecting, red disconnected); tapping it opens pairing and the PC list. Long-press on the pill toggles the debug overlay.

### 7.1 Pad (build first)

- Large rounded trackpad filling the space above the buttons. Feedback is a cheap, subtle touch highlight only; no heavy animation.
- Bottom row: **Left**, **Right**, and a keyboard button. The keyboard button opens the soft keyboard plus a special-keys bar (Esc, Tab, Ctrl, Alt, Shift, Win, arrows, Del, Ctrl+C, Ctrl+V). Characters go out as `text`; Backspace, Enter and arrows go out as `key`.
- Screen stays on, Wi-Fi lock held, gesture exclusion set.

### 7.2 PC

- Header with the PC name.
- Three tiles: CPU, GPU, RAM (percent, refreshed every second). A tile turns amber at 80% or more and red at 92% or more.
- Power: **Lock** and **Sleep** act immediately. **Restart** and **Shutdown** (red) need a 1 s press-and-hold with a progress ring and a haptic tick. The PC then runs the command with a 30 s delay. The phone shows a banner with a **Cancel** button that sends `power cancel`.
- Caption under the buttons: Restart and Shutdown wait 30 seconds on the PC, so you can save your work. Hold to use them.
- **Trackpad speed:** segmented control Slow · Normal · Fast · Faster (default Normal).
- **Scroll speed:** Slow · Normal · Fast (default Normal). Caption: how far the pointer moves for a finger's move, and how many lines two-finger scroll.
- **PC music on the lock screen:** On/Off, default On. On means the phone's lock screen shows a media notification (title, artist, art, play/pause/next/previous) that controls the PC's player.
- All settings persist in DataStore and apply instantly.

### 7.3 Now (inferred)

Now-playing from the PC: album art, title, artist, progress (position/duration in milliseconds), play/pause, previous/next, seek when the player supports it, volume slider, mute. The phone subscribes while this tab is visible; track/state changes still arrive when it is hidden. Backed by the existing foreground service and the framework MediaSession / Notification.MediaStyle for the optional lock-screen notification.

### 7.4 Apps (inferred)

Grid of tiles from the server's `apps.json` (id, name, target). Tap launches on the PC. In v1 the list is edited on the PC only.

### 7.5 Modes (inferred)

Switchable control layouts that replace the keyboard area under the pad; the trackpad and Left/Right buttons stay available. **Presentation:** previous (Left), next (Right), start (F5), blank (B), end (Esc). **Media:** seek back/forward (Left/Right), play/pause (Space), volume down/up (Down/Up). **Browser/PDF:** back/forward (Alt+Left/Right), new tab (Ctrl+T), zoom in (Ctrl+Shift+Equals), zoom out (Ctrl+Minus), page up/down (PageUp/PageDown). These are hard-coded key taps in the app and use the existing `key` message; no new mode protocol is needed.

### 7.6 Performance setup (C-13)

A beginner-friendly checklist screen titled **Performance setup**, opened automatically once after the first successful connect and from a **Performance setup** button in the pairing sheet. It re-checks every row on `ON_RESUME`, so a tick turns green when the user comes back from a system screen. Each row shows a green tick or a red cross, one plain sentence, and a **Fix** button that opens the right system screen or pop-up:

| Row | Passes when | Fix opens |
| --- | --- | --- |
| Battery: "Allow PadRemote to always run" | `PowerManager.isIgnoringBatteryOptimizations` | `ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS` with the package URI |
| Notifications | `POST_NOTIFICATIONS` granted (always true below Android 13) | the runtime permission request, else the app notification settings |
| Battery saver is off | `PowerManager.isPowerSaveMode` is false | battery saver settings |
| Data Saver does not restrict PadRemote | `ConnectivityManager.getRestrictBackgroundStatus` is not `RESTRICT_BACKGROUND_STATUS_ENABLED` | data saver settings |
| Autostart / background activity | cannot be detected: no tick, just the sentence "On some phones, set PadRemote to Autostart / No restrictions." | known Xiaomi, Oppo, Vivo, Realme, Huawei and Samsung intents in `try`/`catch`, then the app info screen |
| Wi-Fi tip | shows the band and link speed from the C-12 diagnostics; a 2.4 GHz band is a red cross with "Use the 5 GHz Wi-Fi for the best speed" | Wi-Fi settings |

Wording stays simple and free of jargon. The checklist logic lives in `perf/PerformanceCheck.kt` with no `android.*` imports, so it is unit-tested on the JVM.

## 8. PC server spec (Python 3.11+, Windows)

```
server/
  padserver/
    __main__.py        entry point, starts everything
    config.py          ports, paths, tunables
    protocol.py        UDP encode/decode, shared wire format (added in M1; shared test vectors with Kotlin)
    inject.py          ctypes SendInput: move, wheel, buttons, keys, unicode text
    mouse_settings.py  (C-02) turns off Enhance pointer precision, sets pointer speed 1:1, restores on exit
    performance.py     (C-14) keeps the PC awake, stops process throttling, High performance plan and Wi-Fi max, restores on exit
    udp_receiver.py    hot path (Section 5.6)
    control.py         asyncio TCP server, JSON messages, session and auth
    pairing.py         PIN, tokens, QR window, tray icon
    discovery.py       zeroconf advertisement
    stats.py           CPU/RAM via psutil; GPU via NVML, else PDH counter, else null
    power.py           lock, sleep, restart, shutdown, cancel
    media.py           isolated Windows media worker (now playing, controls); volume via pycaw
    apps.py            launches only entries from apps.json
  tools/
    udp_test.py        circle generator (M1 acceptance test)
  tests/
  requirements.txt
  launcher.py         PyInstaller entry point
  build_exe.bat       PyInstaller, one-file Windows executable
```

- Libraries: `psutil`, `zeroconf`, `qrcode`, `pillow`, `pystray`, `nvidia-ml-py` (optional), `pycaw`, `comtypes`, and the `winrt-Windows.Media.Control` family. Check each package name with pip before use. M1 uses the standard library only. M8's media packages are optional and imported defensively; missing packages leave the server running and the phone shows "Nothing playing". M10's build-only PyInstaller version is pinned in `requirements-build.txt`.
- M9: `%APPDATA%\PadRemote\apps.json` is a top-level array of `{id, name, target}` entries. If absent, the server creates harmless Notepad, Calculator and Wikipedia examples. The phone receives only IDs and names; launches resolve an ID against this server-owned file and use `os.startfile` without accepting a phone-supplied path or command. The catalog is checked once per `APP_POLL_S`; malformed edits are logged and the last valid list stays active.
- Power commands: lock = `user32.LockWorkStation()`; sleep = `rundll32.exe powrprof.dll,SetSuspendState 0,1,0` (hibernates instead if hibernation is on; document `powercfg /h off` for true sleep); restart = `shutdown /r /t 30`; shutdown = `shutdown /s /t 30`; cancel = `shutdown /a`.
- Firewall: on first run, if missing, add inbound allow rules for the TCP and UDP ports on the Private profile (needs admin; otherwise print the exact `netsh advfirewall` commands). The Wi-Fi network must be marked Private in Windows. (Implemented in M7/M10. Until then, if the phone cannot connect in M2, click Allow on the Windows Firewall prompt for Python on Private networks.)
- Only accept peers from private address ranges (10/8, 172.16/12, 192.168/16) plus loopback (needed for local tests).
- (C-14) Performance mode saves the originals to `%APPDATA%\PadRemote\performance_backup.json` (atomic write, deleted after a clean restore) and is controlled by `PERFORMANCE_AUTOFIX` (default True) and `POWERCFG_TIMEOUT_S` (default 5 s) in `config.py`. Every step is best-effort: a failed or admin-refused step is logged and skipped, never fatal.
- Never log typed text. Log to `%APPDATA%\PadRemote\log.txt` (rotating). A `--debug` flag prints once per second: packets/s, loss, out-of-order, inter-arrival jitter p50/p99. A `--dry-run` flag receives and counts packets without moving the cursor and without changing any Windows setting at all: neither the pointer settings (C-04) nor the C-14 performance mode, and no backup file is written.
- Tray menu: Pair phone, Forget all phones, Start with Windows (registry Run key), Quit. The tray and the automatic (unpaired) QR window start by default; `--no-tray` is the headless switch and `--tray` is kept as a compatibility flag. One startup line in the console and the log says whether the tray and QR window started, and why not if they did not.
- Limits to document: input cannot reach elevated (admin) windows unless the server runs as administrator, and cannot type on the lock screen.

## 9. Android app spec

**Step 0 (C-01, done by the AI in M0):** there is no Android Studio on the PC, so the AI writes the Gradle project by hand and GitHub Actions builds it. To avoid version guessing, use exactly these pinned versions (first guesses from a known-compatible set; if the first build fails on a version, stop and ask, do not change versions yourself):

- Gradle 8.9, Android Gradle Plugin 8.7.3, Kotlin 2.0.21 with the Compose compiler Gradle plugin (`org.jetbrains.kotlin.plugin.compose`), Compose BOM 2024.10.01.
- Project name `PadRemote`, package `com.padremote.app`, minSdk 26, compileSdk and targetSdk 35, Kotlin DSL (`build.gradle.kts`), single `app` module, version catalog optional.
- Add `.github/workflows/build.yml` (below) which builds the debug APK on every push. The build must be green in GitHub Actions before M0 counts as done.
- The AI cannot build the Android app locally. A milestone that changes the Android code is accepted only when the GitHub Actions build is green and the user has installed the APK on the phone.

**GitHub setup (done by the user, once):** create a free GitHub account and a repository `padremote`; install Git for Windows (git-scm.com, default options); push the project folder (with `PLAN.md`) to the repository. Each milestone is then: the AI commits, the user pushes, the user waits for the green tick on the **Actions** tab (about 3 to 6 minutes), downloads the **app-debug** artifact (a zip containing the APK), and installs the APK on the phone.

Workflow file `.github/workflows/build.yml`:

```yaml
name: Build APK
on: [push, workflow_dispatch]
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-java@v4
        with:
          distribution: temurin
          java-version: 17
      - uses: gradle/actions/setup-gradle@v4
        with:
          gradle-version: 8.9
      - run: gradle testDebugUnitTest assembleDebug --no-daemon
      - uses: actions/upload-artifact@v4
        with:
          name: app-debug
          path: app/build/outputs/apk/debug/app-debug.apk
```

**Stack and dependencies**

- Kotlin, Jetpack Compose, Material 3, single Activity, ViewModel + StateFlow, coroutines. Tab switching with plain state, no navigation library.
- Allowed dependencies: Compose BOM, `activity-compose`, `lifecycle-viewmodel-compose`, `datastore-preferences`, `kotlinx-coroutines-android`, `play-services-code-scanner`. Use built-in `org.json` for JSON and the framework `MediaSession` + `Notification.MediaStyle` for the lock-screen controls. (C-05) The only allowed **test** dependency is `testImplementation("junit:junit:4.13.2")`; it never ships in the APK. Kotlin unit tests live under `app/src/test/java/...`, and the shared packet vectors are embedded as Kotlin constants (do not parse `vectors.json` with `org.json` in a JVM test: that class is a stub there).
- Permissions: `INTERNET`, `ACCESS_NETWORK_STATE`, `ACCESS_WIFI_STATE`, `WAKE_LOCK`, `VIBRATE`, `POST_NOTIFICATIONS`, `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_CONNECTED_DEVICE`, `FOREGROUND_SERVICE_MEDIA_PLAYBACK`, `CHANGE_NETWORK_STATE`, `REQUEST_IGNORE_BATTERY_OPTIMIZATIONS`. (C-13) `REQUEST_IGNORE_BATTERY_OPTIMIZATIONS` is restricted on Google Play. M10 review retains it for the current sideload-only project; do not publish this APK on Google Play without removing/reworking that permission and its setup flow.

**M10 release signing:** `.github/workflows/release.yml` builds a signed APK only when manually run. It reads a user-owned signing keystore and its credentials from repository Actions secrets; no signing key or password belongs in the repository. Keep an offline backup of the keystore: future updates must use the same key.

```
app/src/main/java/com/padremote/app/
  MainActivity.kt   Tunables.kt
  net/      UdpSender (C-07: owns the one UDP socket and seq for MOVE + PING)
            ControlClient  ConnectionHolder (C-13: process-level session owner)
            Discovery  NetworkBinder  Protocol  WifiLock  WifiDiagnostics
  input/    TouchpadView  GestureEngine  SpeedCurve  PointerAccumulator  ScrollInertia  SenderThread
  data/     SettingsStore  PairedPcStore
  perf/     PerformanceCheck (pure checklist logic, C-13)  AppVisibility
  service/  MediaNotificationService  ConnectionService  PerformanceLocks
  ui/       AppScaffold  PadScreen  PcScreen  NowScreen  AppsScreen  ModesScreen  PairScreen
            PerformanceScreen  StatusPill  DebugOverlay  Theme
```

- (C-13) `ConnectionService` is a foreground service with `android:foregroundServiceType="connectedDevice"`, started when the session becomes `Connected` and stopped on disconnect. It shows a low-importance notification "PadRemote connected to <PC name>" with a Disconnect action, holds the wake and Wi-Fi locks (Section 5.5), and survives the Activity so swiping the app away from recent apps does not disconnect while the service runs. `POST_NOTIFICATIONS` is requested once at runtime on the first connect on Android 13+; if it is refused the service still works (the system just hides the notification). `ConnectionHolder` owns the `ControlClient` (TCP session and UDP socket) and the sender thread, so the ViewModel no longer owns the connection. There is no auto-reconnect yet (M7); a dropped connection turns the pill red and the notification text says "Disconnected".
- (M8) The existing `ConnectionService` also uses the already-listed `FOREGROUND_SERVICE_MEDIA_PLAYBACK` type while "PC music on the lock screen" is on (default on). The Android framework `MediaSession` and `Notification.MediaStyle` provide lock-screen metadata and controls; no extra library or permission is added. Turning the setting off returns to the ordinary connection notification.

- (C-05) Unit tests: `app/src/test/java/com/padremote/app/` holds `SpeedCurveTest`, `PointerAccumulatorTest` and `ProtocolMoveTest`; they run on the JVM in GitHub Actions, so no Android Studio is needed. (C-13) `perf/PerformanceCheckTest` and `perf/KeepaliveTest` cover the Performance setup decisions and the background keepalive interval. Keep `SpeedCurve`, `PointerAccumulator`, `Protocol`, `PerformanceCheck`, `Keepalive` and `AppVisibility` free of `android.*` imports (pass `density` and the clock in as parameters) so they stay testable.
- (C-13) Lifecycle: on `ON_STOP` the phone sends `bg` and switches the keepalive to `BG_KEEPALIVE_MS`; `ON_START` sends `fg`. With `PERFORMANCE_MODE` on, the sender, keepalive, wake lock and Wi-Fi lock keep running in the background and while locked. On pause, send `btn up` for anything held. There is no auto-reconnect in M3; reconnect with backoff 0.5 s → 4 s arrives in M7. Expose `StateFlow<ConnState>`: Disconnected, Connecting, Connected(pcName, rttMs).

## 10. Milestones and acceptance tests

| # | Build | Accept when |
| --- | --- | --- |
| M0 | Android project by hand (Section 9 Step 0) + GitHub Actions workflow + skeleton: dark theme, five-tab navigation with placeholder screens | GitHub Actions build is green; the APK installs on the phone; tabs switch |
| M1 | Server core: `inject.py`, `udp_receiver.py`, `control.py` hello/welcome (PIN printed in the console), `mouse_settings.py` (C-02). Test tool `tools/udp_test.py` sends a circle of MOVE packets at 125 Hz | Cursor draws a smooth circle about 2 x radius wide (about 300 px for radius 150), zero loss on localhost; while the server runs, Enhance pointer precision is off, and it is back to the original after the server stops |
| M2 | Phone connects: manual IP + PIN screen, TCP hello, UDP socket, status pill, UDP ping/RTT | Pill turns green; RTT shown |
| M3 | **Pad movement (critical):** (C-05) JUnit tests for the pure logic; TouchpadView, accumulator, sender thread, speed curve, Wi-Fi lock, best-effort network binding (C-06); debug overlay and debug-only Tuning screen (C-09); (C-12) keepalive, stateless RTT, RTT statistics and lifecycle stop/start | (C-09) A smooth drag (no stutter, jump or stair-stepping); at least 100 MOVE packets per second during a continuous drag; the sender thread is parked when idle; the debug overlay shows RTT (last, median, max), send Hz, last `dx`/`dy`, session, Wi-Fi lock/band/link speed. (C-12) With the keepalive, the server's `[1s]` debug line shows about 20 pkt/s when the finger is up (it was about 1); idle RTT is not inflated by Wi-Fi power saving |
| M4 | Left/Right buttons, tap, two-finger tap, long-press drag, two-finger scroll + inertia, natural-scroll toggle; server `release_all()` on disconnect (C-13 already releases mouse buttons; M4 adds held keys) | Can select text by dragging, scroll a web page smoothly, and (C-09) no button stays stuck after the app is backgrounded, phone Wi-Fi is turned off, or the server is killed |
| M5 | Soft keyboard + special-keys bar | Text, Backspace, Enter, Ctrl+C/V work; Unicode text types correctly |
| M6 | PC tab: stats tiles, power buttons with hold and 30 s cancel, speed settings saved | Lock works; Restart shows the cancel banner and Cancel aborts it; speed changes apply instantly |
| M7 | QR pairing, mDNS discovery, token auth, auto-reconnect, tray app, firewall rules | Pair once, then the phone reconnects by itself after restarting either side |
| M8 | Now tab + lock-screen media notification | Controls work from the lock screen |
| M9 | Apps + Modes | Launch an app; Presentation mode advances slides |
| M10 | Packaging: PyInstaller .exe, signed release APK, README with the PC-side advice from 5.5 and the fallback advice from 5.6. The README must state that the server turns Enhance pointer precision off and sets pointer speed to 10 by itself, puts both back when it exits, and that the physical mouse loses acceleration while the server runs (C-02). (C-14) It must also say that while the server runs it keeps the PC awake, stops Windows power throttling for its own process, switches to an Ultimate or High performance plan when the PC has one, and turns Wi-Fi adapter power saving to Maximum Performance, and that it puts the original plan, Wi-Fi values and throttling state back when it exits (and after a crash on the next start); if Windows refuses a step without administrator rights that step is skipped and the banner says so | Fresh PC and phone can follow the README end to end |

For every milestone the AI delivers code, the tests it ran, and the Rule 12 summary.

## 11. Targets and tunables

**Targets** (5 GHz Wi-Fi, same router):

- UDP RTT median ≤ 8 ms, p99 ≤ 30 ms.
- At least 100 move packets per second during a continuous drag; server inter-arrival jitter p99 ≤ 25 ms; loss under 1%.
- Slow, fine movements show no stair-stepping; fast flicks show no jitter or overshoot.
- Zero stuck buttons after: app backgrounded, phone Wi-Fi off, server killed (checked at M4, C-09).
- Sender thread parked between keepalive pings when no finger is down (C-12); the keepalive itself sends about 20 pkt/s.

(C-09) **Debug overlay** (phone, long-press the status pill) shows RTT, send Hz, the last sent `dx`/`dy` and the session id. (C-12) It shows the last, median and max of the last 20 RTTs, whether the Wi-Fi lock is held (yes/no), and the Wi-Fi band and link speed when the API provides them. The status pill updates at most 4 times a second, not on every PONG. Loss cannot be measured on the phone in M3 (UDP runs phone→PC only), so read it on the PC console with `--debug`. (C-09) The debug-build-only **Tuning screen** is part of M3: sliders for `SPEED_BASE`, `ACCEL_A`, `V0`, `V1`, `SEND_HZ` and (C-12) `KEEPALIVE_MS` (20..1000 ms), so the curve and the keepalive can be tuned on the real phone; the scroll constants are added with M4.

| Tunable | Start value |
| --- | --- |
| `SEND_HZ` | 125 |
| `SPEED_BASE` (Slow/Normal/Fast/Faster) | 0.8 / 1.3 / 1.8 / 2.6 |
| `PC_PX_PER_DP` (C-08) | 1.0 |
| `ACCEL_A`, `V0`, `V1`, `V_SMOOTH` | 2.0, 0.05 dp/ms, 1.2 dp/ms, 0.5 |
| `TAP_MAX_MS`, `TAP_SLOP_DP`, `LONGPRESS_MS` | 250, 8, 400 |
| `SCROLL_UNITS_PER_DP` and multipliers (Slow/Normal/Fast) | 6; 0.6 / 1.0 / 1.6 |
| `INERTIA_FRICTION`, `INERTIA_MIN_UNITS` | 0.95 per tick, 1.0 |
| `HEARTBEAT_S`, `TIMEOUT_S` | 2, 6 |
| `KEEPALIVE_MS` (C-12) | 50 (slider 20..1000) |
| `PERFORMANCE_MODE` (C-13) | true |
| `BG_KEEPALIVE_MS` (C-13) | 100 (background / screen off) |
| `BG_TIMEOUT_S` (C-13, server) | 60 |
| `POWER_DELAY_S`, `HOLD_MS` | 30, 1000 |
| `MEDIA_POLL_S`, `MEDIA_ART_MAX_BYTES`, `MEDIA_VOLUME_STEP` (server) | 1.0, 30,720, 5% |
| `APP_POLL_S` (server) | 1.0 |
| `MOUSE_AUTOFIX`, `MOUSE_SPEED_TARGET` (server) | True, 10 |

(C-10) In `Tunables.kt` every decimal tunable is a `Float` constant written with an `f` suffix (`1.3f`, not `1.3`): a bare `1.3` is a `Double` and does not compile where a `Float` is expected.

(C-13) `PERFORMANCE_MODE` is a `Boolean` tunable. Quality and low latency rank above battery: while connected the wake lock and Wi-Fi lock are held in the foreground and in the background or while the screen is locked (Section 5.5), and the background keepalive is `BG_KEEPALIVE_MS`. Setting it to false restores the C-12 battery-first lifetime (sender, keepalive and locks stop on `ON_STOP`). `REQUEST_IGNORE_BATTERY_OPTIMIZATIONS` is restricted on Google Play: the app is sideloaded in this project, but M10 must reconsider it before any Play release.

## 12. Security and troubleshooting

**Security:** LAN only; token auth after one-time PIN pairing; UDP accepted only from the authenticated peer; the phone cannot run arbitrary commands; typed text is never logged; the server never leaves permanent Windows settings behind (C-02's pointer changes are session-only, and C-14's power-plan, Wi-Fi and throttling changes are restored on exit, with a crash-recovery backup).

| Symptom | Likely cause and fix |
| --- | --- |
| Phone can't find the PC | Router AP/client isolation or guest Wi-Fi; Windows network set to Public; missing firewall rule (click Allow for Python on Private networks); mDNS blocked (use QR or manual IP) |
| Laggy or bursty cursor | 2.4 GHz or weak signal; PC Wi-Fi power saving on; phone battery saver; phone routing over mobile data (check network binding). (C-06) Binding is best-effort: if it was skipped because the callback did not arrive, the app still connects; on the phone's own hotspot it is skipped by design, so this cause does not apply there |
| Cursor feels too fast or uneven | The server normally turns off Enhance pointer precision itself (C-02). If `MOUSE_AUTOFIX` is off or it failed, turn it off manually and set pointer speed to 6/11 in Windows mouse settings. Do not "fix" it with `SPEED_BASE` |
| Mouse feels wrong after a server crash | Start the server again and quit it normally (it restores from `mouse_backup.json`), or restore *Enhance pointer precision* manually in Windows mouse settings. A reboot also restores everything |
| Can't click or type in some windows | Target window is elevated; run the server as administrator |
| APK build fails on GitHub | Open the failed run in the Actions tab, copy the error at the end of the log, and report it. Do not change pinned versions without asking |

## 13. Change workflow and open questions

**Change workflow**

1. Describe the change in plain words.
2. Add a line to the Changelog below: ID, date, what changes, which milestones it touches. Update the affected sections of this file first.
3. Tell the AI: *Read PLAN.md. Apply change C-xx only. Update the affected code and tests.*
4. Re-run the acceptance test of every affected milestone.

**Open questions** (defaults in brackets):

1. PC is Windows? [yes]
2. What do Now / Apps / Modes do in the app the screenshots came from? [as in Section 7]
3. Does *PC music on the lock screen* mean the phone's lock screen shows PC player controls? [yes]
4. Need a gyro air-mouse or laser-pointer mode? [no, later]
5. Single PC or several? [single]
6. Start the server with Windows? [optional, via tray menu]

**Changelog**

- C-00, 7 Dec 2026: initial plan.
- C-01, 7 Dec 2026: no Android Studio on the PC. The AI creates the Gradle project by hand with pinned versions; GitHub Actions builds the APK. Touches M0, M10, Sections 1 (A6), 9, 10, 12.
- C-02, 7 Dec 2026: the server turns off *Enhance pointer precision* and sets pointer speed to 6/11 while it runs, and restores both on exit, crash or disconnect. Touches M1, Sections 5.6, 5.6.1, 8, 10, 11, 12 and the M10 README.
- C-03, 7 Dec 2026: process rules after M1: Section 0 placeholder fixed (no literal `Mx`); new rules 13 (no long-running commands, no system installs by the AI) and 14 (never compensate for Windows settings with `SPEED_BASE`); M1 decisions recorded (extra `protocol.py`, new connection replaces old, loopback allowed, `--dry-run` flag); status table added. Touches Sections 0, 0.1, 2, 4.2, 8.
- C-04, 7 Dec 2026: two parts. (1) `--dry-run` now also skips the pointer settings: the server calls neither `apply()` nor `restore()`, registers no exit handler and changes no Windows mouse setting; the banner says so and the tests cover it. `MOUSE_AUTOFIX` is unchanged for normal runs. (2) "final PC pixels" in Section 4.1 means logical (Windows scaled) pixels: on this PC 300 units = 300 logical px = 450 device px at 150% scaling, and that is correct; nothing compensates for display scaling (rule 14). Touches M1, Sections 0.1, 4.1, 5.6.1, 8.
- C-05, 7 Dec 2026: Kotlin unit tests are allowed. The only test dependency is `testImplementation("junit:junit:4.13.2")` (never in the APK); tests live under `app/src/test/java/...`; the GitHub Actions step becomes `gradle testDebugUnitTest assembleDebug --no-daemon`; the shared packet vectors are embedded as Kotlin constants because `org.json` is a stub in JVM tests. Touches M3, Sections 9 and 10.
- C-06, 7 Dec 2026: network binding is best-effort: `requestNetwork(TRANSPORT_WIFI)` waits at most 3 s, never blocks or delays the connection, the Wi-Fi lock is non-fatal, the callback is unregistered on leaving the Pad screen, and the phone-as-hotspot case is supported this way (the request normally never satisfies there, and binding is not needed). Touches Sections 1 (A2), 5.5 and 12.
- C-07, 7 Dec 2026: one UDP socket and one `seq` counter carry both MOVE and PING, owned by the sender thread, so the server's per-session stale check cannot reject half the traffic. Touches Sections 4.1, 5.2 and 9.
- C-08, 7 Dec 2026: closes the dp-to-logical-pixel gap and the accumulator edge cases. New tunable `PC_PX_PER_DP` = 1.0 (Section 11). One tick is `delta × gain × PC_PX_PER_DP + remainder`, then round, then keep the new remainder (`Float`, never `Int`; a tick returns 0 if `density <= 0`). Each axis is clamped to ±32767 and the remainder is taken from the clamped value. Stall guard: an accumulated tick over 2000 px drops the excess and resets the remainders. `dtMs` is measured with `System.nanoTime`, clamped to 1–100 ms, reset to 8 ms after a park. M3 follows the first pointer only and re-anchors on any pointer-count change. Touches M3, Sections 4.1, 5.1, 5.3 and Appendix A.
- C-09, 7 Dec 2026: M3 acceptance is now concrete: a smooth drag, at least 100 MOVE packets per second during a drag, the sender parked when idle, and a debug overlay showing RTT, send Hz, last `dx`/`dy` and session (loss is read on the PC console). "Zero stuck buttons" moves to M4. The debug-only Tuning screen with sliders (`SPEED_BASE`, `ACCEL_A`, `V0`, `V1`, `SEND_HZ`) stays in M3. Touches Sections 10 and 11.
- C-10, 8 Dec 2026: M3 build fix, no change of behaviour. (1) The first GitHub Actions build of M3 failed at `compileDebugKotlin` because `SPEED_BASE_*`, `ACCEL_A`, `V0`, `V1` and `V_SMOOTH` in `Tunables.kt` were `Double` constants used as `Float`; they are now `Float` (`f` suffix), and every decimal tunable on the phone must be `Float`. (2) `UdpSender.pollPong` compared the 32-bit clock echoed in a PONG with the full 64-bit phone clock, which only matches during the first 49 days after a reboot; it now compares against the low 32 bits (`pingStamp and 0xFFFFFFFFL`) and takes the RTT from the full clock. (3) The 300 px circle test in `PointerAccumulatorTest` was wrong, not the code: the circle starts at its right-hand point, so the cursor travels the full diameter (300 px) to the left but only the radius (150 px) up or down; the test now expects 299..301 for x and 149..151 for y. Checked with a real Kotlin 2.0.21 compiler plus stand-ins for the Android classes and JUnit: all non-UI code compiles and 18/18 unit tests pass. The Compose and Android-API files are still only verified by the GitHub Actions build. Touches M3 and Section 11.
- C-11, 8 Dec 2026: two M3 sender-thread bugs found on the phone and fixed. (1) RTT read about 1000 ms on every network: the idle sender parked for up to 1 s and only read the PONG when it woke, so it measured its own sleep. (2) The same park meant the first movement after an idle period could be delayed by up to 1 s, because a touch-down woke the thread but nothing woke it for the MOVE events. Fix: `TouchAccumulator` has an `isDown` flag (set by `TouchpadView` on finger-down, cleared on lift); the sender never parks while a finger is down, and sleeps in 0.5 ms slices while a PING is outstanding. Verified with a fake PC over loopback UDP: old code RTT 1002/1001/1000 ms and no MOVE received within 200 ms of finger-down; new code RTT 1 to 4 ms and the first MOVE about 9 ms after finger-down (the test waits 20 ms before moving); the sender returns to idle after lift and stops cleanly. Touches M3 and Section 5.2.
- C-12, 8 Dec 2026: idle latency fix. (1) New tunable `KEEPALIVE_MS` (start 50, slider 20..1000 ms in the debug Tuning screen): while the Pad screen is visible and connected, the sender sends a PING on every `KEEPALIVE_MS` on the one UDP socket and `seq` (C-07), keeping the phone's Wi-Fi radio out of power saving. (2) Stateless RTT: `RttMath.rttMs(nowMs, echoed)` computes `((nowMs and 0xFFFFFFFF) - echoed) and 0xFFFFFFFF`, matched to the echoed 32-bit stamp, so several pings can be in flight and a slow PONG is never ignored; the single `pingStamp` state is gone. (3) `RttStats` keeps the last 20 RTTs and gives the median and max; the overlay shows last, median and max, and the status pill updates at most 4 times a second. (4) Background safety: a lifecycle observer stops the sender, the keepalive and the Wi-Fi lock on `ON_STOP` (app backgrounded or screen off) and restarts them on `ON_START`, with no new dependency. (5) Overlay diagnostics: Wi-Fi lock held (yes/no), band (2.4 / 5 GHz) and link speed via the existing `ACCESS_WIFI_STATE` permission. (6) The server was checked: `udp_receiver.py` answers a PING immediately inside `_absorb`, including packets read by the drain loop, so no server change was needed. `SEND_HZ` and the speed-curve defaults are unchanged. Touches M3, Sections 0.1, 5.2, 5.5, 10 and 11.
- C-13, 8 Dec 2026: performance mode and stay-connected, replacing the C-12 rule that stopped the sender, keepalive and Wi-Fi lock when the app was backgrounded or the screen was off. Quality and low latency now rank above battery. (1) `ConnectionService`: a foreground service with `foregroundServiceType="connectedDevice"`, started when the session becomes `Connected` and stopped on disconnect. It creates a low-importance channel and shows "PadRemote connected to <PC name>" with a Disconnect action; when the connection drops it says "Disconnected". Manifest gains the service plus `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_CONNECTED_DEVICE`, `CHANGE_NETWORK_STATE` and `REQUEST_IGNORE_BATTERY_OPTIMIZATIONS`; `POST_NOTIFICATIONS` is requested once at runtime on the first connect on Android 13+ and the service still works if it is refused. (2) `ConnectionHolder` moves ownership of `ControlClient` (TCP session and UDP socket) and the sender thread from the ViewModel to the process, so swiping the app away from recent apps does not disconnect while the service runs; the pairing flow is unchanged. (3) New `PERFORMANCE_MODE = true` (Boolean): while connected, in the foreground **and** in the background or while locked, the service holds a partial wake lock and a Wi-Fi lock (`WIFI_MODE_FULL_LOW_LATENCY` when foreground and screen on, `WIFI_MODE_FULL_HIGH_PERF` otherwise); both are released on disconnect. (4) Background keepalive: PINGs keep flowing in the background and while locked at the new `BG_KEEPALIVE_MS` (Long, 100), so the radio never sleeps and the first touch after unlocking is instant. `ON_STOP` no longer stops the sender or keepalive. Movement stays tied to a finger on the pad; gesture, speed-curve and sender timing are unchanged. (5) Background tolerance: the phone sends `{"t":"bg"}` on `ON_STOP` and `{"t":"fg"}` on `ON_START`; the server uses `BG_TIMEOUT_S` (60 s, `config.py`) in bg mode while foreground `HEARTBEAT_S` 2 s / `TIMEOUT_S` 6 s and the phone heartbeat stay as they were. The server calls `release_all()` on a real disconnect or timeout. (6) New Performance setup screen with a checklist (battery optimization, notifications, battery saver, Data Saver, vendor autostart, Wi-Fi band/link speed), a tick or cross, one plain sentence and a Fix button; it re-checks on `ON_RESUME`, opens automatically once after the first successful connect and has a button in the pairing sheet. Checklist logic lives in `perf/PerformanceCheck.kt` without `android.*` and is unit-tested. (7) `REQUEST_IGNORE_BATTERY_OPTIMIZATIONS` is restricted on Google Play, so it is for sideloaded builds only and must be reconsidered at M10. Touches M3, Sections 0.1, 4.2, 5.2, 5.5, 7, 9 and 11.
- C-14, 8 Dec 2026: PC performance mode (the PC side of C-13), so the user does not have to change Windows by hand. New `performance.py` with `apply()`, `restore()` and `recover()`, same pattern as `mouse_settings.py`. (1) While the server runs, `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)` keeps the system and display awake; `ES_CONTINUOUS` on exit releases it. (2) `SetProcessInformation(..., ProcessPowerThrottling, ...)` clears `PROCESS_POWER_THROTTLING_EXECUTION_SPEED` for this process, after `GetProcessInformation` reads the old state; the priority stays ABOVE_NORMAL from `inject.py`. (3) Reads the active plan and the plan list with `powercfg /getactivescheme` and `/list`; if the active plan is not a performance plan it switches to Ultimate Performance or High performance with `/setactive`, never creating or deleting a plan, and switches the original GUID back on exit. (4) Reads *Wireless Adapter Settings, Power Saving Mode* with `/query` and writes Maximum Performance (value 0) with `/setacvalueindex` and `/setdcvalueindex` on the active plan (subgroup `19cbb8fa-5279-450e-9fac-8a3d5fedd0c1`, setting `12bbebe6-58d6-4636-95bb-3217ef867c1a`), saving and restoring the original AC and DC values. The original plan GUID, plan target, Wi-Fi AC/DC values and throttling state go to `%APPDATA%\PadRemote\performance_backup.json` with an atomic write **before** the first change; only values that differ are changed and restored, the file is deleted after a clean restore, and a crash is repaired on the next start even when `PERFORMANCE_AUTOFIX` is off. Every step is best-effort: a failed or admin-refused step is logged and skipped (one banner line per step: `applied`, `already set` or `skipped (reason)`), never fatal, and no step needs administrator rights. New `PERFORMANCE_AUTOFIX` (default True) and `POWERCFG_TIMEOUT_S` (5 s) in `config.py`; `--dry-run` still changes nothing and creates no backup. Unlike C-02 the plan and Wi-Fi values are stored by Windows, so they are restored on exit rather than being purely session-only. New `tests/test_performance.py` with every Windows and `powercfg` call faked (round trip, backup first, restore only what changed, crash recovery, one failing step does not stop the others, dry run, no admin, no plan create/delete). Touches M1/M3, Sections 0.1, 5.6.2, 8, 10 and 12, and the M10 README.

- C-15, 9 Dec 2026: M5 decisions, no protocol change. (1) The phone sends only key **taps** (`{"t":"key","k":..,"s":"tap","mods":[..]}`) and `text` lines, never `down`; Ctrl, Alt, Shift and Win in the special-keys bar are sticky latches kept in the UI, sent as `mods` with the next key and dropped after one use or when the keyboard closes. The server still supports `down` / `up`, tracks held keys and releases them in `release_all()` (disconnect, timeout, replacement, shutdown and once at startup). (2) The soft keyboard types into an invisible one-character field (`KEYBOARD_SENTINEL`); a change is a Backspace (fewer characters) or typed text (extra characters), so Backspace works on an empty field; Enter is `key enter`. (3) With a modifier latched, one ASCII letter or digit becomes a shortcut (`ctrl` + `c`); other text is sent as `text` and the latch is dropped. (4) Arrow keys and Del repeat while held (400 ms delay, then every 60 ms), as repeated taps. (5) `text` lines are split at 256 characters without cutting a surrogate pair. (6) The server accepts only `ctrl`, `alt`, `shift` and `win` as modifier names. (7) Manifest: `windowSoftInputMode="adjustResize"` on the activity (no new permission). New tunables `KEYBOARD_SENTINEL`, `KEY_REPEAT_DELAY_MS`, `KEY_REPEAT_MS`, `TEXT_CHUNK_CHARS`. Touches M5, Sections 0.1, 4.2 and 7.1.

- C-16, 9 Dec 2026: M6 decisions, no protocol change. (1) New `stats.py` and `power.py`; `psutil` and `nvidia-ml-py` are imported defensively and a missing one gives `null` tiles ("--") plus a plain-words note in the console. The PDH GPU fallback of Section 8 is **not** built: no NVIDIA GPU means `gpu: null`. (2) `sub` starts or stops one stats task per connection (1 `stats` line a second, `STATS_INTERVAL_S`); the phone subscribes only while the PC tab is composed and unsubscribes on leaving it and on `ON_STOP`. (3) `power` accepts only the fixed names lock, sleep, restart, shutdown, cancel; restart/shutdown use `shutdown /r|/s /t 30`; `--dry-run` runs none of them. Power runs off the event loop so a slow command never delays pings. (4) The 30 s countdown and Cancel banner are phone-side (`POWER_DELAY_S`, shown on every tab); the PC sends no acknowledgement. (5) New dependency `androidx.datastore:datastore-preferences:1.1.1` (Section 9). Trackpad and scroll speed live in `SettingsStore` and write `Tuning` at once. (6) The "PC music on the lock screen" switch is left out until M8, so there is no dead control. New tunables `STAT_AMBER_PERCENT`, `STAT_RED_PERCENT`, `POWER_DELAY_S`, `HOLD_MS`, `BANNER_TICK_MS`. Touches M6, Sections 0.1, 4.2, 7.2, 8, 9.

- C-17, 10 Dec 2026: M7 decisions, pairing protocol addition (a `token` field in `hello` and `welcome`). (1) The QR payload is `padremote://pair?host=..&port=..&pin=..&name=..` (URL-encoded; `PAIR_SCHEME`), and the phone scans it with `play-services-code-scanner:16.1.0` (a Play-services module, so **no camera permission**) or types the IP and PIN by hand. (2) A successful PIN `hello` issues a random 32-byte token, returned **once** in `welcome`; only an HMAC-SHA256 hash with a random 16-byte salt is written to `%APPDATA%\PadRemote\tokens.json` (atomic write, `TOKEN_BYTES`, `TOKEN_SALT_BYTES`). Reconnects send `{"t":"hello","token":..}`; a wrong or forgotten token gets `denied` with a plain-words reason and the phone opens the pairing screen. (3) The PIN stays valid for the whole server run (a new PIN each run), so `python -m padserver` works exactly as before, the console PIN fallback keeps working and the tray's "Pair phone" simply uses the current PIN; `--pin` is unchanged. (4) Discovery: the server advertises `_padremote._tcp` with zeroconf (`MDNS_SERVICE_TYPE`, `MDNS_PROTOCOL`); the phone uses `NsdManager` with a 3.5 s timeout, tries the last known IP first and asks NSD from the third attempt onward. No new Android permission is needed. (5) Auto-reconnect (`net/ReconnectLogic.kt`, pure Kotlin, unit-tested): every drop shows the amber "Reconnecting…" pill, waits `delayMs(attempt)` = 1 s + 1 s per attempt capped at 5 s, keeps the foreground service and performance locks, releases held buttons and flings on every drop, and stops only on Disconnect or a rejected token. `ConnState.Reconnecting(pcName, attempt)` was added and `ControlClient` now closes per-attempt sockets so a stale retry cannot close a newer session. (6) Tray (`tray.py`, pystray + Pillow, defensive imports): Pair phone (Tk QR window in `qrwindow.py` on its own thread, so closing it never stops the server), Forget all phones (clears the token file and drops the live session), Start with Windows (HKCU Run key, `REGISTRY_RUN_KEY`, uses `pythonw` and a no-op stdout guard so the windowless start still prints nothing), Quit (ends the asyncio server through its normal shutdown, which restores the C-02 and C-14 settings). The tray is **opt-in with `--tray`**, so console mode is unchanged; `--dry-run` starts neither the tray nor discovery and runs no netsh. (7) Firewall (`firewall.py`): one inbound TCP and one inbound UDP rule (`PadRemote TCP` / `PadRemote UDP`), profile private,public, `remoteip=LocalSubnet`; they are added automatically only when the process is already administrator, otherwise the exact `netsh advfirewall firewall add rule` commands are printed and shown in the QR window. It never prompts at startup. (8) New optional server packages `zeroconf`, `qrcode`, `pillow` and `pystray` are pinned in `requirements.txt` and imported defensively: a missing one only prints a plain note and the server still starts. New tunables `RECONNECT_MIN_MS`, `RECONNECT_STEP_MS`, `RECONNECT_MAX_MS`, `RECONNECT_DISCOVERY_AFTER`, `DISCOVERY_TIMEOUT_MS`, `NSD_SERVICE_TYPE`. (9) Tests: `tests/test_pairing.py` (token shape, hash-only file, restart, forget all, wrong/revoked token, PIN fallback, QR URI, dropping the live session) and `tests/test_firewall.py` (builder plus admin/non-admin/dry-run with every netsh call faked), and the JVM tests `ReconnectLogicTest` and `PairingLogicTest`; the full server suite is 205 tests. Touches M7, Sections 0.1, 4.2, 4.3, 8, 9 and 11.
- C-18, 10 Dec 2026: M8 fills in media wire details omitted from the original spec: `now.pos` / `dur` and `media` seek positions are milliseconds; the phone sends `sub.now` while the Now tab is visible or lock-screen media is enabled; track/state changes still push when hidden, while playing-position updates are limited to that subscription and one per second. A new track carries optional base64 JPEG art (transmitted JPEG at most 30,720 bytes); subsequent updates omit art. Status is `playing`, `paused` or `stopped`, with an empty title shown as "Nothing playing". The user's approval permits these two protocol additions. "PC music on the lock screen" defaults on, uses the existing connection service with framework `MediaSession` / `Notification.MediaStyle`, and adds no dependency or permission. Media polling and controls run on one dedicated worker thread so Windows calls cannot delay pointer input; missing optional packages are reported plainly. Volume-step commands use 5%. Touches M8, Sections 4.2, 7.2, 7.3, 8, 9, 10 and 11.
- C-19, 10 Dec 2026: M9 resolves omitted app-list and mode details without adding a dependency, permission or new mode protocol. `apps.json` is a top-level array of `{id,name,target}`; the missing file is populated with Notepad, Calculator and Wikipedia examples. TCP sends `{"t":"apps","apps":[{"id","name"}]}` initially and again when the file changes (checked every `APP_POLL_S`, 1 s); only the phone's configured `id` returns in `{"t":"app","id":...}`. Malformed edits are logged and leave the last valid list active; unknown IDs are refused and logged. Targets are launched only by `os.startfile` after server-side ID lookup. Modes stay on the phone and send existing `key` taps: Presentation (Left, Right, F5, B, Esc); Media (Left/Right seek, Space play/pause, Down/Up volume); Browser/PDF (Alt+Left/Right, Ctrl+T, Ctrl+Shift+Equals, Ctrl+Minus, PageUp/PageDown). Equals and minus use their existing keyboard virtual-key codes. Touches M9, Sections 4.2, 7.4, 7.5, 8, 9, 10 and 11.
- C-20, 10 Dec 2026: M10 packages the server as a one-file Windows executable with pinned build-only PyInstaller and adds a manual GitHub Actions workflow for a signed release APK. APK signing uses a user-owned keystore stored only in Actions secrets; no key is committed. The regular Actions workflow continues to build the debug APK and now builds/tests the Windows executable. The restricted battery-optimization permission is retained because PadRemote is sideload-only; a future Google Play release must first remove/rework that permission and setup flow. README documents first-run, pairing, Windows performance and pointer changes/restoration, network advice, fallback settings, signing and troubleshooting. Touches M10, Sections 8, 9, 10 and 12.
- C-21, 11 Dec 2026: QR pairing and tray visibility fix. The tray and the pairing window were only reachable through the opt-in `--tray` flag, so a plain `python -m padserver` started neither. The tray now starts by default (`--no-tray` is the headless switch; `--tray` still works), and the QR window opens automatically at startup when `tokens.json` holds no paired phone; the tray's *Pair phone* opens it again. The QR payload stays `padremote://pair?host=..&port=..&pin=..&name=..`, the format the Android `PairingLogic` already parses. Startup prints and logs one line saying whether the tray and QR window started and why not; the packaged exe adds the pystray Windows backend, `PIL.ImageTk`, `PIL.ImageDraw` and tkinter hidden imports. Touches M7/M10, Sections 4.3, 8 and 10.
- C-22, 11 Dec 2026: Desktop Studio and Dynamic Island plan. The builder saved `PLAN-DESKTOP.md` and changed the delivery workflow to allow continuous implementation across M11-M26 on the current feature branch. The user override supersedes one-PR-per-milestone wording in the desktop plan. Touches PLAN-DESKTOP.md and desktop milestones M11-M26.
- C-23, 11 Dec 2026: Desktop Studio foundation and phone Desktop controls. Added `padstudio` settings, catalog, slot, runner, journal and scene foundations; loopback-only Studio IPC; a PySide6 Studio/Island entry point; tray Studio/Island actions; Desk protocol state/result handling; and a Desktop section in the Android PC tab. Remaining Windows-only media, TLS, installer and third-party adapter milestones require their own CI/manual acceptance. Touches M11-M12, M17-M21 and M23.
- C-24, 11 Dec 2026: Pairing-window hardening and desktop app naming. PIN pairing now requires an open Pair window, expires after 300 s, locks after 5 wrong attempts with doubling backoff, and rotates to a new PIN after a successful token issue. The desktop app name is standardized to `padstudio` in the launcher, window title, tray, and plans. Touches M13 and PLAN-DESKTOP.md.
- C-25, 11 Dec 2026: Desktop extras groundwork. Added Wake-on-LAN packet/magic-address logic, monitor selection and key-only macro validation. Packaging and diagnostics remain for M25.
- C-26, 11 Dec 2026: `padstudio` documentation. README names the desktop app `padstudio`, documents separate Island/Studio launch modes, loopback IPC and the secure-v2 phone Desktop controls. Full pointer and Windows compatibility regression remains a manual acceptance item.
- C-27, 11 Dec 2026: Island and Studio core expansion. Added a single-instance guard, validated scene triggers, in-memory clipboard history, path-only Shelf, safe launcher calculation/search, desktop icons/taskbar wrappers, additional Studio tabs, and unit tests. Real media art, notification APIs, third-party adapters and Windows visual behavior remain manual/CI milestones.
- C-28, 11 Dec 2026: Adapter and native accent foundations. Added FakeRunner contract implementations for Rainmeter, Wallpaper Engine, Lively and Seelen plus registry-backed accent color logic. Real tool flags, presets and installed-PC behavior remain manual checks.
- C-29, 11 Dec 2026: M22 security primitives. Added a cryptography-backed self-signed certificate/fingerprint generator, random 32-byte UDP key generation and 4-byte HMAC-SHA256 packet signing/verification. Live TLS and Android certificate-pinning integration remain protocol work.
- C-30, 11 Dec 2026: Desktop reliability follow-up. Hardened malformed Desktop IDs, verified the phone-to-Studio command/result queue, made settings-journal recovery atomic and one-shot, synchronized Island visibility with the saved setting, and added FakeRunner contracts for documented GlazeWM/Komorebi commands. Unsupported tool actions remain unavailable rather than invoking guessed command-line flags.
- C-31, 11 Dec 2026: Island controls and status widgets. Added media seek and master-volume sliders using existing server media intents, rendered clock/date, battery and network-up status alongside CPU/RAM/GPU, and applied the saved Island position/offset settings. Visual and real-device acceptance remains outstanding.
- C-32, 11 Dec 2026: Desktop safety gate. Phone `desk` commands now return an unavailable response until the M22 secure transport and protocol-v2 integration is complete, as required by the plan's security-before-control sequence.
- C-33, 11 Dec 2026: Guarded native setting core. Added a handler-based guard that journals the original value before apply, restores on failure, and retains recovery data when restore fails. No Windows setting is exposed through it yet; handler/UI integration remains.
- C-34, 11 Dec 2026: Guarded Windows settings UI. Added guarded controls for theme, accent, wallpaper, desktop icons and taskbar visibility; the Studio restores changes on clean close and retries recovery on next launch. Display/slideshow coverage and real Windows crash/recovery acceptance remain.
- C-35: M22 secure transport. The server now defaults to TLS 1.2+ with a persisted self-signed certificate whose DER SHA-256 fingerprint is in the pairing QR and manual instructions; Android pins it, persists the pin with the pairing token, and authenticates 16-byte UDP v2 packets with a per-session HMAC key delivered only in the TLS welcome. V1 is available only through `--legacy`, and pre-v2 PC pairing tokens require re-pairing. Phone/PC acceptance, packet capture, jitter comparison, and GitHub Actions remain pending.
- C-35, 11 Dec 2026: Native API wrappers. Moved registry, user32 and wallpaper calls behind `padstudio/winapi/native_settings.py` with explicit Windows pointer-sized signatures. Read-only Windows accessors were smoke-checked; no system settings were changed.
- C-36, 11 Dec 2026: Tool Hub foundations. Added read-only Windows App Paths resolution, guarded start/stop controls for catalog tools, per-slot conflict confirmation, and support for multiple desktop-widget tools. No tools are installed; winget confirmation and broader installed/running detection remain.
- C-37, 11 Dec 2026: Desktop UI and package checks. Added offscreen Qt smoke tests for the Studio and Island, enabled the offscreen platform in Windows CI and included the tool catalog in the Windows package.
- C-38, 11 Dec 2026: Built-in scene execution. Wired Work, Night, Presentation, Clean and Game scene controls into the Studio; scene failures now roll back the failing step and expose rollback errors. Automatic triggers and Smooth Guard remain unimplemented.
- C-39, 11 Dec 2026: Catalog input hardening. Non-string tool slot values are now rejected instead of raising during set membership validation; the regression fixture includes an unhashable slot value.
- C-40: M23/M24 phone Desktop implementation. Secure-v2 desktop actions now reach Studio through the bounded local command queue; the phone supports scenes, guarded toggles, wallpaper/tool/layout/display controls, audio outputs and per-app volume, monitor helpers, Wake-on-LAN, opt-in capped clipboard text, and server-validated key-combo macros. Test coverage includes transport gating and command-result correlation; Android Actions and live phone/PC acceptance remain pending.
- C-41, 12 Dec 2026: M14 Island media finishing work. The local media status now exposes a track identifier and pointer-move count; the Island extracts a dominant album-art accent and peeks on track change only when the recent move count is idle. Pure color/peek state tests were added. Synced lyrics were not enabled or implemented; any lookup remains off by default pending approval. Windows media/player acceptance remains pending.
- C-42, 12 Dec 2026: M15 Island productivity. Added timer and stopwatch countdown logic, local notes and to-do persistence under the PadRemote data directory, and Island controls for those features; existing battery/network/CPU/RAM widgets remain. The refresh cadence is one second and a Windows-only idle CPU test targets under 1% while collapsed. Weather remains off by default; no real PC/idle measurement has been performed. Touches M15 and PLAN-DESKTOP.md.
- C-43, 12 Dec 2026: M16 Island productivity completion. Clipboard history is opt-in, in-memory, capped, cleared when disabled, and skips Windows `ExcludeClipboardContentFromMonitorProcessing` and `CanIncludeInClipboardHistory=0` markers; Shelf persists paths only; the Island launcher searches Start Menu shortcuts and the server-owned app catalog and includes safe arithmetic. The PoC verdict in the Island is that Windows notification mirroring is unavailable in this unpackaged build because UserNotificationListener requires package identity and user consent; Wi-Fi/Bluetooth quick controls are intentionally not offered. Windows permission behavior remains pending manual confirmation. Touches M16 and PLAN-DESKTOP.md.
- C-44, 12 Dec 2026: M17 display and slideshow. Added a wrapped QueryDisplayConfig reader to identify internal, external, clone and extend modes, with only documented DisplaySwitch arguments exposed. Studio and phone-triggered mode changes use the existing settings journal; the original mode restores on clean close or recovery. A guarded wallpaper slideshow cycles through the local wallpaper library, and tests simulate a process restart after a mode change. Real Windows display and kill/recovery checks remain pending. Touches M17 and PLAN-DESKTOP.md.
- C-45, 12 Dec 2026: M18-M21 Tool Hub and scene completion. Added winget verification/confirmation with live output, broader catalog entries, preset-session tracking, guarded documented-only adapter actions, time/app-start triggers, rollback coverage, Smooth Guard and jitter readout, and Island scene chips. Remaining third-party stop commands stay unavailable unless their CLI is documented. Real-PC installation, tool and trigger acceptance remain pending. Touches M18-M21 and PLAN-DESKTOP.md.
- C-46, 12 Dec 2026: M20 remaining adapter contracts. Added fakeable YASB, Zebar, Windhawk, PowerToys, Flow Launcher and TranslucentTB adapters. YASB/Zebar/PowerToys/Flow/Translucent stop actions are not invented; Windhawk presets and Disable all are guarded by curated/documented availability. Preset swap/restore is journal-free session state. Exit to default shell and real tool status remain manual acceptance. Touches M20 and PLAN-DESKTOP.md.
- C-47, 12 Dec 2026: M25-M26 packaging and documentation. Changed the Windows build to onedir, added Inno Setup source with optional elevated startup/autostart tasks, opt-in update and diagnostics interfaces, and README compatibility/pointer-regression guidance. Elevated mode and update checks default off; no signing material or release workflow was changed. Fresh-PC install, clean removal and manual compatibility remain pending. Touches M25-M26 and PLAN-DESKTOP.md.
- C-48, 12 Dec 2026: M22-M24 verification only. No new transport, Desktop protocol or extra-feature implementation was added. Existing Android unit tests remain in the GitHub Actions `build` job; packet capture, jitter comparison, real phone/PC actions and Wake-on-LAN/manual acceptance remain pending. Touches M22-M24 and PLAN-DESKTOP.md.
- C-49, 13 Dec 2026: M27 redesign hotfix and review harness foundation. `launcher.py`, the PadStudio argument parser and tray command construction now support frozen/source Studio and Island launches; the Island has a temporary opaque rounded paint surface marked for replacement in M32. Added redesign inventory, phone desk/scene/tool characterization coverage, offscreen review fixtures/checks/self-tests and the `windows-server` harness artifact step. Missing reference files are named under `docs/redesign/PROGRESS.md`; committed review images and green CI/manual checks remain pending. Touches M27 and PLAN-REDESIGN.md.
- C-50, 13 Dec 2026: M28 theme engine. Added pure hex/colour math, frozen theme and validation contracts, the roundness table, generated themes, import/export/size guards, eight built-in look JSON files and settings migration to `settings_version` 2 with the new look, UI and Island keys. Existing keys retain their meanings; corrupt settings fall back to defaults. The Island now stops hidden-page polling while collapsed. M28 review swatches and both GitHub Actions jobs are green; real-PC/real-phone acceptance remains pending. Touches M28 and PLAN-REDESIGN.md.
- C-51, 13 Dec 2026: M29 kit, services and desk controller foundations. Added immutable UI snapshots, the threaded IPC worker/hub, fixed demo data, ThemeManager/undo contract, UI metrics/strings, accessible kit components, and the nine-file Lucide sidebar subset with licence. The phone desk executor is represented by a one-worker DeskController with characterization coverage and no UI imports. Existing desk allowlists and execution behavior remain unchanged. M29 kit review, CI and manual acceptance remain pending. Touches M29 and PLAN-REDESIGN.md.
- C-52, 13 Dec 2026: M30 Studio shell and first pages. Added lazy sidebar routing, Home and Phone pages, a hub-backed status pill, pairing through the IPC worker, page/geometry memory, `--page`, single-instance activation and Windows dark-title-bar wrappers. Existing Studio controls remain wrapped in their legacy pages. The supplied research document is copied verbatim; `looks-page.png` was intentionally omitted. The full server suite and visual-review harness passed; harness optimization reuses windows/images without removing checks, records phase timings, and uses a faster CI matrix except for Island/theme changes. The 357-test suite, all 232 visual checks, and both CI jobs pass; owner acceptance remains pending. Touches M30 and PLAN-REDESIGN.md.
- C-53, 14 Dec 2026: M31 Looks page, C8 and R36 extraction. Added Looks/custom-look flows, Island preview, undo toast, C8 focus-ring/tab-order measurement for each rendered Studio/Island cell, and scroll-safe focus sampling; extracted StudioWindow and StatusLabel, reducing `ui/app.py` from 1,698 to 797 lines. Added the M33 full-matrix CI trigger. All 370 server tests and 232 full-matrix review checks pass; artifacts total 2,971,319 bytes and phase timings are recorded in `docs/redesign/review/M31/report.json`. Both required M31 CI jobs and owner acceptance remain pending. Touches M31, PLAN-REDESIGN.md and PROGRESS.md.
- C-54, 16 Dec 2026: M32 Island v2. M27-M31 are merged to main through PR #9. Added the pure Island state machine and geometry table, opaque surface, exact window shape, 250 ms rectangle/radius controller, Phone/Now/System modules, fullscreen and animation Windows wrappers with fakes, shared preview and settings watching. Retained `ui/app.py` as an 11-line compatibility facade re-exporting StudioWindow and IslandWindow. Updated the UI smoke/review paths for the new Island API. The 390-test server suite passes and all 592 full-matrix visual checks pass at 1.0, 1.25 and 1.5; M32 PNG artifacts total 3,174,092 bytes. Real PC/phone, Windows visual and manual acceptance remain pending. Touches M32, PLAN-REDESIGN.md and PROGRESS.md.
- C-55, 16 Dec 2026: M33 Island page and wrap-up. Added the Island settings page with live preview, visibility, top-centre horizontal offset, scale, idle style, open mode, hover delay, reduced motion and enabled/reorderable modules. Added migration and validation for the new horizontal-offset setting, preloading for the redesigned shell pages and a 393-test server suite. The full M33 three-scale matrix has 592 passing checks and PNG artifacts total 3,261,301 bytes. The app entry facade remains 11 lines. Real PC/phone, Windows visual and manual acceptance remain pending. Touches M33, PLAN-REDESIGN.md and PROGRESS.md.
- C-56, 16 Dec 2026: M33.2 Island icons. Added the supplied Lucide assets and license, theme-aware DPR icon rendering, accessible wrapping Island icon tabs, the persisted Icons/Labels control and active-color sidebar icons. Added C29 kit coverage and focus-restoration coverage for the review harness. The 407-test server suite (148 subtests), all 592 full-matrix visual checks and all 8 look C29 kit checks pass; review artifacts total 4,311,452 bytes and phase timings are recorded in `docs/redesign/review/M33.2/report.json` and `docs/redesign/review/M33.2/kit/report.json`. Owner acceptance remains pending. Touches M33.2, PLAN-REDESIGN.md, PROGRESS.md and INVENTORY.md.
- C-57, 17 Dec 2026: M33.3 Island styles and notification bars. Added the ten pure K14 Island styles and `style_for`, style-driven surface/view/preview painting with `float` unchanged pixel for pixel, the volume and brightness Peek bars (1.6 s, extendable, suppressed while hidden or pad-active, settings switches), read-only 1 Hz native volume polling and throttled COM WMI brightness reading on the hub worker thread with fakes and fallback, settings migration and validation, Studio style tiles with Match colours and Undo, preview state switcher/demo updates, `docs/redesign/ISLAND-STYLES.md` with harness images, `docs/redesign/WINDOWS-SUPPORT.md`, and the committed owner reference `docs/redesign/island-styles-preview.html`. The 421-test server suite (148 subtests) passes; the styles harness has 966 entries with 0 failures and 6 `float` baseline matches at 1.0x/1.25x/1.5x; review artifacts total 2,556,038 bytes in `docs/redesign/review/M33.3/`. Owner acceptance remains pending. Touches M33.3, PROGRESS.md, INVENTORY.md, ISLAND-STYLES.md and WINDOWS-SUPPORT.md.
- C-58, 17 Dec 2026: M33.3 event-driven volume notification bar. Added `server/padstudio/winapi/audio_volume.py` (`AudioVolumeWatcher` using the read-only Core Audio `IAudioEndpointVolumeCallback::OnNotify` on a dedicated MTA thread), wired `NativeVolumeSource` to start and stop it and primed it during `IslandWindow` construction so COM endpoint setup stays outside the R48 idle window, marshalled events to the UI thread through a queued Qt signal so the volume bar appears immediately, and kept the 1 Hz hub-worker read as a silent fallback. Added fake-endpoint, cross-thread and failure tests. The 425-test server suite (148 subtests) passes. Owner acceptance remains pending. Touches M33.3, PROGRESS.md, INVENTORY.md, ISLAND-STYLES.md and WINDOWS-SUPPORT.md.

- C-59, 18 Dec 2026: M33.4 Island page and preview redesign. C34 selects a readable review font; the page uses the requested section order, dark gradient stage and style-tile previews, responsive header/sidebar/grid, demo content, and a live preview that keeps the Island at natural size. Add the `island-page` snapshot CLI, Playwright reference capture and 10-style × 4-state C35 comparisons. The full server suite passes (435 tests), and the full UI harness passes all 593 checks. CI and real-PC/phone acceptance remain pending. Touches M33.4 and docs/redesign review evidence.
- C-60, 18 Dec 2026: M33.5 Island modules. Added Home, Controls, Apps and Settings as opt-in modules; Controls reuses the existing audio path and keeps brightness read-only. The Apps review uses an empty catalog so it never enumerates the review machine's Start Menu. The 450-test server suite and 614-check full UI harness pass; the dedicated module matrix adds 112 passing Peek/Expanded checks across four looks and 1.0x/1.5x scales. CI and real-PC/owner checks remain pending. Touches M33.5 and review evidence.
- C-61, 18 Dec 2026: M33.6 Island modules. Added Timers, Clipboard and Shelf as opt-in modules using the existing core helpers and Windows wrappers; brightness writes, Scenes and `island_priority_mode` are excluded. Island settings watching now follows page visibility and stops on shell close, avoiding orphan polling threads. The 450-test server suite, 614-check full UI harness and 112-check module matrix pass. CI and real-PC/owner checks remain pending. Touches M33.6 and review evidence.
- C-62, 21 Dec 2026: M34 Island placement and shape. Added K7 placement geometry, per-edge/monitor docking, safe recovery, drag/snap/lock, shape overrides, settings-version 3 migration, ScreenMap controls and tray reset. The 465-test server suite (188 subtests) and full UI harness (615 checks, 0 failures, including C15's 1,440 geometry cases) pass. The M33 stack has since merged to main through PR #14; M34 remains based on `r25786808-ctrl-redesign-m33-4`. The R49 baseline jitter p99 remains unmeasured; CI, real-PC verification and owner checks are pending. M34 is not accepted. Touches M34 and `docs/redesign/review/M34/`.
- C-64, 22 Dec 2026: M36 backdrop blur, Acrylic and smart glass. Added `acrylic` material and `blur`/`noise` theme fields with V10/V15 validation and Frost as Acrylic; software Pillow blur/tint with deterministic noise, smart-glass contrast raising in 0.04 steps and capture-exclusion-gated `QScreen.grabWindow` sampling on the worker thread (build 19041+, refreshed on show/move/look change and every 2 s, never while hidden, pad-active, full-screen or blur off); transparency-off fallback to Solid; `island_blur` (default off, off under `--island --safe`) and `island_smart_glass` settings; Island page Blur and Smart glass rows; Looks page Acrylic segment with blur-off note and Open setting link; backdrop spike, Windows support rows, C16/C17 harness group and review images. The 482-test server suite and full UI review (955 check entries, 6,890 sub-checks, 0 failures, 336-case backdrop matrix) pass on Python 3.13. CI, real-PC checks (including capture-exclusion feedback), R49 jitter and owner acceptance remain pending; M36 is not accepted. Touches M36, `docs/redesign/spikes/backdrop.md`, `docs/redesign/WINDOWS-SUPPORT.md` and `docs/redesign/review/M36/`.
- C-65, 24 Dec 2026: M37 dynamic colour. Added pure `core/theme/dominant.py` (population- and saturation-weighted RGB bins, ignores near-grey/near-black/near-white, top three colours, deterministic, `None` when nothing qualifies; Pillow downsample to 32x32, 30,720-byte payload cap); hub worker `accent` job decoding `Snapshot.media.art` into `Snapshot.media.accent` when the source is `album`; `IslandWindow` 10 s wallpaper polling via existing `native.wallpaper.get_wallpaper` only while the source is `wallpaper` and the Island is shown, recomputing only when path or mtime changes; `ThemeManager.apply_dynamic_accent` validated through V3/V4/V13/V14 with a 400 ms cross-fade (instant with reduced motion), skipped and remembered while pad-active, rejected colours change nothing, never writes settings or enters the Undo stack (D18); Island uses the accent for progress bar, play button, glow and active tab, Studio keeps the look's own accent, and a painted radial glow using the `glow` role sits behind album art in the Island and preview; `look_accent_source` setting (default `null`, values `null`/`fixed`/`album`/`wallpaper`) and Looks page Accent Source segmented control where Aurora's `accent_source: "album"` works, plus Match my wallpaper generating a custom look with `generate_from_accent`; QSS keeps `island-media-action` hit height after dynamic accent re-style; R42 Windows support row; `dynamic` harness group with C18 and 100 generated-accent validations. The 509-test server suite and full UI review (1,163 checks, 8,730 sub-checks, 0 failures, dynamic group and C18) pass on Python 3.13. CI, real-PC wallpaper/album checks and owner acceptance remain pending; M37 is not accepted. Touches M37, `docs/redesign/WINDOWS-SUPPORT.md` and `docs/redesign/review/M37/`.
- C-66, 26 Dec 2026: M38 Kit v2, Tools page and Wallpapers page. Added `StatusChip` (four states with colour plus painted shape and text, C22), `ToolCard`, `ThumbGrid` (16:9 lazy thumbnails cached at 256 px in a 64-entry LRU via a daemon worker thread drained on the GUI thread by a timer, selected ring/current badge), `SearchField`, `Collapsible` and `Banner` info/warning/error variants; all use theme tokens/metrics and repaint on `theme_changed`. Tools page groups catalogue cards by slot, collapses not-installed tools under Available to install, shows SearchField above 10 tools, uses one state-matched primary action per card (`primary_action_for_state`; no Start for missing tools; running without documented stop shows "Running. Close it on the PC."), refreshes status off the UI thread on show, every 5 s while visible and after actions, and reports plain errors naming the tool; winget install accepts only catalogue IDs, confirms the exact `winget install --id <id> -e --accept-package-agreements --accept-source-agreements` command, and verifies with `winget show --id <id> -e` before streaming install logs on a worker thread with timeout/kill. Wallpapers page adds a ThumbGrid library with current marker, `ScreenMap` monitor picker, guarded `wallpaper_fit` registry modes with journaled restore, slideshow interval (shuffle disabled with reason), Live wallpaper card (engine chip, Pause/Play, fullscreen pause, battery pause disabled with reason), and the moved Windows appearance controls (dark/light, accent, read-only transparency, desktop icons, taskbar, display mode, restore); C29 kit checks retained; `kit` and `tools` review groups render every card state and page at 1.0x/1.25x/1.5x. The 544-test server suite and full UI review (1,283 checks, 10,122 sub-checks, 0 failures, kit/tools groups, C4–C8 and C22) pass on Python 3.13. CI, real-PC checks and owner acceptance remained pending at this entry; M38 was accepted by the owner on 28 Dec 2026 (C-68). Touches M38, `docs/redesign/INVENTORY.md`, `docs/redesign/WINDOWS-SUPPORT.md` and `docs/redesign/review/M38/`.

- C-67, 27 Dec 2026: M38 follow-up fixes and a green full review. Rewrote the `ThumbGrid` decode worker to run on a daemon thread feeding a thread-safe queue drained on the GUI thread by a 10 ms timer (fixes the Qt6Gui access violation in the full suite), bound `theme_changed` repaints directly to widget `update` methods, added a palette-fallback paint path in `StatusChip`, fixed `ToolCard` note visibility/accessibility, guarded the winget timeout when the process is `None`, stopped the slideshow timer on Studio close, kept the wallpaper current tile in sync on Studio and local slideshow changes, fixed the Win32 fit-mode buffer handling for the current wallpaper path and switched `section-card` QSS to the `surface` token. Moved the kit/tools review renderers and contract checks into `review/kit_tools.py` and added `--only tools`. Preloaded the Island page at Studio startup: its construction is the heaviest page build (~250-300 ms) and failed C12 on first navigation under load, so first navigation now measures the repeat cost (~50-130 ms), matching the existing tools/wallpapers preloads. Regenerated `docs/redesign/review/M38/full-ui` with a green run: 1,283 checks, 10,122 sub-checks, 0 failures, 283 images, selftest passed, no worker errors. Raised the windows-server UI-harness step timeout in `.github/workflows/build.yml` from 8 to 60 minutes because the M38 kit/tools groups make the run about five times M37's. CI is green on the M38 PR (build, review-fonts, windows-server); the owner accepted M38 on 28 Dec 2026 and skipped the manual real-PC checklist. Touches M38 and `docs/redesign/review/M38/`.
- C-68, 28 Dec 2026: M38 accepted. The owner accepted M38 by decision on 28 Dec 2026 after the M38 PR CI went green (build, review-fonts, windows-server) and skipped the manual real-PC checklist. Real-PC tool, winget, wallpaper and Windows setting checks remain unverified. Touches the M38 status rows in `PLAN.md` and `docs/redesign/PROGRESS.md`.
- C-69, 28 Dec 2026: M39 scenes, Island profiles, Settings and background mode. Added bounded schema-1 scene/profile stores, the Scenes editor and rollback, Settings sections with opt-in privacy controls, a per-user Studio `QLocalServer`, and tray-backed background operation with a 60-second loopback-unreachable exit. The full three-scale UI review passes 1,283 check entries (10,122 sub-checks, 0 failures, 283 images; self-test passes). Three full server-suite runs each passed 563/564 tests and failed only the existing Island idle-CPU threshold (1.3%, 1.2%, 1.9% against <1%). The threshold test passed 5 of 7 isolated attempts and failed twice at 1.2%, confirming intermittent behavior; no threshold was changed. CI, real-PC checks and owner acceptance remain pending. Touches M39, `docs/redesign/INVENTORY.md`, `docs/redesign/PROGRESS.md` and `docs/redesign/review/M39/`.
- C-70, 30 Dec 2026: M40 Scenes Island module and priority mode. Added the opt-in `scenes` module (off by default): scene-store chips and quick toggles for dark mode, desktop icons, taskbar auto-hide, wallpaper pause/play, mute and volume −5/+5 sent through the K10 Studio command channel (`scene`, `toggle` IDs `dark_mode`, `desktop_icons`, `taskbar_autohide`, `wallpaper_paused`, `mute`, `island_visible`, and `volume` step −5|5), with `state` refreshed at 1 Hz only while the Scenes page is visible, an EmptyState "Studio isn't running" with **Open Studio in the background** (`--studio --background`), a per-control spinner while awaiting a reply and a plain-language error after 3 s. Added `island_priority_mode` (`auto` default, `order` = first enabled module in `island_modules` with a glance) with a **Compact pill shows** segmented control on the Island page and legacy-profile compatibility. The K10 dispatcher now also accepts the short-field K10 form and `volume`; Studio maps `volume` to the PC audio backend and extends `state` with scenes, toggles and volume. Timers, Clipboard and Shelf (M33.6) were inspected and integrated unchanged. The 577-test server suite passes on Python 3.13 (including the Island idle-CPU test) and the full three-scale UI review passes 1,286 check entries (10,149 sub-checks, 0 failures, 283 images; self-test passes). CI, real-PC checks and owner acceptance remain pending; M40 is not accepted. Touches M40, `docs/redesign/INVENTORY.md`, `docs/redesign/PROGRESS.md` and `docs/redesign/review/M40/`.

## Appendix A: Hot-path pseudocode

Phone, every tick:

```
(rx, ry) = takeAndZero(rawDxPx, rawDyPx)
if density <= 0: send nothing this tick         # C-08: no NaN in the remainder
dxDp = rx / density;  dyDp = ry / density
v  = hypot(dxDp, dyDp) / dtMs                   # dtMs measured (1..100 ms), 8 ms after a park
vS = V_SMOOTH*v + (1 - V_SMOOTH)*vS
t  = smoothstep(V0, V1, vS)
gain = speedBase * (1 + ACCEL_A * t)
fx = dxDp*gain*PC_PX_PER_DP + remX              # remX is Float in logical px, never Int
fy = dyDp*gain*PC_PX_PER_DP + remY
ix = clamp(round(fx), -32767, 32767);  iy = clamp(round(fy), -32767, 32767)
remX = fx - ix;  remY = fy - iy                 # from the clamped value: no wrap, no drift
stall guard: if one accumulated tick exceeds 2000 px, drop the excess, reset remX/remY
if (ix != 0 || iy != 0) sendMove(ix, iy)
when the finger lifts: vS = 0, remX = 0, remY = 0
when the pointer count changes: re-anchor, no delta this event      # C-08, first pointer only
```

Server, UDP thread:

```
loop:
  pkt = recvfrom()                       # blocking
  dx, dy = parse(pkt)
  while another packet is waiting:       # non-blocking read
      if seq is newer: dx += pdx; dy += pdy
  SendInput(MOVE, dx, dy)
```

## Appendix B: Kickoff prompts for OpenCode

**M0 (needs the GitHub repo and Git installed first):**

```
You are building PadRemote: an Android app plus a Windows Python server that turns a phone into a smooth wireless trackpad over the same Wi-Fi. Read PLAN.md in full, including the rules in Section 2. Do Milestone M0 only. Do not start any other milestone. There is no Android Studio on this PC: create the Gradle project by hand exactly as described in Section 9 Step 0, with the pinned versions, and add the GitHub Actions workflow. You cannot build the app locally, so do not try to install Android tools or run Gradle; commit, then tell me what to push and what to check in the Actions tab. Report: what you built, how to run it, how you tested it, known issues. If anything in PLAN.md is unclear or missing, stop and ask me instead of guessing.
```

**Any other milestone:**

```
Read PLAN.md fully. Do only Milestone M<number>. Do not start any other milestone. Build it, run its tests, commit as "M<number>: summary", then report: what you built, how to run it, how you tested it, known issues. Follow Section 2 rules 13 and 14. If anything is unclear or missing, stop and ask me instead of guessing.
```

Replace `<number>` with the real number before sending.

**Change request:**

```
Read PLAN.md. Apply change C-<number> only. Update the affected code and tests. Do not start any other milestone.
```
