from __future__ import annotations

import sys
import os
import time
import logging
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QEvent, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QImage
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSlider,
    QApplication,
    QComboBox,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from ...core.launcher import Launcher
from ...core.runner import Runner
from ...core.settings import SettingsStore
from ...core.theme.library import LookLibrary
from ...core.theme.model import Overrides
from ...ipc import IpcClient
from ...ui.metrics import (
    ISLAND_OFFSET_DP,
    ISLAND_POSITION_DRAG_THRESHOLD_PX,
    ISLAND_POSITION_SNAP_DP,
    ISLAND_TEMPORARY_HIDE_MS,
    ISLAND_PHONE_PEEK_DURATION_MS,
    ISLAND_TIMER_PEEK_MS,
    ISLAND_TIMER_PEEK_PRIORITY,
    ISLAND_MILLISECONDS_PER_SECOND,
    ISLAND_PERCENT_SCALE,
    ISLAND_AUTOHIDE_DEFAULT_S,
    ISLAND_CLOSE_DELAY_MS,
    ISLAND_COMPACT_SIZE,
    ISLAND_HOTZONE_EXTRA_DP,
    ISLAND_VISIBILITY_POLL_MS,
    ISLAND_SYSTEM_PRIORITY,
    ISLAND_GAME_STRIP_SIZE,
    ISLAND_COEXIST_POLL_MS,
    ISLAND_CONFLICT_PEEK_PRIORITY,
    ISLAND_CONFLICT_PEEK_MS,
    ISLAND_BACKDROP_REFRESH_MS,
    ISLAND_BACKDROP_SETTLE_MS,
    ISLAND_WALLPAPER_POLL_MS,
)
from ...core.theme.dominant import accent_from_art, accent_from_image_file
from ...native.wallpaper import get_wallpaper as read_current_wallpaper
from ...ui.services.hub import Hub, parse_brightness
from ...ui.services.ipc_worker import IpcWorker, NO_CHANGE
from ...ui.strings import text
from ...ui.theme_manager import ThemeManager
from ...adapters.wallpaper_engine import WallpaperEngineAdapter
from ...winapi.animations import show_animations_enabled
from ...winapi.brightness import read_brightness
from ...winapi.clipboard import ClipboardListener
from ...winapi.fullscreen import is_fullscreen
from ...winapi.foreground import executable_matches, foreground_executable
from ...winapi.capture import capture_exclusion_supported, set_capture_exclusion
from ...winapi.privacy import read_privacy_status
from ...winapi.monitors import ScreenWatcher, screen_descriptors
from ...winapi.windowstyle import apply_island_window_style
from padserver import config as server_config

from .bars import NativeVolumeSource
from .backdrop import (
    BackdropProvider, blur_tint, should_capture_backdrop, surface_mode,
)
from .controller import IslandController
from .geometry import island_size
from .placement import Placement, Rect, compute_rect, snap_placement, visible_fraction
from .placement import screen_for
from .visibility import HiddenReason, VisibilityInputs, VisibilityPolicy
from .hotzone import HotZone, hotzone_rect
from .game_strip import GameStripWindow
from .coexist import conflicting_executables, conflict_message
from ...winapi.windows_scan import list_windows
from .launcher import LaunchWorker
from .modules import (
    AppsModule,
    ClipboardModule,
    ControlsModule,
    HomeModule,
    NowModule,
    PhoneModule,
    ScenesModule,
    SettingsModule,
    ShelfModule,
    SystemModule,
    TimersModule,
)
from .settings_watcher import SettingsWatcher
from .shelf_worker import ShelfWorker
from .state import IslandState, IslandStateMachine
from .styles import style_for, style_radius
from .styles import shape_for
from .surface import IslandSurface
from .view import IslandView


_UNSET = object()
log = logging.getLogger(__name__)
_SAFE_RUN_OVERRIDES = {
    "island_enabled": True,
    "island_edge": "top",
    "island_align": "center",
    "island_offset_along_dp": 0,
    "island_monitor": "primary",
    "island_locked": True,
    "island_shape": "auto",
    "island_size_preset": "medium",
    "island_offset_dp": ISLAND_OFFSET_DP,
    "island_hide_fullscreen": True,
    "look_material": None,
    "island_visibility": "always",
    "island_hide_apps": [],
    "island_hide_from_capture": False,
    "island_privacy_dots": False,
    "game_mode": False,
    "game_mode_strip": False,
    "island_blur": "off",
    "island_smart_glass": True,
}


