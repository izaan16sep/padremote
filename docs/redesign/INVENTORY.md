# M27 baseline inventory

This records the pre-redesign features that later milestones must preserve. A test reference names the characterization or contract test that currently covers the behavior; it is not a claim of manual acceptance.

## Studio and Island

| Area | Existing behavior | Evidence |
| --- | --- | --- |
| Studio launch | `launcher.py` keeps the server as the no-argument path and dispatches `--studio` / `--island`; the tray launches source or frozen commands. M39 uses the per-user `QLocalServer` command endpoint for Studio single-instance activation and optional tray-backed background mode. | `tests/test_launcher.py`, `tests/test_m39_scenes.py` |
| Studio pages | Dashboard, Desktop, Island, Widgets, Tools, Scenes and Settings tabs. Dashboard links to Island, Scenes, Tools and Settings. | `tests/test_ui_smoke.py::StudioUiSmokeTests.test_studio_window_builds_all_pages` |
| Desktop settings | Guarded theme, accent, wallpaper, desktop icons, taskbar, display-mode and slideshow controls; previous native values are journaled for restore/recovery. Since M38 they live on `ui/pages/wallpapers.py` (`WallpapersPage`) with fit-mode, monitor-picker, live-wallpaper and ThumbGrid additions; `StudioWindow` aliases `native_status`, `native_setting_controls`, `slideshow_enabled`, `slideshow_interval` and `slideshow_timer` to the page. | `tests/test_studio.py::StudioCoreTests.test_guarded_setting_backs_up_before_apply_and_restores`, `test_journal_recovers_display_mode_after_simulated_mid_change_kill`, `tests/test_m38_wallpapers.py` |
| Tool Hub | Catalog validation, installed-tool resolution, safe start/stop, slots, presets, winget confirmation/logging and adapters for Rainmeter, Wallpaper Engine, Lively, Seelen, YASB, Zebar, GlazeWM, Komorebi, Windhawk, PowerToys, Flow Launcher and TranslucentTB. Since M38 the Tools shell page is `ui/pages/tools.py` (`ToolsPage`) with grouped `ToolCard`s, StatusChips, SearchField, collapsed Available-to-install group and a worker-thread catalogue-only winget flow that confirms the exact command and verifies with `winget show` first; the manual winget preset row is preserved inside the page. | `tests/test_studio.py::StudioCoreTests.test_catalog_is_validated`, `test_tool_manager_starts_only_a_resolved_executable`, adapter FakeRunner contract tests, `tests/test_m38_tools.py` |
| Scenes | Work, Night, Game, Presentation and Clean built-ins; time and process-start triggers; step execution and rollback. M39 persists validated custom scenes in `%APPDATA%\PadRemote\studio\scenes\`, adds Look and Island profile steps with rollback, and provides scene cards/editor and Island profile import/export. | `tests/test_studio.py::StudioCoreTests.test_builtin_scenes_keep_the_current_actions_and_order`, `test_scene_failure_rolls_back_the_failing_step_too`, `test_trigger_engine_matches_only_valid_kinds`, `tests/test_m39_scenes.py` |
| Settings | Existing Island behavior and edge/alignment placement controls, clipboard privacy, Smooth Guard, Island autostart, update checks and diagnostics remain available; M39 organizes them into General, Behaviour, Shortcuts, Taskbar, Privacy, Performance, Diagnostics and About, with Shortcuts and Taskbar explicitly disabled for their later milestones. | `tests/test_m39_scenes.py::BackgroundAndSettingsTests`, `tests/test_ui_smoke.py::StudioUiSmokeTests.test_studio_window_builds_all_pages` |
| Island | Non-activating topmost window with status, pairing QR, now-playing controls, widgets, productivity, tools, clipboard/Shelf and settings pages; collapsed and expanded layouts. | `tests/test_ui_smoke.py::StudioUiSmokeTests.test_island_pages_switch_without_server`, local IPC tests, productivity and clipboard tests in `test_studio.py` |
| Island safeguards | Clipboard history and phone clipboard sync default off; lyrics, weather and update checks default off; display/native settings use guarded restore. | `padstudio/core/settings.py::DEFAULTS`; `tests/test_studio.py` guarded settings and clipboard tests |
| Diagnostics and operations | Diagnostics export redacts secrets; update check is opt-in; Island autostart is independently configurable. M39 exposes these in Settings and runs update checks off the UI thread. | `tests/test_studio.py::StudioCoreTests.test_diagnostics_export_redacts_known_secret_keys`, `tests/test_m39_scenes.py::BackgroundAndSettingsTests` |

## Persisted setting defaults

`SettingsStore` accepts only these keys. Unless otherwise noted, the setting is currently read from or written to `%APPDATA%\PadRemote\settings.json`.

| Key | Default | Current use |
| --- | --- | --- |
| `island_enabled` | `true` | Start/show Island |
| `island_position` | `top_center` | Island placement |
| `island_offset_dp` | `8` | Placement offset |
| `island_tab_icons` | `"icons"` | Island tab display: `"icons"` or `"labels"` |
| `island_priority_mode` | `"auto"` | Compact glance selection: `"auto"` by module priority or `"order"` by `island_modules` |
| `island_open_on` | `click` | Click or hover open mode |
| `island_close_delay_ms` | `600` | Close delay |
| `island_peek_s` | `3` | Track-change peek duration |
| `island_hide_fullscreen` | `true` | Hide over full-screen apps |
| `clipboard_sync_enabled` | `false` | Allow text sync to phone |
| `clipboard_history_enabled` | `false` | In-memory Island clipboard history |
| `lyrics_enabled` | `false` | Optional lyrics lookup remains off |
| `weather_enabled` | `false` | Optional weather remains off |
| `update_check_enabled` | `false` | Opt-in update check |
| `slideshow_enabled` | `false` | Wallpaper slideshow |
| `slideshow_interval_s` | `300` | Slideshow interval |
| `wallpaper_fit` | `"fill"` | Last applied wallpaper fit mode (`fill`/`fit`/`stretch`/`tile`/`center`/`span`); Windows registry values are journaled through `wallpaper_fit` |
| `wallpaper_monitor` | `"all"` | Last monitor chosen in the Wallpapers monitor picker (`all` or a monitor serial/name) |
| `smooth_guard_enabled` | `false` | Smooth Guard |
| `island_autostart` | `false` | Windows Island autostart |
| `wallpaper_current_id` | `""` | Current wallpaper selection |
| `wallpaper_paused` | `false` | Wallpaper pause state |
| `tray_on` | `true` | Tray icon |
| `performance_mode` | `true` | Server performance mode |
| `log_level` | `"INFO"` | Server log level |
| `studio_background` | `"ask"` | Ask whether to keep Studio running when its window closes |
| `tcp_port` | `48650` | Server TCP port |
| `udp_port` | `48651` | Pointer UDP port |

`tests/test_studio.py::StudioCoreTests.test_settings_round_trip` covers persistence; all defaults and the strict allowed-key set are defined in `padstudio/core/settings.py`.

## M33.1 Island control mapping

The M33.1 page replaces the Part 1 Island settings layout without removing its controls or changing the persisted behavior.

| Part 1 control | Persisted setting | M33.1 location |
| --- | --- | --- |
| Show the Island | `island_enabled` | PageHeader master switch |
| Legacy position | `island_position` | Retained for compatibility; settings-version 3 migration maps all four legacy values to `island_edge` and `island_align` |
| Edge alignment | `island_edge`, `island_align` | Placement ScreenMap and Start/Centre/End control |
| Distance from edge | `island_offset_dp` | Placement card, 0–48 dp; defaults to 8 dp and is zero for a notch |
| Shift along edge | `island_offset_along_dp` | Placement card, −800 to 800 dp; migrates the old `island_horizontal_offset_dp` value |
| Selected monitor | `island_monitor` | Placement ScreenMap; `"primary"` or a name/serial/model identity |
| Lock | `island_locked` | Placement card; locked by default |
| Shape override | `island_shape` | Placement card; `"auto"`, `"pill"`, `"rounded"` or `"notch"` |
| Expanded width preset | `island_size_preset` | Placement card; Small 400, Medium 440, Large 480 dp before Island scaling |
| Size | `island_scale` | Appearance card size slider |
| Reduce motion | `ui_reduce_motion` | Appearance card System/On/Off control |
| When idle | `island_idle_style` | Behaviour card |
| Open with | `island_open_on` | Behaviour card; Hover delay is shown only when Hover is selected |
| Hover delay | `island_hover_delay_ms` | Behaviour card, conditional on Hover |
| Hide in full-screen apps | `island_hide_fullscreen` | Behaviour card |
| Module enablement and order | `island_modules` | Modules cards; switches, drag reorder and Alt+Up/Alt+Down |

`island_position` and `island_horizontal_offset_dp` remain in the settings file so existing installations are not destructively rewritten; the new placement keys take precedence after migration. Settings-version 3 preserves the old position string while mapping `top_center`, `top_left`, `top_right` and `bottom_center` to the new edge/alignment pair. Drag writes only the five placement values and merges them into the latest settings file atomically. Reset from the Studio or tray restores top/centre on the primary display without changing lock, shape, size or other settings.

## M33.2 Island tab style

The Appearance card's Tab style control persists `island_tab_icons`. `"icons"` shows icon-only inactive tabs and the icon plus label for the active tab; `"labels"` restores text tabs without icons. Only currently implemented Island modules are shown.

## M33.3 Island styles and notification bars

The Style block lists all ten styles as tiles and persists `island_style` (`notch`, `float`, `twin`, `cards`, `fluent`, `neon`, `paper`, `pastel`, `terminal`, `line`; default and unknown-value fallback `float`). Picking a tile applies the style at once with the shared Undo toast. **Match colours** applies only the selected style's `suggested_look` to `look_id` (it never changes `island_style`). The pre-existing `look_id` and every other persisted setting keep their behavior.

| Control | Persisted setting | Notes |
| --- | --- | --- |
| Style tiles (10) | `island_style` | K14 `IslandStyleSpec` table in `ui/island/styles.py`; unknown values fall back to `float` |
| Match colours | `look_id` | Applies the selected style's suggested look; Undo restores the previous style only when a style changed |
| Volume bar | `island_bar_volume` | Default `true`; 1.6 s Peek bar on volume/mute changes |
| Brightness bar | `island_bar_brightness` | Default `true`; 1.6 s Peek bar on brightness changes; absent source shows "Brightness is not available on this display" |
| Shape override | `island_shape` | Default `"auto"` lets the style choose; `"pill"`, `"rounded"` and `"notch"` override the shape |

`settings_version` 3 migration adds `island_style = "float"`, `island_shape = "auto"`, and boolean bar switches defaulting to `true`, coercing malformed values. Notification bars reuse the Peek state, return to the prior state after 1.6 s, extend on repeated changes, and are suppressed for fullscreen, app rule, user hide and `pad_active`. Volume changes are delivered immediately by the read-only Core Audio endpoint callback (`AudioVolumeWatcher`, marshalled to the UI thread with a queued Qt signal), with the `WindowsMediaBackend` read once per second kept as a fallback when registration fails; brightness is read from `WmiMonitorBrightness` through COM WMI on the hub worker thread (every 3 s) with a PowerShell fallback. The preview state switcher adds Volume and Brightness, and Play demo cycles Resting, Volume, Brightness and Open. Review evidence: `tests/test_m33_3_styles.py`, `tests/test_ui_smoke.py`, and `docs/redesign/review/M33.3/`.

## M34 Island placement and shape

The Island placement contract is implemented by the pure `ui/island/placement.py` helpers. Screen geometry and available work areas are read through `winapi/monitors.py`; Qt uses each screen's logical geometry and display scaling. The Island can dock to any work-area edge, align Start/Centre/End, apply edge and along-edge offsets, and preserve a monitor identity. Missing displays use the primary screen for the run without rewriting the saved monitor. A placement that becomes less than 95% visible recovers to the default top/centre/primary position for that run and shows one recovery Peek.

The Studio Placement card uses `ScreenMap`, distance/shift sliders, lock, shape and expanded-size controls, plus Reset position. Dragging is available only while unlocked, snaps to the nearest screen edge, and atomically updates only placement keys. `padstudio --island --safe` applies temporary safe defaults without writing settings. The tray also exposes Reset Island position. The M34 C15 harness checks every style, edge and alignment across one- and two-monitor layouts, mixed display scales, taskbars on each edge and 100/125/150% Island scales.

## M33.5/M33.6 Island modules

Home, Controls, Apps and Settings are M33.5 modules. Timers, Clipboard and Shelf are M33.6 modules. The three original modules remain first; new module IDs are appended but the persisted module default remains `["phone", "now", "system"]`. Controls reuse the existing native audio/media actions and do not write brightness. Apps reuse `core/launcher.py` and `winapi/launcher.py`. Clipboard reuse `core/clipboard.py` and `winapi/clipboard.py`. Shelf reuse `core/shelf.py` and the existing launcher worker.

M40 adds the `scenes` module off by default, using the K10 `scene`, `toggle`, `volume`, `state` and `raise` commands over the Studio local server. Its Expanded page shows scene-store chips and quick controls for dark mode, desktop icons, taskbar auto-hide, wallpaper pause/play, mute and volume −5/+5, with 1 Hz `state` refresh only while visible, per-control busy spinners, a 3 s plain-language timeout error, and an EmptyState with an **Open Studio in the background** action when Studio is unavailable. `island_priority_mode` defaults to `"auto"` and supports `"order"`; the Island page exposes it as **Compact pill shows**. Existing M39 profile files without the new key load with `"auto"`.

## Loopback IPC

`LocalIpc` listens only on `127.0.0.1`, requires its local token, reads one bounded JSON-lines request, and returns a JSON object.

| Request `t` | Purpose | Evidence |
| --- | --- | --- |
| `ping` | Health check | `tests/test_localipc.py::LocalIpcTests.test_loopback_server_requires_token_and_handles_status` |
| `status` | Server/phone/pairing status | `tests/test_localipc.py::LocalControlTests.test_pin_is_returned_only_during_pair_window` |
| `island_snapshot` | Status combined with current track metadata | `tests/test_localipc.py::LocalControlTests.test_island_snapshot_combines_status_and_track_without_art` |
| `now` | Media state and optional bounded album art | `tests/test_localipc.py::LocalControlTests.test_island_media_request_uses_existing_media_provider` |
| `widgets` | CPU/RAM/GPU, battery and network sample | `tests/test_localipc.py::LocalControlTests.test_widget_request_has_expected_shape` |
| `pair_open`, `pair_close` | Open/close the PIN display window | `tests/test_localipc.py::LocalControlTests.test_pin_is_returned_only_during_pair_window` |
| `media` | Playback, seek, volume and explicit mute actions | `tests/test_localipc.py::LocalControlTests.test_studio_can_set_explicit_mute_state`; `tests/test_media.py` |
| `studio_poll` | Poll queued phone desktop action | `tests/test_localipc.py::LocalControlTests.test_studio_poll_and_result_complete_phone_command` |
| `studio_result` | Complete the pending phone desktop action | `tests/test_localipc.py::LocalControlTests.test_studio_poll_and_result_complete_phone_command` |
| `desk` | Local Island-to-Studio scene request only | `tests/test_localipc.py::LocalControlTests.test_local_island_scene_command_is_queued_for_studio` |

## Phone `desk` command allowlist

The secure-v2 phone message uses `t="desk"`, action `a`, an allowlisted ID, and an optional typed value. The server validates the ID before queueing it for Studio. `tests/test_studio.py::StudioCoreTests.test_phone_desk_command_inventory_is_characterized` records current accepted and rejected examples; `tests/test_localipc.py::LocalControlTests.test_desktop_controls_are_explicitly_unavailable_in_legacy_mode` records that legacy transport does not dispatch these controls.

| Action | Accepted ID/value shape |
| --- | --- |
| `scene` | `work`, `night`, `game`, `presentation`, `clean`, `restore` |
| `toggle` | `dark_mode`, `desktop_icons`, `taskbar_hide`, `wallpaper_pause`, `mute`, `island`; boolean value |
| `tool` | Catalog IDs marked for phone and present in the executable allowlist; boolean value |
| `wp` | `next`, `previous`, or a 16-character lowercase hexadecimal wallpaper ID |
| `island` | `show`, `hide` |
| `layout` | `save`, `restore`, half/third and corner layout IDs |
| `display` | `internal`, `clone`, `extend`, `external` |
| `monitor` | Decimal monitor number 1–16 |
| `macro` | Lowercase letters, digits, `_` or `-`, maximum 32 characters |
| `audio_app` | Decimal process ID and integer volume 0–100 |
| `audio_output` | 24-character lowercase hexadecimal endpoint ID |
| `clipboard` | `read` |
| `thumb` | 16-character lowercase hexadecimal thumbnail ID |

## M27 launch and harness tests

`tests/test_launcher.py` characterizes all three launcher routes and source/frozen tray command construction. `tests/test_review_harness.py` deliberately supplies translucent Island paint and a window larger than its rendered shape; C1 and C2 must reject those fixtures. The offscreen harness is `tools/ui_review.py` and uses only the already-pinned PySide6 and Pillow dependencies.
