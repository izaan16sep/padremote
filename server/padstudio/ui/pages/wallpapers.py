from __future__ import annotations

import threading
import time

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication, QColorDialog, QFileDialog, QFrame,
    QLabel, QScrollArea, QVBoxLayout, QWidget,
)

from ...core.tool_manager import ToolManager
from ...core.tool_rules import collect_tool_status
from ...winapi.monitors import screen_descriptors
from ...winapi.prefs import transparency_effects_enabled
from ..focus import set_visual_tab_order
from ..metrics import MS_PER_SECOND, PAGE_GAP
from ..strings import text
from ..shell.pages import Page
from .wallpapers_layout import WallpapersLayoutMixin


class _WallpaperBridge(QObject):
    probe_ready = Signal(object)
    control_done = Signal(str, bool, str)


def default_engine_probe(tool_manager) -> dict:
    manager = tool_manager or ToolManager()
    result = collect_tool_status(["wallpaper_engine"], manager).get(
        "wallpaper_engine", {},
    )
    return {
        "installed": bool(result.get("installed")),
        "running": bool(result.get("running")),
        "error": result.get("error") or "",
    }


class WallpapersPage(WallpapersLayoutMixin, Page):
    """M38 Wallpapers page: library grid, monitor/fit/slideshow, live and Windows cards."""

    def __init__(
        self, settings, theme_manager, *,
        native_settings, wallpaper_library, wallpaper_adapter=None,
        tool_manager=None, native_ready: bool = True, initial_error: str = "",
        slideshow_timer: QTimer | None = None,
        on_apply_native=None, on_restore_native=None,
        on_choose_wallpaper=None, on_choose_accent=None, on_display_mode=None,
        on_slideshow_enabled=None,
        engine_probe=None, screens_provider=None, transparency_reader=None,
        start_worker: bool = True, parent=None,
    ) -> None:
        super().__init__("wallpapers", parent)
        self.settings = settings
        self.theme_manager = theme_manager
        self.native_settings = native_settings
        self.wallpaper_library = wallpaper_library
        self.wallpaper_adapter = wallpaper_adapter
        self.tool_manager = tool_manager
        self.native_settings_ready = native_ready
        self._engine_probe = engine_probe
        self._screens_provider = screens_provider
        self._transparency_reader = transparency_reader or transparency_effects_enabled
        self._on_apply_native = on_apply_native
        self._on_restore_native = on_restore_native
        self._on_choose_wallpaper = on_choose_wallpaper
        self._on_choose_accent = on_choose_accent
        self._on_display_mode = on_display_mode
        self._on_slideshow_enabled = on_slideshow_enabled
        self.native_setting_controls: list = []
        self.native_recovery_error = initial_error
        self._control_in_flight = False
        self._probe_in_flight = False
        self._show_probed = False
        self._hidden = False
        self.screens: list = []
        self.engine_state: dict = {"installed": False, "running": False, "error": ""}

        self.layout().setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setAccessibleName(text("wallpapers_title"))
        self.content = QWidget()
        self.content.setProperty("role", "background")
        body = QVBoxLayout(self.content)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(PAGE_GAP)

        body.addWidget(self._build_library_card(start_worker))
        body.addWidget(self._build_live_card())
        body.addWidget(self._build_appearance_card())

        self.status_label = QLabel(self.content)
        self.status_label.setWordWrap(True)
        self.status_label.setProperty("role", "muted")
        self.native_status = self.status_label
        initial_text = (
            text("wallpapers_native_backup_note") if native_ready
            else text("wallpapers_native_recovery_error").format(error=initial_error)
        )
        self.status_label.setText(initial_text)
        self.status_label.setAccessibleName(initial_text)
        body.addWidget(self.status_label)
        scroll.setWidget(self.content)
        self.layout().addWidget(scroll)

        self.slideshow_timer = slideshow_timer or QTimer(self)
        if slideshow_timer is None:
            self.slideshow_timer.timeout.connect(self._slideshow_next_local)
        self.slideshow_enabled.toggled.connect(self._toggle_slideshow)
        self.slideshow_interval.valueChanged.connect(self._save_interval)
        if self.settings.get("slideshow_enabled") is True and on_slideshow_enabled is None:
            self._apply_slideshow_enabled(True)

        self._bridge = _WallpaperBridge(self)
        self._bridge.probe_ready.connect(self._apply_probe)
        self._bridge.control_done.connect(self._finish_wallpaper_control)
        self.refresh_monitors()
        QTimer.singleShot(0, self._sync_tab_order)

    def reload_library(self) -> None:
        items = list(self.wallpaper_library.list())
        self.thumb_grid.set_items(items)
        self.thumb_grid.set_current(self.settings.get("wallpaper_current_id") or "")
        self.library_hint.setText("" if items else text("wallpapers_library_empty"))
        self.library_hint.setVisible(bool(not items))
        self.library_hint.setAccessibleName(self.library_hint.text())

    def refresh_monitors(self) -> None:
        app = QApplication.instance()
        if self._screens_provider is not None:
            screens = list(self._screens_provider())
        elif app is not None:
            screens = screen_descriptors(app)
        else:
            screens = []
        self.screens = list(screens)
        self.screen_map.set_screens(self.screens)

    def on_show(self) -> None:
        self._hidden = False
        self._ensure_probe_on_show()

    def on_hide(self) -> None:
        self._show_probed = False
        self._hidden = True

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._hidden = False
        self._ensure_probe_on_show()
        QTimer.singleShot(0, self._sync_tab_order)

    def hideEvent(self, event) -> None:
        self._show_probed = False
        self._hidden = True
        super().hideEvent(event)

    def _ensure_probe_on_show(self) -> None:
        if self._show_probed:
            return
        self.refresh_engine_status()

    def _sync_tab_order(self) -> None:
        if self.isVisible():
            self.content.layout().activate()
            set_visual_tab_order(self)

    def refresh_engine_status(self) -> None:
        self._show_probed = True
        if self._probe_in_flight:
            return
        self._probe_in_flight = True

        def work() -> None:
            try:
                probe = (
                    self._engine_probe() if self._engine_probe is not None
                    else default_engine_probe(self.tool_manager)
                )
            except Exception as exc:
                probe = {"installed": False, "running": False, "error": str(exc)}
            try:
                transparency = bool(self._transparency_reader())
            except Exception:
                transparency = True
            try:
                self._bridge.probe_ready.emit({
                    "engine": probe, "transparency": transparency,
                })
            except RuntimeError:
                pass

        threading.Thread(target=work, name="padstudio-wallpaper-probe", daemon=True).start()

    def _apply_probe(self, payload: dict) -> None:
        self._probe_in_flight = False
        if self._hidden:
            # Probe finished after the page was hidden; force a fresh probe
            # the next time the page is shown.
            self._show_probed = False
        self.engine_state = dict(payload.get("engine") or {})
        installed = self.engine_state.get("installed") is True
        running = self.engine_state.get("running") is True
        error = str(self.engine_state.get("error") or "")
        if error and not installed:
            status = "error"
        elif running:
            status = "running"
        elif installed:
            status = "installed"
        else:
            status = "not_installed"
        self.engine_chip.set_status(status)
        if status == "error":
            label = text("wallpapers_live_error").format(message=error)
        elif running:
            paused = self.settings.get("wallpaper_paused") is True
            label = text(
                "wallpapers_live_paused" if paused else "wallpapers_live_running"
            )
        elif installed:
            label = text("wallpapers_live_installed")
        else:
            label = text("wallpapers_live_not_installed")
        self.engine_status_label.setText(label)
        self.engine_status_label.setAccessibleName(label)
        self.engine_status_label.setAccessibleDescription(label)
        on = payload.get("transparency") is True
        self.transparency_toggle.setChecked(on)
        state_text = text(
            "wallpapers_transparency_on" if on else "wallpapers_transparency_off"
        )
        reason = text("wallpapers_transparency_unsupported")
        self.transparency_label.setText(f"{state_text} {reason}")
        self.transparency_label.setAccessibleName(state_text)
        self.transparency_label.setAccessibleDescription(f"{state_text} {reason}")
        self.transparency_toggle.setAccessibleDescription(f"{state_text} {reason}")

    def select_wallpaper(self, item_id: str) -> None:
        self._select_wallpaper(item_id)

    def _select_wallpaper(self, item_id: str) -> None:
        wallpaper = self.wallpaper_library.find(item_id)
        if wallpaper is None:
            self.status_label.setText(text("wallpapers_apply_failed").format(message=item_id))
            return
        self.thumb_grid.set_selected(item_id)
        if self.apply_native("wallpaper", str(wallpaper.path)):
            self.settings.set("wallpaper_current_id", wallpaper.id)
            self.settings.save()
            self.thumb_grid.set_current(wallpaper.id)

    def _select_monitor(self, identity: str) -> None:
        self.screen_map.set_selected_monitor(identity)
        self.settings.set("wallpaper_monitor", identity)
        self.settings.save()

    def _apply_fit_mode(self, _index: int = 0) -> None:
        mode = self.fit_mode_combo.currentData()
        if isinstance(mode, str) and mode:
            if self.apply_native("wallpaper_fit", mode):
                self.settings.set("wallpaper_fit", mode)
                self.settings.save()

    def _save_interval(self, value: int) -> None:
        self.settings.set("slideshow_interval_s", int(value))
        self.settings.save()
        if self.settings.get("slideshow_enabled") is True and self.slideshow_timer.isActive():
            self.slideshow_timer.start(int(value) * MS_PER_SECOND)

    def _toggle_slideshow(self, enabled: bool) -> None:
        if self._on_slideshow_enabled is not None:
            self._on_slideshow_enabled(enabled)
        else:
            self._apply_slideshow_enabled(enabled)

    def _apply_slideshow_enabled(self, enabled: bool) -> None:
        self.settings.set("slideshow_enabled", bool(enabled))
        self.settings.save()
        if enabled:
            self.slideshow_timer.start(self.slideshow_interval.value() * MS_PER_SECOND)
        else:
            self.slideshow_timer.stop()

    def _slideshow_next_local(self) -> None:
        current_id = self.settings.get("wallpaper_current_id")
        wallpaper = self.wallpaper_library.adjacent(current_id, 1)
        if wallpaper is None:
            self.status_label.setText(text("wallpapers_slideshow_empty"))
            return
        try:
            applied = self.native_settings.apply("wallpaper", str(wallpaper.path))
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            self.status_label.setText(text("wallpapers_slideshow_error").format(error=exc))
            return
        if applied:
            self.settings.set("wallpaper_current_id", wallpaper.id)
            self.settings.save()
            self.thumb_grid.set_current(wallpaper.id)

    def apply_native(self, key: str, value: object) -> bool:
        if self._on_apply_native is not None:
            return self._on_apply_native(key, value) is not False
        try:
            applied = self.native_settings.apply(key, value)
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            self.status_label.setText(text("wallpapers_apply_error").format(key=key, error=exc))
            return False
        self.status_label.setText(
            text("wallpapers_apply_ok" if applied else "wallpapers_apply_not_done").format(key=key)
        )
        return bool(applied)

    def choose_wallpaper(self) -> None:
        if self._on_choose_wallpaper is not None:
            self._on_choose_wallpaper()
            return
        path, _ = QFileDialog.getOpenFileName(
            self.window(), text("wallpapers_choose_button"), "", text("wallpapers_image_filter"),
        )
        if path:
            self.apply_native("wallpaper", path)

    def choose_accent(self) -> None:
        if self._on_choose_accent is not None:
            self._on_choose_accent()
            return
        color = QColorDialog.getColor(parent=self.window())
        if color.isValid():
            self.apply_native("accent", {"red": color.red(), "green": color.green(), "blue": color.blue()})

    def apply_display_mode(self, mode: str) -> None:
        if self._on_display_mode is not None:
            self._on_display_mode(mode)
            return
        try:
            applied = self.native_settings.apply("display_mode", mode)
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            self.display_status_label.setText(text("wallpapers_display_error").format(error=exc))
            return
        self.display_status_label.setText(
            text("wallpapers_display_set_ok" if applied else "wallpapers_display_set_failed").format(mode=mode)
        )

    def restore_previous(self) -> None:
        if self._on_restore_native is not None:
            self._on_restore_native()
            return
        try:
            self.native_settings.restore_all()
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            self.status_label.setText(text("wallpapers_restore_error").format(error=exc))
            return
        self.native_settings_ready = True
        for control in self.native_setting_controls:
            control.setEnabled(True)
        self.status_label.setText(text("wallpapers_restore_ok"))

    def _toggle_fullscreen_pause(self, enabled: bool) -> None:
        self.settings.set("game_mode", bool(enabled))
        self.settings.save()

    def control_wallpaper(self, action: str) -> None:
        if self._control_in_flight:
            return
        if self.wallpaper_adapter is None:
            message = text("wallpapers_live_none")
            self.status_label.setText(message)
            self.status_label.setAccessibleName(message)
            return
        self._control_in_flight = True
        self.wallpaper_pause_button.setEnabled(False)
        self.wallpaper_play_button.setEnabled(False)

        def work() -> None:
            try:
                result = self.wallpaper_adapter.control(action)
                ok, message = bool(result.ok), str(result.message or "")
            except Exception as exc:
                ok, message = False, str(exc)
            try:
                self._bridge.control_done.emit(action, ok, message)
            except RuntimeError:
                pass

        threading.Thread(target=work, name="padstudio-wallpaper-control", daemon=True).start()

    def _finish_wallpaper_control(self, action: str, ok: bool, message: str) -> None:
        self._control_in_flight = False
        self.wallpaper_pause_button.setEnabled(True)
        self.wallpaper_play_button.setEnabled(True)
        if ok:
            self.settings.set("wallpaper_paused", action == "pause")
            self.settings.save()
            label = text(
                "wallpapers_live_paused" if action == "pause" else "wallpapers_live_played"
            )
            self.engine_status_label.setText(label)
            self.engine_status_label.setAccessibleName(label)
            self.engine_status_label.setAccessibleDescription(label)
        else:
            message = text("wallpapers_live_error").format(message=message or action)
            self.status_label.setText(message)
            self.status_label.setAccessibleName(message)
            self.status_label.setAccessibleDescription(message)
        self.refresh_engine_status()

    def wait_for_idle(self, app=None, timeout_s: float = 3.0) -> bool:
        app = app or QApplication.instance()
        deadline = time.monotonic() + timeout_s
        while (self._control_in_flight or self._probe_in_flight) and time.monotonic() < deadline:
            if app is not None:
                app.processEvents()
            time.sleep(0.01)
        if app is not None:
            app.processEvents()
        return not (self._control_in_flight or self._probe_in_flight)

    def shutdown(self) -> None:
        self.slideshow_timer.stop()
        self.thumb_grid.shutdown()