class IslandWindow(QWidget):
    volume_event = Signal(int, bool)
    clipboard_text = Signal(str)

    def __init__(
        self,
        theme_manager: ThemeManager | None = None,
        settings: SettingsStore | None = None,
        style_applier: Callable[[QWidget], bool] | None = None,
        parent=None,
        *,
        safe_mode: bool = False,
        volume_source=None,
        brightness_reader: Callable[[], int | None] | None = None,
        clock: Callable[[], float] | None = None,
        wall_clock=None,
        apps_loader: Callable[[], dict[str, str]] | None = None,
        app_launcher: Callable[[str], None] | None = None,
        clipboard_listener_factory=None,
        clipboard_writer=None,
        audio_backend=None,
        timer_beep=None,
        shelf_worker_factory=None,
        launch_worker=None,
        foreground_reader=None,
        capture_exclusion_setter=None,
        privacy_reader=None,
        wallpaper_adapter=None,
        wallpaper_reader: Callable[[], str] | None = None,
        backdrop_provider=None,
        transparency_reader=None,
        studio_command_client=None,
    ) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.settings = settings or SettingsStore(server_config.SETTINGS_PATH)
        self._island_enabled = self.settings.get("island_enabled") is True
        self.safe_mode = safe_mode
        if safe_mode:
            self.settings.set_run_overrides(_SAFE_RUN_OVERRIDES)
        self._runtime_placement: Placement | None = None
        self._placement_recovery_pending = False
        self._missing_monitor_logged = False
        self._foreground_reader = foreground_reader or foreground_executable
        self._capture_exclusion_setter = (
            capture_exclusion_setter or set_capture_exclusion
        )
        self._privacy_reader = privacy_reader or read_privacy_status
        self.wallpaper_adapter = (
            wallpaper_adapter or WallpaperEngineAdapter(Runner())
        )
        self._wallpaper_reader = wallpaper_reader or read_current_wallpaper
        self._dynamic_source = "fixed"
        self._wallpaper_accent = ""
        self._wallpaper_signature = _UNSET
        self._wallpaper_pending = False
        self._game_mode_active = False
        self._game_mode_pause_pending = False
        self._game_mode_paused_wallpaper = False
        self._capture_exclusion_active = False
        self._backdrop_provider = backdrop_provider or BackdropProvider()
        self._transparency_reader = (
            transparency_reader or self._backdrop_provider.transparency_enabled
        )
        self._backdrop_request = None
        self._backdrop_generation = 0
        self._backdrop_pending_generation: int | None = None
        self._backdrop_refresh_pending = False
        self._backdrop_transparency_enabled = True
        self._fullscreen_for_backdrop = False
        self._backdrop_error_logged = False
        self._game_strip: GameStripWindow | None = None
        self._game_worker = IpcWorker(
            None,
            jobs={
                "game_pause": self._game_pause_job,
                "game_resume": self._game_resume_job,
            },
        )
        self._game_worker.result.connect(self._game_mode_result)
        self._visibility_activity_at = time.monotonic()
        self._foreground_checked_at = 0.0
        self._foreground_app_rule = False
        self._hotzone_inside = False
        self._hotzone_hovered = False
        self._hotzone: HotZone | None = None
        self._last_conflict: str | None = None
        self._conflict_peeked = False
        self._coexist_payload = None
        self._coexist_worker = IpcWorker(
            None,
            jobs={"coexist": self._coexist_poll_job},
        )
        self._coexist_worker.result.connect(self._coexist_result)
        self._drag_origin: QPoint | None = None
        self._drag_geometry = None
        self._dragging = False
        application = QApplication.instance()
        self._screens = (
            screen_descriptors(application) if application is not None else []
        )
        self.theme_manager = theme_manager or self._theme_manager()
        self.machine = IslandStateMachine(
            idle_style=self.settings.get("island_idle_style"),
            modules=self.settings.get("island_modules"),
            open_on=self.settings.get("island_open_on"),
            hover_delay_ms=self.settings.get("island_hover_delay_ms"),
            close_delay_ms=self.settings.get("island_close_delay_ms"),
        )
        self.surface = IslandSurface(self.theme_manager, self)
        self.surface.set_style(self._style_spec().id)
        self.surface.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, False,
        )
        window_layout = QVBoxLayout(self)
        window_layout.setContentsMargins(0, 0, 0, 0)
        window_layout.setSpacing(0)
        window_layout.addWidget(self.surface)
        surface_layout = QVBoxLayout(self.surface)
        surface_layout.setContentsMargins(0, 0, 0, 0)
        surface_layout.setSpacing(0)

        client = IpcClient(token_path=server_config.STUDIO_TOKEN_PATH)
        self._brightness_reader = brightness_reader or read_brightness
        self._volume_source = volume_source or NativeVolumeSource()
        self._volume_listener_started = False
        self._brightness_poll_previous = _UNSET
        self._volume_poll_previous = _UNSET
        self.hub_worker = IpcWorker(
            client,
            jobs={
                "brightness": self._brightness_poll_job,
                "volume": self._volume_poll_job,
                "privacy": self._privacy_poll_job,
                "backdrop": self._backdrop_job,
                "accent": self._accent_job,
                "wallpaper": self._wallpaper_job,
            },
        )
        primed = self.hub_worker.prime(("brightness", "volume"))
        self.action_worker = IpcWorker(client)
        self.hub = Hub(self.hub_worker, initial_volume=primed.get("volume"))
        self.hub_worker.result.connect(self._backdrop_result)
        self.hub_worker.result.connect(self._dynamic_result)
        self.phone_module = PhoneModule()
        self.now_module = NowModule(
            self.action_worker, theme_manager=self.theme_manager,
        )
        self.system_module = SystemModule()
        self._apps_loader = apps_loader
        self._clipboard_listener_factory = clipboard_listener_factory
        self._clipboard_listener = None
        self._shelf_worker_factory = shelf_worker_factory
        self.home_module = HomeModule(clock=wall_clock)
        self.controls_module = ControlsModule(
            self.action_worker, now=clock or time.monotonic,
            audio=audio_backend,
        )
        self.apps_module = AppsModule(
            theme_manager=self.theme_manager,
            launch=app_launcher,
        )
        self.settings_module = SettingsModule(
            self.settings, now=clock or time.monotonic,
        )
        self.timers_module = TimersModule(
            settings=self.settings,
            now=clock or time.monotonic,
            beep=timer_beep,
        )
        self.clipboard_module = ClipboardModule(
            writer=clipboard_writer,
            enabled=self.settings.get("island_clipboard_enabled") is True,
        )
        self.shelf_module = ShelfModule(theme_manager=self.theme_manager)
        self.scenes_module = ScenesModule(client=studio_command_client)
        self.view = IslandView(
            self.theme_manager,
            self.phone_module,
            self.now_module,
            self.system_module,
            self.surface,
            additional_modules={
                "home": self.home_module,
                "controls": self.controls_module,
                "apps": self.apps_module,
                "settings": self.settings_module,
                "timers": self.timers_module,
                "clipboard": self.clipboard_module,
                "shelf": self.shelf_module,
                "scenes": self.scenes_module,
            },
        )
        self.view.installEventFilter(self)
        self._drag_targets = {self.view, self.surface}
        self._visibility_targets = {self.view, self.surface}
        for child in self.view.findChildren(QWidget):
            ancestor = child
            interactive = False
            while ancestor is not None and ancestor is not self.view:
                if isinstance(
                    ancestor,
                    (QAbstractButton, QAbstractSlider, QComboBox, QLineEdit),
                ):
                    interactive = True
                    break
                ancestor = ancestor.parentWidget()
            if interactive:
                continue
            child.installEventFilter(self)
            self._drag_targets.add(child)
            self._visibility_targets.add(child)
        self.surface.installEventFilter(self)
        surface_layout.addWidget(self.view)

        self.launch_worker = launch_worker or LaunchWorker()
        self.module_worker: IpcWorker | None = None
        self.apps_module.refresh_requested.connect(self._load_apps)
        if app_launcher is None:
            self.apps_module.launch_requested.connect(
                self.launch_worker.start_path
            )
        self.apps_module.open_studio_requested.connect(self._open_studio_page)
        self.clipboard_module.enable_requested.connect(
            self._set_clipboard_enabled
        )
        self.clipboard_text.connect(
            self._clipboard_text_received,
            Qt.ConnectionType.QueuedConnection,
        )
        self.shelf_worker: ShelfWorker | None = None
        self.shelf_module.refresh_requested.connect(self._refresh_shelf)
        self.shelf_module.add_requested.connect(self._add_shelf_path)
        self.shelf_module.remove_requested.connect(self._remove_shelf_path)
        self.shelf_module.open_requested.connect(self.launch_worker.start_path)
        self.settings_module.setting_changed.connect(self._save_module_setting)
        self.settings_module.hide_requested.connect(self._hide_for_hour)
        self.settings_module.open_studio_requested.connect(
            self._open_studio_page
        )
        self.scenes_module.open_studio_requested.connect(
            self._open_studio_background
        )
        self.timers_module.timer_finished.connect(self._timer_finished)
        self.phone_module.open_phone_page.connect(self._open_phone_page)
        self.home_module.glance_changed.connect(self._refresh_glance)
        self.controls_module.changed.connect(self._refresh_glance)
        self.timers_module.running_changed.connect(self._refresh_glance)
        self.timers_module.glance_changed.connect(self._refresh_glance)
        self.view.drop_files.connect(self._shelf_drop_files)
        self.view.expand_module_requested.connect(self._expand_module)
        self.launch_worker.failed.connect(self._show_launch_error)
        self.hub.snapshot_changed.connect(self._update_snapshot)
        self._last_brightness: int | None = parse_brightness(
            primed.get("brightness")
        )
        self.brightness_available = self._last_brightness is not None
        self.hub.brightness_changed.connect(self._brightness_sample)
        self.hub.volume_changed.connect(self._volume_changed)
        self.volume_event.connect(
            self._apply_volume_event,
            Qt.ConnectionType.QueuedConnection,
        )
        self.setAccessibleName(text("island_accessible_name"))
        self.setAccessibleDescription(text("island_accessible_description"))
        spec = self._style_spec()
        size = island_size(
            self.machine.state,
            scale=self.settings.get("island_scale"),
            style_id=spec.id,
        )
        self.resize(size.width, size.height)
        window_layout.activate()
        surface_layout.activate()
        self.setFixedSize(size.width, size.height)
        self.surface.setFixedSize(size.width, size.height)
        self.view.setFixedSize(size.width, size.height)
        self.view.stack.setFixedSize(size.width, size.height)
        self.surface.set_corner_radius(self._corner_radius(self.machine.state))
        self._sync_shape()
        (style_applier or apply_island_window_style)(self)
        self._apply_capture_exclusion()

        reduce_motion = self.settings.get("ui_reduce_motion")
        system_animations_enabled = (
            show_animations_enabled()
            if reduce_motion == "system"
            else True
        )
        self.theme_manager.set_reduced_motion(
            reduce_motion == "on"
            or (reduce_motion == "system" and not system_animations_enabled)
        )
        self.controller = IslandController(
            self,
            system_animations_enabled=system_animations_enabled,
            now=clock or time.monotonic,
        )
        self._last_snapshot = self.hub.snapshot
        self.theme_manager.theme_changed.connect(self._theme_changed)
        self.view.set_style(spec.id)
        self.view.set_state(
            self.machine.state,
            active_module=self.machine.active_module,
            peek_module=self.machine.peek_module,
            enabled_modules=self.machine.modules,
            peek_kind=self.machine.peek_kind,
            bar_kind=self.machine.bar_kind,
            bar_value=self.machine.bar_value,
            bar_muted=self.machine.bar_muted,
            style_id=spec.id,
        )
        self.view.set_tab_icons(
            self.settings.get("island_tab_icons") == "icons",
        )
        self.view.set_priority_mode(
            self.settings.get("island_priority_mode"),
        )
        self.view.update_snapshot(self.hub.snapshot)
        self.controls_module.set_volume(
            self.hub.snapshot.media.volume,
            self.hub.volume[1] if self.hub.volume is not None else False,
        )
        self.controls_module.set_brightness(self._last_brightness)

        self.view.set_privacy_dots_enabled(
            self.settings.get("island_privacy_dots") is True,
        )
        self.settings_watcher = SettingsWatcher(self.settings.path)
        self.settings_watcher.changed.connect(self._settings_changed)
        self.screen_watcher = (
            ScreenWatcher(application, self._screens_changed)
            if application is not None else None
        )
        self._sync_position()
        self.condition_timer = QTimer(self)
        self.condition_timer.setInterval(ISLAND_VISIBILITY_POLL_MS)
        self.condition_timer.timeout.connect(self._check_conditions)
        self.backdrop_timer = QTimer(self)
        self.backdrop_timer.setInterval(ISLAND_BACKDROP_REFRESH_MS)
        self.backdrop_timer.timeout.connect(self._request_backdrop_capture)
        self.backdrop_settle_timer = QTimer(self)
        self.backdrop_settle_timer.setSingleShot(True)
        self.backdrop_settle_timer.setInterval(ISLAND_BACKDROP_SETTLE_MS)
        self.backdrop_settle_timer.timeout.connect(
            self._request_backdrop_capture,
        )
        self.coexist_timer = QTimer(self)
        self.coexist_timer.setInterval(ISLAND_COEXIST_POLL_MS)
        self.coexist_timer.timeout.connect(self._request_coexist_scan)
        self._temporary_hide_timer = QTimer(self)
        self._temporary_hide_timer.setSingleShot(True)
        self._temporary_hide_timer.setInterval(ISLAND_TEMPORARY_HIDE_MS)
        self._temporary_hide_timer.timeout.connect(self._restore_after_hide)
        self._hotzone_reveal_timer = QTimer(self)
        self._hotzone_reveal_timer.setSingleShot(True)
        self._hotzone_reveal_timer.setInterval(self.machine.hover_delay_ms)
        self._hotzone_reveal_timer.timeout.connect(self._reveal_from_hotzone)
        self.wallpaper_timer = QTimer(self)
        self.wallpaper_timer.setInterval(ISLAND_WALLPAPER_POLL_MS)
        self.wallpaper_timer.timeout.connect(self._request_wallpaper_accent)
        # Prime the event listener during construction (like the hub worker
        # jobs) so its one-time COM endpoint setup does not overlap the
        # collapsed Island's idle-CPU measurement window (R48).
        self._start_volume_listener()
        if self.clipboard_module.enabled:
            self._start_clipboard_listener()
        self._sync_dynamic_source()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._island_enabled:
            self._check_conditions()
            if self._placement_recovery_pending:
                QTimer.singleShot(0, self._show_placement_recovery)
            if self.isVisible():
                self._start_volume_listener()
                self.hub.show()
                if not self.condition_timer.isActive():
                    self.condition_timer.start()
                self._request_coexist_scan()
                if not self.coexist_timer.isActive():
                    self.coexist_timer.start()
                if self._dynamic_source == "wallpaper":
                    if not self.wallpaper_timer.isActive():
                        self.wallpaper_timer.start()
                    self._request_wallpaper_accent()
                self._request_backdrop_capture()

    def hideEvent(self, event) -> None:
        self.hub.hide()
        self.coexist_timer.stop()
        self.wallpaper_timer.stop()
        self.backdrop_timer.stop()
        self.backdrop_settle_timer.stop()
        self._invalidate_backdrop()
        self.surface.set_backdrop(
            None,
            surface_mode(
                self.theme_manager.theme.material,
                self.settings.get("island_blur"),
                False,
                self._backdrop_transparency_enabled,
            ),
        )
        super().hideEvent(event)
        self._apply_capture_exclusion()

    def _style_spec(self):
        return style_for(self.settings.get("island_style"))

    def _theme_changed(self, theme) -> None:
        self._sync_dynamic_source()
        if theme is not getattr(
            self.theme_manager, "base_theme", self.theme_manager.theme,
        ):
            return
        self.controller.refresh()
        self._apply_capture_exclusion()
        self._request_backdrop_capture()

    def _accent_source(self) -> str:
        setting = self.settings.get("look_accent_source")
        if setting in {"fixed", "album", "wallpaper"}:
            return setting
        base = getattr(
            self.theme_manager, "base_theme", self.theme_manager.theme,
        )
        source = getattr(base, "accent_source", "fixed")
        return source if source in {"fixed", "album", "wallpaper"} else "fixed"

    def _sync_dynamic_source(self) -> None:
        source = self._accent_source()
        changed = source != self._dynamic_source
        self._dynamic_source = source
        self.hub.set_dynamic_source(source)
        if source == "wallpaper":
            if not self.wallpaper_timer.isActive():
                self.wallpaper_timer.start()
            if changed:
                self._request_wallpaper_accent()
        else:
            self.wallpaper_timer.stop()
        if source == "album":
            accent = self.hub.snapshot.media.accent or None
        elif source == "wallpaper":
            accent = self._wallpaper_accent or None
        else:
            accent = None
        self.theme_manager.apply_dynamic_accent(accent)

    def _apply_dynamic_accent(self, accent: str | None) -> None:
        self.theme_manager.apply_dynamic_accent(accent or None)

    def _accent_job(self):
        art = self.hub._accent_payload
        return {"art": art, "accent": accent_from_art(art)}

    def _request_wallpaper_accent(self) -> None:
        if self._dynamic_source != "wallpaper":
            return
        if self._wallpaper_pending or not self.hub_worker.has_job("wallpaper"):
            return
        self._wallpaper_pending = True
        self.hub_worker.request({"t": "wallpaper"})

    def _wallpaper_job(self):
        try:
            path = self._wallpaper_reader()
        except (OSError, ValueError):
            path = ""
        if not isinstance(path, str):
            path = ""
        mtime = None
        if path:
            try:
                mtime = os.stat(path).st_mtime_ns
            except OSError:
                mtime = None
        signature = (path, mtime)
        if signature != self._wallpaper_signature:
            accent = (
                accent_from_image_file(path)
                if path and mtime is not None else None
            )
            self._wallpaper_signature = signature
            self._wallpaper_accent = accent or ""
        return {
            "path": path,
            "mtime": mtime,
            "accent": self._wallpaper_accent,
        }

    def _dynamic_result(self, response: object) -> None:
        if not isinstance(response, dict) or response.get("t") != "wallpaper":
            return
        self._wallpaper_pending = False
        if self._dynamic_source != "wallpaper":
            return
        value = response.get("value")
        if response.get("ok") is True and isinstance(value, dict):
            accent = value.get("accent")
            self._wallpaper_accent = accent if isinstance(accent, str) else ""
        else:
            self._wallpaper_accent = ""
        self._apply_dynamic_accent(self._wallpaper_accent or None)

    def moveEvent(self, event) -> None:
        super().moveEvent(event)
        if hasattr(self, "backdrop_settle_timer"):
            self.backdrop_settle_timer.start()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "backdrop_settle_timer"):
            self.backdrop_settle_timer.start()

    def _volume_job(self):
        sample = self._volume_source.read() if self._volume_source is not None else None
        if sample is None:
            return None
        return {"volume": sample.volume, "muted": bool(sample.muted)}

    def _start_volume_listener(self) -> None:
        if self._volume_listener_started:
            return
        starter = getattr(self._volume_source, "start_listener", None)
        if not callable(starter):
            return
        self._volume_listener_started = True
        try:
            started = starter(self._volume_event)
        except Exception:
            started = False
        if started is False:
            self._volume_listener_started = False

    def _volume_event(self, volume: int, muted: bool) -> None:
        """Runs on the Core Audio listener thread; marshal to the UI thread."""
        try:
            self.volume_event.emit(int(volume), bool(muted))
        except Exception:
            pass

    def _apply_volume_event(self, volume: int, muted: bool) -> None:
        if not self._volume_listener_started:
            return
        self.hub.accept_volume_event(volume, muted)

    def _stop_volume_listener(self) -> None:
        self._volume_listener_started = False
        stop_listener = getattr(self._volume_source, "stop_listener", None)
        if callable(stop_listener):
            try:
                stop_listener()
            except Exception:
                pass

    def _brightness_poll_job(self):
        value = parse_brightness(self._brightness_reader())
        if (
            self._brightness_poll_previous is not _UNSET
            and value == self._brightness_poll_previous
        ):
            return NO_CHANGE
        self._brightness_poll_previous = value
        return value

    def _volume_poll_job(self):
        value = self._volume_job()
        if (
            self._volume_poll_previous is not _UNSET
            and value == self._volume_poll_previous
        ):
            return NO_CHANGE
        self._volume_poll_previous = value
        return value

    def _privacy_poll_job(self):
        status = self._privacy_reader()
        return {
            "available": status.available is True,
            "camera": status.camera is True,
            "microphone": status.microphone is True,
        }

    def _request_coexist_scan(self) -> None:
        if not self.isVisible():
            return
        size = island_size(
            IslandState.COMPACT,
            scale=self.settings.get("island_scale"),
            style_id=self._style_spec().id,
        )
        rect = self.controller._target_rect(IslandState.COMPACT)
        ignored = self.settings.get("island_conflict_ignored")
        self._coexist_payload = (
            Rect(rect.x(), rect.y(), size.width, size.height),
            tuple(ignored) if isinstance(ignored, list) else (),
            self.settings.get("island_scale") / ISLAND_PERCENT_SCALE,
            os.getpid(),
        )
        self._coexist_worker.request({"t": "coexist"})

    def _coexist_poll_job(self):
        payload = self._coexist_payload
        if payload is None:
            return []
        rect, ignored, scale, current_pid = payload
        return list(conflicting_executables(
            list_windows(),
            rect,
            ignored,
            scale=scale,
            current_pid=current_pid,
        ))

    def _coexist_result(self, response: object) -> None:
        if not isinstance(response, dict) or response.get("ok") is not True:
            return
        value = response.get("value")
        executable = (
            value[0]
            if isinstance(value, list)
            and value
            and isinstance(value[0], str)
            else None
        )
        self._last_conflict = executable
        if executable is None or self._conflict_peeked:
            return
        self._conflict_peeked = True
        self.view.set_glance(
            self.machine.active_module,
            conflict_message(executable),
            self.view.glance_icon.text(),
        )
        self.controller.request_peek(
            self.machine.active_module,
            ISLAND_CONFLICT_PEEK_PRIORITY,
            ISLAND_CONFLICT_PEEK_MS,
        )
        self.view.module_peek_label.setText(conflict_message(executable))
        self.view.module_peek_label.setAccessibleName(
            conflict_message(executable)
        )

    def _game_pause_job(self):
        return bool(self.wallpaper_adapter.control("pause").ok)

    def _game_resume_job(self):
        return bool(self.wallpaper_adapter.control("play").ok)

    def _game_mode_result(self, response: object) -> None:
        if not isinstance(response, dict):
            return
        if response.get("ok") is not True:
            if response.get("t") == "game_pause":
                self._game_mode_pause_pending = False
            log.warning("Wallpaper game-mode action could not be completed.")
            return
        if response.get("t") == "game_pause":
            self._game_mode_pause_pending = False
            if response.get("value") is True:
                self._game_mode_paused_wallpaper = True
                self.settings.set("wallpaper_paused", True)
                self.settings.save()
                if not self._game_mode_active:
                    self._request_game_resume()
        elif response.get("t") == "game_resume" and response.get("value") is True:
            self._game_mode_paused_wallpaper = False
            self.settings.set("wallpaper_paused", False)
            self.settings.save()

    def _request_game_resume(self) -> None:
        if self._game_mode_paused_wallpaper:
            self._game_worker.request({"t": "game_resume"})

    def _sync_game_mode(self, d3d_fullscreen: bool) -> None:
        active = (
            self._island_enabled
            and self.settings.get("game_mode") is True
            and d3d_fullscreen
        )
        if active and not self._game_mode_active:
            if (
                self.settings.get("wallpaper_paused") is not True
                and not self._game_mode_pause_pending
            ):
                self._game_mode_pause_pending = True
                self._game_worker.request({"t": "game_pause"})
        elif not active and self._game_mode_active:
            self._request_game_resume()
        self._game_mode_active = active
        show_strip = (
            active and self.settings.get("game_mode_strip") is True
        )
        if show_strip and self._screens:
            if self._game_strip is None:
                self._game_strip = GameStripWindow(self.theme_manager)
            self._game_strip.set_snapshot(self.hub.snapshot)
            placement = self._placement()
            scale = self.settings.get("island_scale") / ISLAND_PERCENT_SCALE
            size = (
                round(ISLAND_GAME_STRIP_SIZE[0] * scale),
                round(ISLAND_GAME_STRIP_SIZE[1] * scale),
            )
            self._game_strip.setFixedSize(*size)
            rect = compute_rect(
                placement, self._screens, size,
                scale=scale,
            )
            self._game_strip.setGeometry(
                rect.x, rect.y, rect.width, rect.height,
            )
            if not self._game_strip.isVisible():
                self._game_strip.show()
        elif self._game_strip is not None:
            self._game_strip.hide()
            self._game_strip.deleteLater()
            self._game_strip = None

    def _apply_capture_exclusion(self) -> None:
        blur_enabled = (
            self._island_enabled
            and self.isVisible()
            and self.settings.get("island_blur") == "auto"
            and self.theme_manager.theme.material in {"glass", "acrylic"}
            and capture_exclusion_supported()
        )
        enabled = (
            self.settings.get("island_hide_from_capture") is True
            or blur_enabled
        )
        if enabled == self._capture_exclusion_active:
            return True
        try:
            applied = self._capture_exclusion_setter(int(self.winId()), enabled)
        except (OSError, TypeError, ValueError):
            log.warning("Island capture exclusion could not be updated.")
            return False
        if not applied:
            log.warning("Island capture exclusion could not be updated.")
            return False
        self._capture_exclusion_active = enabled
        return True

    def _release_capture_exclusion(self) -> None:
        if not self._capture_exclusion_active:
            return
        try:
            applied = self._capture_exclusion_setter(int(self.winId()), False)
        except (OSError, TypeError, ValueError):
            log.warning("Island capture exclusion could not be updated.")
            return
        if not applied:
            log.warning("Island capture exclusion could not be updated.")
            return
        self._capture_exclusion_active = False

    def _request_backdrop_capture(self) -> None:
        theme = self.theme_manager.theme
        material = theme.material
        blur = self.settings.get("island_blur")
        allowed = should_capture_backdrop(
            material,
            blur,
            self._island_enabled and self.isVisible(),
            self.hub.snapshot.pad_active,
            self._fullscreen_for_backdrop,
        )
        if not allowed:
            self.backdrop_timer.stop()
            self._invalidate_backdrop()
            self.surface.set_backdrop(
                None,
                surface_mode(
                    material, blur, False,
                    self._backdrop_transparency_enabled,
                ),
            )
            self._apply_capture_exclusion()
            return
        if not capture_exclusion_supported():
            self.backdrop_timer.stop()
            self._invalidate_backdrop()
            self.surface.set_backdrop(None, "glass")
            return
        if not self._apply_capture_exclusion() or not self._capture_exclusion_active:
            self.surface.set_backdrop(None, "glass")
            if not self.backdrop_timer.isActive():
                self.backdrop_timer.start()
            return
        if self._backdrop_pending_generation is not None:
            self._backdrop_refresh_pending = True
            return
        application = QApplication.instance()
        screen = (
            application.screenAt(self.geometry().center())
            if application is not None else None
        )
        if screen is None and application is not None:
            screen = application.primaryScreen()
        if screen is None:
            self.surface.set_backdrop(None, "glass")
            return
        self._backdrop_generation += 1
        generation = self._backdrop_generation
        self._backdrop_request = (
            generation,
            screen,
            self.geometry(),
            material,
            theme,
            self.settings.get("island_smart_glass") is True,
        )
        self._backdrop_pending_generation = generation
        self.hub_worker.request({"t": "backdrop"})
        if not self.backdrop_timer.isActive():
            self.backdrop_timer.start()

    def _backdrop_job(self):
        request = self._backdrop_request
        if request is None:
            return None
        generation, screen, rect, material, theme, smart_glass = request
        transparency_enabled = bool(self._transparency_reader())
        if not transparency_enabled:
            return {
                "generation": generation,
                "transparency_enabled": False,
                "image": None,
            }
        pixels = self._backdrop_provider.capture(screen, rect)
        if pixels is None:
            return {
                "generation": generation,
                "transparency_enabled": True,
                "image": None,
            }
        image = blur_tint(
            pixels, material, theme, smart_glass=smart_glass,
        )
        return {
            "generation": generation,
            "transparency_enabled": True,
            "image": (image.width, image.height, image.tobytes()),
        }

    def _backdrop_result(self, response: object) -> None:
        if not isinstance(response, dict) or response.get("t") != "backdrop":
            return
        pending_generation = self._backdrop_pending_generation
        self._backdrop_pending_generation = None
        value = response.get("value")
        if response.get("ok") is True and value is None:
            if self._backdrop_refresh_pending:
                self._backdrop_refresh_pending = False
                self._request_backdrop_capture()
            return
        generation = (
            value.get("generation") if isinstance(value, dict) else None
        )
        if (
            response.get("ok") is not True
            or not isinstance(value, dict)
            or generation != pending_generation
        ):
            if not self._backdrop_error_logged:
                log.warning("Island backdrop capture failed; using Glass.")
                self._backdrop_error_logged = True
            self.surface.set_backdrop(None, "glass")
        elif generation == self._backdrop_generation:
            self._backdrop_error_logged = False
            self._backdrop_transparency_enabled = (
                value.get("transparency_enabled") is True
            )
            payload = value.get("image")
            image = None
            if (
                isinstance(payload, tuple)
                and len(payload) == 3
                and isinstance(payload[0], int)
                and isinstance(payload[1], int)
                and isinstance(payload[2], bytes)
            ):
                width, height, pixels = payload
                if width > 0 and height > 0 and len(pixels) == width * height * 3:
                    image = QImage(
                        pixels, width, height, width * 3,
                        QImage.Format.Format_RGB888,
                    ).copy()
            self.surface.set_backdrop(
                image,
                surface_mode(
                    self.theme_manager.theme.material,
                    self.settings.get("island_blur"),
                    image is not None,
                    self._backdrop_transparency_enabled,
                ),
            )
        if self._backdrop_refresh_pending:
            self._backdrop_refresh_pending = False
            self._request_backdrop_capture()

    def _invalidate_backdrop(self) -> None:
        self._backdrop_generation += 1
        self._backdrop_request = None
        self._backdrop_refresh_pending = False

    def _sync_hotzone(self, allowed: bool) -> None:
        mode = self.settings.get("island_visibility")
        allowed = bool(
            allowed
            and mode in {"auto_hide", "edge_reveal"}
            and self._screens
            and not self.machine.user_hidden
        )
        if not allowed:
            if self._hotzone is not None:
                self._hotzone.hide()
                self._hotzone.deleteLater()
                self._hotzone = None
            self._hotzone_reveal_timer.stop()
            self._hotzone_inside = False
            self._hotzone_hovered = False
            return
        if self._hotzone is None:
            self._hotzone = HotZone(self.theme_manager)
            self._hotzone.entered.connect(self._hotzone_entered)
            self._hotzone.left.connect(self._hotzone_left)
        placement = self._placement()
        screen = screen_for(placement.monitor, self._screens)
        geometry = self.geometry()
        scale = self.settings.get("island_scale") / ISLAND_PERCENT_SCALE
        length = round(
            (ISLAND_COMPACT_SIZE[0] + ISLAND_HOTZONE_EXTRA_DP) * scale
        )
        rect = hotzone_rect(
            placement.edge,
            Rect(
                geometry.x(), geometry.y(),
                geometry.width(), geometry.height(),
            ),
            screen.geometry,
            length,
            scale=scale,
        )
        self._hotzone.set_rect(rect)
        if not self._hotzone.isVisible():
            self._hotzone.show()

    def _hotzone_entered(self) -> None:
        self._hotzone_inside = True
        self._visibility_activity_at = time.monotonic()
        self._hotzone_reveal_timer.setInterval(self.machine.hover_delay_ms)
        self._hotzone_reveal_timer.start()

    def _reveal_from_hotzone(self) -> None:
        if not self._hotzone_inside:
            return
        self._hotzone_hovered = True
        if self.machine.state is IslandState.HIDDEN:
            self.machine._state_before_hidden = self.machine._collapsed_state()
        self._check_conditions()

    def _hotzone_left(self) -> None:
        self._hotzone_inside = False
        self._hotzone_reveal_timer.stop()
        if not self._hotzone_hovered:
            return
        QTimer.singleShot(
            max(ISLAND_CLOSE_DELAY_MS, self.machine.close_delay_ms),
            self._close_hotzone_reveal,
        )

    def _close_hotzone_reveal(self) -> None:
        if self._hotzone_inside:
            return
        self._hotzone_hovered = False
        self._check_conditions()

    def _bars_allowed(self) -> bool:
        return bool(
            self._island_enabled
            and self.isVisible()
            and not self.machine.bar_suppressed
            and not self.machine.fullscreen
            and not self.machine.pad_active
        )

    def _volume_changed(self, value: int, muted: bool) -> None:
        self.controls_module.set_volume(value, muted)
        self._show_bar("volume", value, muted)

    def _brightness_sample(self, value) -> None:
        if value is None:
            self.brightness_available = False
            self._last_brightness = None
            self.controls_module.set_brightness(None)
            return
        self.brightness_available = True
        previous = self._last_brightness
        self._last_brightness = int(value)
        self.controls_module.set_brightness(int(value))
        if previous is None or previous == int(value):
            return
        if (
            self.settings.get("island_bar_brightness") is True
            and self._bars_allowed()
        ):
            self._show_bar("brightness", int(value), False)

    def _show_bar(self, kind: str, value: int, muted: bool = False) -> None:
        if not self._bars_allowed():
            return
        if kind == "volume" and self.settings.get("island_bar_volume") is not True:
            return
        if kind == "brightness":
            if (
                not self.brightness_available
                or self.settings.get("island_bar_brightness") is not True
            ):
                return
        self.controller.request_bar_peek(kind, value, muted=muted)

    def _update_snapshot(self, snapshot) -> None:
        previous = self._last_snapshot
        self._last_snapshot = snapshot
        self.view.update_snapshot(snapshot)
        self.theme_manager.set_pad_active(snapshot.pad_active)
        if self._dynamic_source == "album":
            self._apply_dynamic_accent(snapshot.media.accent or None)
        if self._game_strip is not None:
            self._game_strip.set_snapshot(snapshot)
        self.controls_module.set_volume(
            snapshot.media.volume,
            self.hub.volume[1] if self.hub.volume is not None else False,
        )
        self.controller.set_conditions(
            pad_active=snapshot.pad_active,
            fullscreen=self.machine.fullscreen,
        )
        if previous.pad_active != snapshot.pad_active:
            self._request_backdrop_capture()
        if previous.pairing_open and not snapshot.pairing_open:
            self.controller.end_peek("phone")
        for module in self.view.modules.values():
            peek_request = getattr(module, "peek_request", None)
            request = (
                peek_request(previous, snapshot)
                if callable(peek_request)
                else None
            )
            if request is not None:
                self.controller.request_peek(
                    request.module,
                    request.priority,
                    request.duration_ms,
                )

    def _refresh_glance(self) -> None:
        self.view.refresh_glance()

    def _apps_result(self, response: object) -> None:
        if not isinstance(response, dict) or response.get("t") != "apps":
            return
        if response.get("ok") is not True:
            self.apps_module.show_error(text("island_apps_load_failed"))
            return
        self.apps_module.set_targets(response.get("value"))

    def _module_result(self, response: object) -> None:
        if not isinstance(response, dict):
            return
        if response.get("t") == "apps":
            self._apps_result(response)

    def _ensure_module_worker(self) -> IpcWorker:
        if self.module_worker is None:
            client = IpcClient(token_path=server_config.STUDIO_TOKEN_PATH)
            loader = self._apps_loader or Launcher().start_menu_shortcuts
            self.module_worker = IpcWorker(
                client,
                jobs={"apps": loader},
            )
            self.module_worker.result.connect(self._module_result)
        return self.module_worker

    def _load_apps(self) -> None:
        if not self.apps_module.targets:
            self._ensure_module_worker().request({"t": "apps"})

    def _start_clipboard_listener(self) -> None:
        if self._clipboard_listener is not None:
            return
        factory = self._clipboard_listener_factory or ClipboardListener
        try:
            listener = factory(self._clipboard_text_event)
            started = listener.start()
        except Exception:
            return
        if started is False:
            return
        self._clipboard_listener = listener

    def _stop_clipboard_listener(self) -> None:
        listener = self._clipboard_listener
        self._clipboard_listener = None
        if listener is not None:
            try:
                listener.stop()
            except Exception:
                pass

    def _clipboard_text_event(self, value: str) -> None:
        try:
            self.clipboard_text.emit(str(value))
        except Exception:
            pass

    def _clipboard_text_received(self, value: str) -> None:
        if self.clipboard_module.enabled:
            self.clipboard_module.add_text(value)

    def _set_clipboard_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        self.settings.set("island_clipboard_enabled", enabled)
        self.settings.save()
        self.clipboard_module.set_enabled(enabled)
        if enabled:
            self._start_clipboard_listener()
        else:
            self._stop_clipboard_listener()

    def _refresh_shelf(self) -> None:
        self._ensure_shelf_worker().refresh()

    def _ensure_shelf_worker(self) -> ShelfWorker:
        if self.shelf_worker is None:
            factory = self._shelf_worker_factory or ShelfWorker
            self.shelf_worker = factory(server_config.ISLAND_SHELF_PATH)
            self.shelf_worker.result.connect(self._shelf_result)
        return self.shelf_worker

    def _add_shelf_path(self, path: str) -> None:
        self._ensure_shelf_worker().add(path)

    def _remove_shelf_path(self, path: str) -> None:
        self._ensure_shelf_worker().remove(path)

    def _shelf_drop_files(self, paths: list) -> None:
        for path in paths:
            if isinstance(path, str) and path:
                self._add_shelf_path(path)

    def _expand_module(self, module: str) -> None:
        if module not in self.machine.modules:
            return
        previous = self.machine.state
        self.machine.open()
        self.machine.select_tab(module)
        self.controller.apply_transition(previous)

    def _shelf_result(self, kind: str, payload: object) -> None:
        if kind == "items":
            self.shelf_module.set_metadata(payload)
        elif kind == "paths":
            self.shelf_module.set_paths(payload)
        elif kind == "error":
            self.shelf_module.show_error(str(payload))

    def _save_module_setting(self, key: str, value: object) -> None:
        allowed = {
            "island_style", "island_scale", "ui_reduce_motion",
            "island_clipboard_enabled",
        }
        if key not in allowed:
            return
        self.settings.set(key, value)
        self.settings.save()
        if key == "island_clipboard_enabled":
            self._set_clipboard_enabled(value is True)
            return
        self._settings_changed(dict(self.settings.data))

    def _hide_for_hour(self) -> None:
        self._temporary_hide_timer.start()
        self._sync_hotzone(False)
        self.controller.set_conditions(
            pad_active=self.hub.snapshot.pad_active,
            fullscreen=self.machine.fullscreen,
            hidden_by_user=True,
        )

    def _restore_after_hide(self) -> None:
        self.controller.set_conditions(
            pad_active=self.hub.snapshot.pad_active,
            fullscreen=self.machine.fullscreen,
            hidden_by_user=False,
        )
        self._check_conditions()

    def _timer_finished(self, _label: str) -> None:
        self.controller.request_peek(
            "timers",
            ISLAND_TIMER_PEEK_PRIORITY,
            ISLAND_TIMER_PEEK_MS,
        )

    def _check_conditions(self) -> None:
        if not self._island_enabled:
            self._sync_hotzone(False)
            self._sync_game_mode(False)
            return
        mode = self.settings.get("island_visibility")
        if not isinstance(mode, str):
            mode = "always"
        hide_apps = self.settings.get("island_hide_apps")
        app_rule = False
        if isinstance(hide_apps, list) and hide_apps:
            now = time.monotonic()
            if (
                now - self._foreground_checked_at
                >= ISLAND_VISIBILITY_POLL_MS / 1000
            ):
                self._foreground_checked_at = now
                try:
                    self._foreground_app_rule = executable_matches(
                        self._foreground_reader(), hide_apps,
                    )
                except (OSError, ValueError):
                    self._foreground_app_rule = False
            app_rule = self._foreground_app_rule
        else:
            self._foreground_checked_at = 0.0
            self._foreground_app_rule = False
        previous_backdrop_fullscreen = self._fullscreen_for_backdrop
        d3d_fullscreen = is_fullscreen()
        self._fullscreen_for_backdrop = d3d_fullscreen
        fullscreen = (
            d3d_fullscreen
            if self.settings.get("island_hide_fullscreen") is True
            else False
        )
        self._sync_game_mode(d3d_fullscreen)
        pairing = self.hub.snapshot.pairing_open
        peek_active = (
            self.machine.state is IslandState.PEEK
            or self.machine.state is IslandState.EXPANDED
            or pairing
        )
        pointer_away = (
            not self._hotzone_hovered
            and not self.geometry().contains(QCursor.pos())
        )
        autohide_s = self.settings.get("island_autohide_s")
        if isinstance(autohide_s, bool) or not isinstance(autohide_s, int):
            autohide_s = ISLAND_AUTOHIDE_DEFAULT_S
        decision = VisibilityPolicy.evaluate(VisibilityInputs(
            mode=mode,
            enabled=self._island_enabled,
            fullscreen=fullscreen,
            app_rule=app_rule,
            user_hidden=self.machine.user_hidden,
            idle_expired=(
                mode == "auto_hide"
                and pointer_away
                and time.monotonic() - self._visibility_activity_at
                >= max(1, autohide_s)
            ),
            pointer_in_hotzone=self._hotzone_hovered,
            peek_active=peek_active,
            module_priority=(
                ISLAND_SYSTEM_PRIORITY + 1
                if self.view.has_active_module_priority(ISLAND_SYSTEM_PRIORITY)
                else 0
            ),
            pairing_open=pairing,
        ))
        self._sync_hotzone(
            mode in {"auto_hide", "edge_reveal"}
            and not fullscreen
            and not app_rule,
        )
        mode_hidden = HiddenReason.MODE in decision.reasons
        self.controller.set_conditions(
            pad_active=self.hub.snapshot.pad_active,
            fullscreen=fullscreen,
            hidden_by_rule=app_rule,
            hidden_by_user=self.machine.user_hidden,
            hidden_by_mode=mode_hidden,
            suppress_peeks=mode == "edge_reveal",
        )
        if previous_backdrop_fullscreen != d3d_fullscreen:
            self._request_backdrop_capture()

    def _settings_changed(self, values: object) -> None:
        if not isinstance(values, dict):
            return
        previous_state = self.machine.state
        previous_scale = self.settings.get("island_scale")
        previous_look = self._look_signature()
        previous_style = self._style_spec().id
        previous_shape = self.settings.get("island_shape")
        previous_placement = self._placement_signature()
        self.settings.data = dict(values)
        placement_changed = previous_placement != self._placement_signature()
        if placement_changed:
            self._runtime_placement = None
        self._island_enabled = self.settings.get("island_enabled") is True
        self.settings_module.sync_settings(self.settings)
        clipboard_enabled = (
            self.settings.get("island_clipboard_enabled") is True
        )
        self.clipboard_module.set_enabled(clipboard_enabled)
        if clipboard_enabled:
            self._start_clipboard_listener()
        else:
            self._stop_clipboard_listener()
        self.machine.configure(
            idle_style=self.settings.get("island_idle_style"),
            modules=self.settings.get("island_modules"),
            open_on=self.settings.get("island_open_on"),
            hover_delay_ms=self.settings.get("island_hover_delay_ms"),
            close_delay_ms=self.settings.get("island_close_delay_ms"),
        )
        if self._look_signature() != previous_look:
            overrides = Overrides(
                accent=self.settings.get("look_accent"),
                material=self.settings.get("look_material"),
                roundness=self.settings.get("look_roundness"),
            )
            look_id = self.settings.get("look_id")
            result = self.theme_manager.apply(
                look_id if isinstance(look_id, str) else "midnight",
                overrides,
            )
            if result.rejected:
                self.theme_manager.apply("midnight")
        reduce_motion = self.settings.get("ui_reduce_motion")
        system_animations_enabled = (
            show_animations_enabled()
            if reduce_motion == "system"
            else True
        )
        self.controller.set_reduced_motion(
            reduce_motion, system_animations_enabled,
        )
        self.theme_manager.set_reduced_motion(
            reduce_motion == "on"
            or (reduce_motion == "system" and not system_animations_enabled)
        )
        self._sync_dynamic_source()
        spec = self._style_spec()
        if spec.id != previous_style or self.settings.get("island_shape") != previous_shape:
            self.surface.set_style(spec.id)
            self.view.set_style(spec.id)
        self.view.set_state(
            self.machine.state,
            active_module=self.machine.active_module,
            peek_module=self.machine.peek_module,
            enabled_modules=self.machine.modules,
            peek_kind=self.machine.peek_kind,
            bar_kind=self.machine.bar_kind,
            bar_value=self.machine.bar_value,
            bar_muted=self.machine.bar_muted,
            style_id=spec.id,
        )
        self.view.set_tab_icons(
            self.settings.get("island_tab_icons") == "icons",
        )
        self.view.set_priority_mode(
            self.settings.get("island_priority_mode"),
        )
        self.view.set_privacy_dots_enabled(
            self.settings.get("island_privacy_dots") is True,
        )
        self._apply_capture_exclusion()
        if not self._island_enabled:
            self.controller.stop()
            self.hub.hide()
            self.condition_timer.stop()
            self.hide()
            return
        if placement_changed:
            self._check_placement_recovery()
        self._check_conditions()
        if self.machine.fullscreen:
            if not self.condition_timer.isActive():
                self.condition_timer.start()
        elif not self.isVisible():
            self.show()
        if (
            previous_scale != self.settings.get("island_scale")
            or spec.id != previous_style
            or self.settings.get("island_shape") != previous_shape
            or placement_changed
        ):
            self.controller.refresh()
            self._request_coexist_scan()
        elif previous_state is not self.machine.state:
            self.controller.apply_transition(previous_state)
        self._request_backdrop_capture()

    def _look_signature(self) -> tuple[object, ...]:
        return (
            self.settings.get("look_id"),
            self.settings.get("look_accent"),
            self.settings.get("look_material"),
            self.settings.get("look_roundness"),
        )

    def _corner_radius(self, state: IslandState) -> float:
        spec = self._style_spec()
        theme = self.theme_manager.theme
        return style_radius(
            spec,
            state.value,
            self.width(),
            self.height(),
            scale=self.settings.get("island_scale"),
            theme_island_radius=theme.shape.island,
            theme_large_radius=theme.shape.large,
            theme_medium_radius=theme.shape.medium,
            shape_override=self.settings.get("island_shape") if isinstance(self.settings.get("island_shape"), str) else "auto",
        )

    def _sync_position(self) -> None:
        if not self._screens:
            return
        self._check_placement_recovery()
        target = self.controller._target_rect(self.machine.state)
        self.controller._set_geometry(
            target, self.controller._target_radius(self.machine.state, target),
        )

    def _placement_signature(self) -> tuple[object, ...]:
        return tuple(self.settings.get(key) for key in (
            "island_edge", "island_align", "island_offset_dp",
            "island_offset_along_dp", "island_monitor", "island_locked",
            "island_shape", "island_size_preset",
        ))

    def _shape_override(self) -> str:
        value = self.settings.get("island_shape")
        return value if isinstance(value, str) else "auto"

    def _placement_shape(self, spec=None) -> str:
        shape = shape_for(spec or self._style_spec(), self._shape_override())
        return shape if shape in {"auto", "pill", "rounded", "notch"} else "auto"

    def _placement(self) -> Placement:
        if self._runtime_placement is not None:
            return self._runtime_placement
        spec = self._style_spec()
        monitor = self.settings.get("island_monitor")
        if not isinstance(monitor, (str, dict)):
            monitor = "primary"
        if isinstance(monitor, dict) and self._screens and not any(
            screen.identity == monitor for screen in self._screens
        ):
            if not self._missing_monitor_logged:
                log.warning(
                    "Island monitor is unavailable; using the primary screen for this run."
                )
                self._missing_monitor_logged = True
            monitor = "primary"
        offset_dp = self.settings.get("island_offset_dp")
        if isinstance(offset_dp, bool) or not isinstance(offset_dp, int):
            offset_dp = ISLAND_OFFSET_DP
        along_dp = self.settings.get("island_offset_along_dp")
        if isinstance(along_dp, bool) or not isinstance(along_dp, int):
            along_dp = 0
        edge = self.settings.get("island_edge")
        align = self.settings.get("island_align")
        return Placement(
            monitor=monitor,
            edge=edge if isinstance(edge, str) else "top",
            align=align if isinstance(align, str) else "center",
            offset_dp=offset_dp,
            along_dp=along_dp,
            shape=self._placement_shape(spec),
            size_preset=(
                self.settings.get("island_size_preset")
                if isinstance(self.settings.get("island_size_preset"), str)
                else "medium"
            ),
        )

    def _sync_shape(self) -> None:
        self.surface.set_shape(
            self._shape_override(), self._placement().edge,
        )

    def _check_placement_recovery(self) -> None:
        if self.safe_mode or not self._screens:
            return
        placement = self._placement()
        target = self.controller._target_rect(self.machine.state)
        try:
            raw = compute_rect(
                placement,
                self._screens,
                (target.width(), target.height()),
                scale=self.settings.get("island_scale") / ISLAND_PERCENT_SCALE,
                clamp=False,
            )
        except (TypeError, ValueError):
            return
        if visible_fraction(raw, self._screens) >= 0.95:
            return
        spec = self._style_spec()
        self._runtime_placement = Placement(
            monitor="primary",
            edge="top",
            align="center",
            offset_dp=ISLAND_OFFSET_DP,
            along_dp=0,
            shape=placement.shape,
            size_preset=placement.size_preset,
        )
        self._placement_recovery_pending = True

    def _screens_changed(self) -> None:
        application = QApplication.instance()
        self._screens = (
            screen_descriptors(application) if application is not None else []
        )
        if not self._screens:
            return
        self._runtime_placement = None
        monitor = self.settings.get("island_monitor")
        if (
            isinstance(monitor, dict)
            and not any(screen.identity == monitor for screen in self._screens)
            and not self._missing_monitor_logged
        ):
            log.warning(
                "Island monitor is unavailable; using the primary screen for this run."
            )
            self._missing_monitor_logged = True
        self._check_placement_recovery()
        self.controller.refresh()
        self._request_coexist_scan()
        if self._placement_recovery_pending and self.isVisible():
            QTimer.singleShot(0, self._show_placement_recovery)

    def _show_placement_recovery(self) -> None:
        if not self._placement_recovery_pending:
            return
        self._placement_recovery_pending = False
        module = self.machine.active_module
        self.view.set_glance(
            module,
            text("island_placement_recovered"),
            self.view.glance_icon.text(),
        )
        self.controller.request_peek(
            module, 100, ISLAND_PHONE_PEEK_DURATION_MS,
        )

    def eventFilter(self, watched, event) -> bool:
        if watched in self._visibility_targets and event.type() in {
            QEvent.Type.Enter,
            QEvent.Type.MouseMove,
            QEvent.Type.MouseButtonPress,
        }:
            self._visibility_activity_at = time.monotonic()
        if (
            watched not in self._drag_targets
            or self.settings.get("island_locked") is not False
        ):
            return super().eventFilter(watched, event)
        if event.type() == QEvent.Type.MouseButtonPress:
            if event.button() == Qt.MouseButton.LeftButton:
                self._drag_origin = event.globalPosition().toPoint()
                self._drag_geometry = self.geometry()
                self._dragging = False
            return False
        if event.type() == QEvent.Type.MouseMove and self._drag_origin is not None:
            if event.buttons() & Qt.MouseButton.LeftButton:
                current = event.globalPosition().toPoint()
                delta = current - self._drag_origin
                if not self._dragging and (
                    delta.x() ** 2 + delta.y() ** 2
                    < ISLAND_POSITION_DRAG_THRESHOLD_PX ** 2
                ):
                    return False
                self._dragging = True
                self.setGeometry(self._drag_geometry.translated(delta))
                return True
        if event.type() == QEvent.Type.MouseButtonRelease:
            if self._drag_origin is not None:
                if self._dragging:
                    self._finish_drag()
                self._drag_origin = None
                self._drag_geometry = None
                was_dragging = self._dragging
                self._dragging = False
                return was_dragging
        return super().eventFilter(watched, event)

    def _finish_drag(self) -> None:
        if not self._screens or self._drag_geometry is None:
            return
        geometry = self.geometry()
        current = Rect(
            geometry.x(), geometry.y(), geometry.width(), geometry.height(),
        )
        placement = snap_placement(
            current,
            self._screens,
            self._placement(),
            size=(current.width, current.height),
            scale=self.settings.get("island_scale") / ISLAND_PERCENT_SCALE,
            threshold_dp=ISLAND_POSITION_SNAP_DP,
        )
        saved = self.settings.update_atomically({
            "island_monitor": placement.monitor,
            "island_edge": placement.edge,
            "island_align": placement.align,
            "island_offset_dp": placement.offset_dp,
            "island_offset_along_dp": placement.along_dp,
        })
        self.settings.data = saved
        self._runtime_placement = None
        self.controller.refresh()

    def _open_phone_page(self) -> None:
        self._open_studio_page("phone")

    def _open_studio_page(self, page: str = "island") -> None:
        argv = (
            [sys.executable, "--studio", "--page", page]
            if getattr(sys, "frozen", False)
            else [
                sys.executable,
                "-m",
                "padstudio",
                "--studio",
                "--page",
                page,
            ]
        )
        self.launch_worker.start(argv)

    def _open_studio_background(self) -> None:
        argv = (
            [sys.executable, "--studio", "--background"]
            if getattr(sys, "frozen", False)
            else [
                sys.executable,
                "-m",
                "padstudio",
                "--studio",
                "--background",
            ]
        )
        self.launch_worker.start(argv)

    def _show_launch_error(self, message: str) -> None:
        self.phone_module.status.setText(
            text("island_studio_launch_failed").format(message=message)
        )
        self.apps_module.show_error(message)
        self.shelf_module.show_error(message)

    def _theme_manager(self) -> ThemeManager:
        manager = ThemeManager.instance()
        if manager is not None:
            return manager
        package_root = Path(__file__).resolve().parents[2]
        manager = ThemeManager(
            LookLibrary(
                package_root / "data" / "looks",
                server_config.DATA_DIR / "looks",
            )
        )
        application = QApplication.instance()
        if application is not None:
            manager.attach(application)
        overrides = Overrides(
            accent=self.settings.get("look_accent"),
            material=self.settings.get("look_material"),
            roundness=self.settings.get("look_roundness"),
        )
        look_id = self.settings.get("look_id")
        result = manager.apply(
            look_id if isinstance(look_id, str) else "midnight",
            overrides,
        )
        if result.rejected:
            manager.apply("midnight")
        return manager

    def closeEvent(self, event) -> None:
        self._request_game_resume()
        self._release_capture_exclusion()
        if self._game_strip is not None:
            self._game_strip.close()
            self._game_strip = None
        self.controller.stop()
        self.settings_watcher.stop()
        if self.screen_watcher is not None:
            self.screen_watcher.stop()
        self.condition_timer.stop()
        self.coexist_timer.stop()
        self.wallpaper_timer.stop()
        self._temporary_hide_timer.stop()
        self.backdrop_timer.stop()
        self.backdrop_settle_timer.stop()
        self._invalidate_backdrop()
        self._stop_volume_listener()
        self._stop_clipboard_listener()
        for module in self.view.modules.values():
            stop = getattr(module, "stop", None)
            if callable(stop):
                stop()
        self.hub.hide()
        if self.hub.snapshot.pairing_open:
            self.hub_worker.request({"t": "pair_close"})
        self.hub_worker.stop()
        self._coexist_worker.stop()
        self._game_worker.stop()
        self.action_worker.stop()
        if self.module_worker is not None:
            self.module_worker.stop()
        if self.shelf_worker is not None:
            self.shelf_worker.stop()
        self.launch_worker.stop()
        super().closeEvent(event)
