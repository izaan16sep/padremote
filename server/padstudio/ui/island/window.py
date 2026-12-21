from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from ...core.launcher import Launcher
from ...core.settings import SettingsStore
from ...core.theme.library import LookLibrary
from ...core.theme.model import Overrides
from ...ipc import IpcClient
from ...ui.metrics import (
    ISLAND_TEMPORARY_HIDE_MS,
    ISLAND_TIMER_PEEK_MS,
    ISLAND_TIMER_PEEK_PRIORITY,
    ISLAND_MILLISECONDS_PER_SECOND,
    ISLAND_OFFSET_DP,
    ISLAND_HORIZONTAL_OFFSET_DP,
    ISLAND_PERCENT_SCALE,
)
from ...ui.services.hub import Hub, parse_brightness
from ...ui.services.ipc_worker import IpcWorker, NO_CHANGE
from ...ui.strings import text
from ...ui.theme_manager import ThemeManager
from ...winapi.animations import show_animations_enabled
from ...winapi.brightness import read_brightness
from ...winapi.clipboard import ClipboardListener
from ...winapi.fullscreen import is_fullscreen
from ...winapi.windowstyle import apply_island_window_style
from padserver import config as server_config

from .bars import NativeVolumeSource
from .controller import IslandController
from .geometry import island_size
from .launcher import LaunchWorker
from .modules import (
    AppsModule,
    ClipboardModule,
    ControlsModule,
    HomeModule,
    NowModule,
    PhoneModule,
    SettingsModule,
    ShelfModule,
    SystemModule,
    TimersModule,
)
from .settings_watcher import SettingsWatcher
from .shelf_worker import ShelfWorker
from .state import IslandState, IslandStateMachine
from .styles import style_for, style_radius
from .surface import IslandSurface
from .view import IslandView


_UNSET = object()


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
    ) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.settings = settings or SettingsStore(server_config.SETTINGS_PATH)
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
            },
        )
        primed = self.hub_worker.prime(("brightness", "volume"))
        self.action_worker = IpcWorker(client)
        self.hub = Hub(self.hub_worker, initial_volume=primed.get("volume"))
        self.phone_module = PhoneModule()
        self.now_module = NowModule(self.action_worker)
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
            },
        )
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
        (style_applier or apply_island_window_style)(self)

        reduce_motion = self.settings.get("ui_reduce_motion")
        self.controller = IslandController(
            self,
            system_animations_enabled=(
                show_animations_enabled()
                if reduce_motion == "system"
                else True
            ),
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
        self.view.update_snapshot(self.hub.snapshot)
        self.controls_module.set_volume(
            self.hub.snapshot.media.volume,
            self.hub.volume[1] if self.hub.volume is not None else False,
        )
        self.controls_module.set_brightness(self._last_brightness)

        self._island_enabled = self.settings.get("island_enabled") is True
        self.settings_watcher = SettingsWatcher(self.settings.path)
        self.settings_watcher.changed.connect(self._settings_changed)
        self.condition_timer = QTimer(self)
        self.condition_timer.setInterval(2 * ISLAND_MILLISECONDS_PER_SECOND)
        self.condition_timer.timeout.connect(self._check_conditions)
        self._temporary_hide_timer = QTimer(self)
        self._temporary_hide_timer.setSingleShot(True)
        self._temporary_hide_timer.setInterval(ISLAND_TEMPORARY_HIDE_MS)
        self._temporary_hide_timer.timeout.connect(self._restore_after_hide)
        # Prime the event listener during construction (like the hub worker
        # jobs) so its one-time COM endpoint setup does not overlap the
        # collapsed Island's idle-CPU measurement window (R48).
        self._start_volume_listener()
        if self.clipboard_module.enabled:
            self._start_clipboard_listener()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._island_enabled:
            self._check_conditions()
            if self.isVisible():
                self._start_volume_listener()
                self.hub.show()
                if not self.condition_timer.isActive():
                    self.condition_timer.start()

    def hideEvent(self, event) -> None:
        self.hub.hide()
        if not self.machine.fullscreen:
            self.condition_timer.stop()
        super().hideEvent(event)

    def _style_spec(self):
        return style_for(self.settings.get("island_style"))

    def _theme_changed(self, _theme) -> None:
        self.controller.refresh()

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
        self.controls_module.set_volume(
            snapshot.media.volume,
            self.hub.volume[1] if self.hub.volume is not None else False,
        )
        self.controller.set_conditions(
            pad_active=snapshot.pad_active,
            fullscreen=self.machine.fullscreen,
        )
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

    def _timer_finished(self, _label: str) -> None:
        self.controller.request_peek(
            "timers",
            ISLAND_TIMER_PEEK_PRIORITY,
            ISLAND_TIMER_PEEK_MS,
        )

    def _check_conditions(self) -> None:
        if not self._island_enabled:
            return
        self.controller.set_conditions(
            pad_active=self.hub.snapshot.pad_active,
            fullscreen=(
                is_fullscreen()
                if self.settings.get("island_hide_fullscreen") is True
                else False
            ),
            hidden_by_rule=False,
        )

    def _settings_changed(self, values: object) -> None:
        if not isinstance(values, dict):
            return
        previous_state = self.machine.state
        previous_scale = self.settings.get("island_scale")
        previous_look = self._look_signature()
        previous_style = self._style_spec().id
        previous_shape = self.settings.get("island_shape")
        self.settings.data = dict(values)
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
        self.controller.set_reduced_motion(
            reduce_motion,
            show_animations_enabled() if reduce_motion == "system" else True,
        )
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
        if not self._island_enabled:
            self.controller.stop()
            self.hub.hide()
            self.condition_timer.stop()
            self.hide()
            return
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
        ):
            self.controller.refresh()
        elif previous_state is not self.machine.state:
            self.controller.apply_transition(previous_state)
        self._sync_position()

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
            shape_override=self.settings.get("island_shape") if isinstance(self.settings.get("island_shape"), str) else "auto",
        )

    def _sync_position(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        bounds = screen.availableGeometry()
        scale = self.settings.get("island_scale")
        offset_dp = self.settings.get("island_offset_dp")
        if isinstance(offset_dp, bool) or not isinstance(offset_dp, int):
            offset_dp = ISLAND_OFFSET_DP
        if self._style_spec().joined_edge:
            offset_dp = 0
        offset = round(
            max(0, offset_dp) * scale / ISLAND_PERCENT_SCALE
        )
        horizontal_offset_dp = self.settings.get("island_horizontal_offset_dp")
        if isinstance(horizontal_offset_dp, bool) or not isinstance(horizontal_offset_dp, int):
            horizontal_offset_dp = ISLAND_HORIZONTAL_OFFSET_DP
        horizontal_offset_dp = max(-400, min(400, horizontal_offset_dp))
        horizontal = round(
            horizontal_offset_dp * scale / ISLAND_PERCENT_SCALE
        )
        x = bounds.center().x() - self.width() // 2 + horizontal
        x = max(bounds.left(), min(x, bounds.right() - self.width() + 1))
        y = max(
            bounds.top(),
            min(bounds.top() + offset, bounds.bottom() - self.height() + 1),
        )
        self.move(x, y)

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
        self.controller.stop()
        self.settings_watcher.stop()
        self.condition_timer.stop()
        self._temporary_hide_timer.stop()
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
        self.action_worker.stop()
        if self.module_worker is not None:
            self.module_worker.stop()
        if self.shelf_worker is not None:
            self.shelf_worker.stop()
        self.launch_worker.stop()
        super().closeEvent(event)
