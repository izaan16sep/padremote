from __future__ import annotations

import os
import sys
import base64
import io
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QComboBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
    QMessageBox, QPushButton, QSlider, QSpinBox, QStackedWidget, QTabWidget,
    QVBoxLayout, QWidget,
)

from ..native.guarded import create_native_settings
from ..core.catalog import ToolCatalog
from ..core.runner import Runner
from ..core.scenes import BUILTIN_SCENES, SceneExecutor
from ..core.settings import SettingsStore
from ..core.theme.library import LookLibrary
from ..core.theme.model import Overrides
from ..core.slots import SlotModel
from ..core.tool_manager import EXECUTABLES, ToolManager
from ..core.wallpapers import WallpaperLibrary
from ..core.island_state import PeekController, PointerActivity
from ..core.media import dominant_accent
from ..core.productivity import ProductivityStore, Stopwatch, TimerList
from ..core.clipboard import ClipboardHistory
from ..core.launcher import Launcher
from ..core.shelf import FileShelf
from ..core.winget import WingetInstaller
from ..adapters.wallpaper_engine import WallpaperEngineAdapter
from ..ipc import IpcClient
from ..ui.pages.home import HomePage
from ..ui.pages.looks import LooksPage
from ..ui.pages.island import IslandPage
from ..ui.pages.phone import PhonePage
from ..ui.services.hub import Hub
from ..ui.services.ipc_worker import IpcWorker
from ..ui.shell.pages import LegacyPage
from ..ui.shell.window import StudioShell
from ..ui.metrics import (
    STUDIO_DEFAULT_HEIGHT, STUDIO_DEFAULT_WIDTH,
    STUDIO_MIN_HEIGHT, STUDIO_MIN_WIDTH,
)
from ..ui.theme_manager import ThemeManager
from ..ui.strings import text
from ..winapi.windowstyle import apply_dark_title_bar
from ..winapi.brightness import read_brightness
from padserver.apps import AppCatalog
from padserver import config as server_config
from ..winapi import launcher as launcher_api, window_layouts
from ..winapi.autostart import set_island_autostart
from ..core.ops import check_github_release, export_diagnostics
from ..core.presets import PresetSession
from ..core.smooth import SmoothGuard
from ..core.triggers import Trigger, TriggerEngine
from ..winapi.processes import process_running
from ..winapi.clipboard import read_text as read_clipboard_text
from ..winapi.notifications import (
    island_notification_verdict, quick_controls_verdict,
)

from .status_label import StatusLabel


class StudioWindow(QMainWindow):
    def __init__(self, initial_page: str | None = None) -> None:
        super().__init__()
        self.setWindowTitle(text("app_title"))
        self.resize(
            STUDIO_DEFAULT_WIDTH, STUDIO_DEFAULT_HEIGHT,
        )
        self.setMinimumSize(
            STUDIO_MIN_WIDTH, STUDIO_MIN_HEIGHT,
        )
        settings = SettingsStore(server_config.SETTINGS_PATH)
        self.settings = settings
        client = IpcClient(token_path=server_config.STUDIO_TOKEN_PATH)
        self.ipc = client
        self.tool_manager = ToolManager()
        self.slots = SlotModel()
        self.tool_rows = {}
        self.scene_error = ""
        self.wallpaper_adapter = WallpaperEngineAdapter(Runner())
        self.wallpaper_library = WallpaperLibrary(server_config.WALLPAPERS_PATH)
        self.winget = WingetInstaller(Runner())
        self.trigger_engine = TriggerEngine()
        self._fired_triggers: set[str] = set()
        self.preset_session = PresetSession()
        initial_smooth = settings.get("smooth_guard_enabled") is True
        self.smooth_guard = SmoothGuard(initial_smooth)
        self.slideshow_timer = QTimer(self)
        self.slideshow_timer.timeout.connect(self._slideshow_next)
        self.scene_executor = SceneExecutor({
            "theme": self._scene_theme,
            "desktop_icons": self._scene_desktop_icons,
            "wallpaper_pause": self._scene_wallpaper_pause,
        })
        self.native_settings = create_native_settings(
            server_config.NATIVE_SETTINGS_JOURNAL_PATH
        )
        self.native_settings_ready = True
        recovery_error = None
        try:
            self.native_settings.restore_all()
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            self.native_settings_ready = False
            recovery_error = str(exc)
        tabs = QTabWidget()
        dashboard = QWidget()
        layout = QVBoxLayout(dashboard)
        layout.addWidget(StatusLabel(client, auto_refresh=False))
        open_island = QPushButton("Open Island")
        open_island.clicked.connect(self._open_island)
        layout.addWidget(open_island)
        scenes_button = QPushButton("Scenes")
        scenes_button.clicked.connect(lambda: tabs.setCurrentIndex(5))
        layout.addWidget(scenes_button)
        tool_hub_button = QPushButton("Tool Hub")
        tool_hub_button.clicked.connect(lambda: tabs.setCurrentIndex(4))
        layout.addWidget(tool_hub_button)
        settings_button = QPushButton("Settings")
        settings_button.clicked.connect(lambda: tabs.setCurrentIndex(6))
        layout.addWidget(settings_button)
        tabs.addTab(dashboard, "Dashboard")
        desktop_page = QWidget()
        desktop_layout = QVBoxLayout(desktop_page)
        self.native_setting_controls = []
        self.native_status = QLabel(
            "Windows changes are backed up and restored when padstudio closes."
        )
        desktop_layout.addWidget(self.native_status)
        if not self.native_settings_ready:
            self.native_status.setText(
                f"Could not recover previous Windows settings: {recovery_error}"
            )
        for label, key, value in (
            ("Dark mode", "theme", True),
            ("Light mode", "theme", False),
            ("Show desktop icons", "desktop_icons", True),
            ("Hide desktop icons", "desktop_icons", False),
            ("Show taskbar", "taskbar", True),
            ("Hide taskbar", "taskbar", False),
        ):
            button = QPushButton(label)
            button.setEnabled(self.native_settings_ready)
            button.clicked.connect(
                lambda checked=False, setting=key, new_value=value:
                self._apply_native_setting(setting, new_value)
            )
            self.native_setting_controls.append(button)
            desktop_layout.addWidget(button)
        wallpaper_button = QPushButton("Choose wallpaper")
        wallpaper_button.setEnabled(self.native_settings_ready)
        wallpaper_button.clicked.connect(self._choose_wallpaper)
        self.native_setting_controls.append(wallpaper_button)
        desktop_layout.addWidget(wallpaper_button)
        accent_button = QPushButton("Choose accent color")
        accent_button.setEnabled(self.native_settings_ready)
        accent_button.clicked.connect(self._choose_accent)
        self.native_setting_controls.append(accent_button)
        desktop_layout.addWidget(accent_button)
        display_status = QLabel("Display mode changes are journaled and restored on exit.")
        desktop_layout.addWidget(display_status)
        for mode, label in (
            ("internal", "Internal display"),
            ("clone", "Clone displays"),
            ("extend", "Extend displays"),
            ("external", "External display"),
        ):
            button = QPushButton(label)
            button.setEnabled(self.native_settings_ready)
            button.clicked.connect(
                lambda checked=False, selected=mode:
                self._apply_display_mode(selected, display_status)
            )
            self.native_setting_controls.append(button)
            desktop_layout.addWidget(button)
        slideshow_row = QHBoxLayout()
        self.slideshow_enabled = QCheckBox("Wallpaper slideshow")
        self.slideshow_enabled.setChecked(
            settings.get("slideshow_enabled") is True
        )
        self.slideshow_interval = QSpinBox()
        self.slideshow_interval.setRange(30, 3600)
        self.slideshow_interval.setSuffix(" s")
        interval = settings.get("slideshow_interval_s")
        self.slideshow_interval.setValue(
            interval if isinstance(interval, int) and not isinstance(interval, bool)
            else 300
        )
        slideshow_row.addWidget(self.slideshow_enabled)
        slideshow_row.addWidget(self.slideshow_interval)
        desktop_layout.addLayout(slideshow_row)
        self.slideshow_interval.valueChanged.connect(
            lambda value: self._save_setting(
                settings, "slideshow_interval_s", value
            )
        )
        self.slideshow_enabled.toggled.connect(self._set_slideshow_enabled)
        if settings.get("slideshow_enabled") is True:
            self._set_slideshow_enabled(True)
        restore_button = QPushButton("Restore previous Windows settings")
        restore_button.clicked.connect(self._restore_native_settings)
        desktop_layout.addWidget(restore_button)
        tabs.addTab(desktop_page, "Desktop")
        tabs.addTab(QLabel("Status, pairing QR and now-playing controls"), "Island")
        tabs.addTab(QLabel("Clock, battery, network, CPU and RAM widgets"), "Widgets")
        tools_page = QWidget()
        tools_layout = QVBoxLayout(tools_page)
        tool_catalog = ToolCatalog(
            Path(__file__).resolve().parent.parent / "data" / "tools.json"
        )
        for item in tool_catalog.load():
            tool_id = item["id"]
            row = QHBoxLayout()
            status = QLabel(item["name"])
            start = QPushButton("Start")
            stop = QPushButton("Stop")
            detected = self.tool_manager.detect(tool_id)
            status.setText(
                f"{item['name']} — {'detected' if detected else 'not detected'}"
            )
            supported = tool_id in EXECUTABLES
            start.setEnabled(detected and supported)
            stop.setEnabled(False)
            start.clicked.connect(
                lambda checked=False, selected=item, label=status,
                start_button=start, stop_button=stop:
                self._start_tool(selected, label, start_button, stop_button)
            )
            stop.clicked.connect(
                lambda checked=False, selected=item, label=status,
                start_button=start, stop_button=stop:
                self._stop_tool(selected, label, start_button, stop_button)
            )
            row.addWidget(status)
            row.addWidget(start)
            row.addWidget(stop)
            tools_layout.addLayout(row)
            self.tool_rows[tool_id] = (status, start, stop)
        tools_layout.addWidget(QLabel("Install a catalog tool with winget"))
        winget_row = QHBoxLayout()
        winget_package = QComboBox()
        winget_package.setEditable(True)
        winget_package.addItems([
            "Rainmeter.Rainmeter",
            "LivelyWallpaper.Lively",
            "Microsoft.PowerToys",
            "Flow-Launcher.Flow-Launcher",
            "Seelen.SeelenUI",
        ])
        winget_log = QLabel("")
        winget_log.setWordWrap(True)
        winget_install = QPushButton("Install...")
        winget_install.clicked.connect(
            lambda checked=False: self._confirm_winget_install(
                winget_package.currentText().strip(), winget_log
            )
        )
        winget_row.addWidget(winget_package)
        winget_row.addWidget(winget_install)
        tools_layout.addLayout(winget_row)
        tools_layout.addWidget(winget_log)
        tabs.addTab(tools_page, "Tools")
        scenes_page = QWidget()
        scenes_layout = QVBoxLayout(scenes_page)
        self.scene_status = QLabel("Built-in scenes use guarded Windows settings.")
        scenes_layout.addWidget(self.scene_status)
        for scene in BUILTIN_SCENES:
            button = QPushButton(scene.name)
            button.clicked.connect(
                lambda checked=False, selected=scene: self._run_scene(selected)
            )
            scenes_layout.addWidget(button)
        scenes_layout.addWidget(QLabel("Scene triggers"))
        time_trigger = QLineEdit("22:00")
        time_scene = QComboBox()
        time_scene.addItems([scene.id for scene in BUILTIN_SCENES])
        add_time = QPushButton("Add time trigger")
        add_time.clicked.connect(
            lambda: self._add_time_trigger(
                time_trigger.text(), time_scene.currentText()
            )
        )
        scenes_layout.addWidget(time_trigger)
        scenes_layout.addWidget(time_scene)
        scenes_layout.addWidget(add_time)
        exe_trigger = QLineEdit()
        exe_trigger.setPlaceholderText("Game.exe")
        exe_scene = QComboBox()
        exe_scene.addItems([scene.id for scene in BUILTIN_SCENES])
        add_exe = QPushButton("Add app-start trigger")
        add_exe.clicked.connect(
            lambda: self._add_process_trigger(
                exe_trigger.text(), exe_scene.currentText()
            )
        )
        scenes_layout.addWidget(exe_trigger)
        scenes_layout.addWidget(exe_scene)
        scenes_layout.addWidget(add_exe)
        self.scene_jitter = QLabel("Jitter: no packets")
        scenes_layout.addWidget(self.scene_jitter)
        tabs.addTab(scenes_page, "Scenes")
        settings_page = QWidget()
        settings_form = QFormLayout(settings_page)
        position = QComboBox()
        position.addItems(["top_center", "top_left", "top_right", "bottom_center"])
        position.setCurrentText(settings.get("island_position"))
        position.currentTextChanged.connect(
            lambda value: self._save_setting(settings, "island_position", value)
        )
        open_on = QComboBox()
        open_on.addItems(["click", "hover"])
        open_on.setCurrentText(settings.get("island_open_on"))
        open_on.currentTextChanged.connect(
            lambda value: self._save_setting(settings, "island_open_on", value)
        )
        enabled = QCheckBox()
        enabled.setChecked(settings.get("island_enabled"))
        enabled.toggled.connect(
            lambda value: self._save_setting(settings, "island_enabled", value)
        )
        hide_fullscreen = QCheckBox()
        hide_fullscreen.setChecked(settings.get("island_hide_fullscreen"))
        hide_fullscreen.toggled.connect(
            lambda value: self._save_setting(settings, "island_hide_fullscreen", value)
        )
        clipboard_sync = QCheckBox()
        clipboard_sync.setChecked(settings.get("clipboard_sync_enabled") is True)
        clipboard_sync.toggled.connect(
            lambda value: self._save_setting(
                settings, "clipboard_sync_enabled", value
            )
        )
        clipboard_history = QCheckBox()
        clipboard_history.setChecked(settings.get("clipboard_history_enabled") is True)
        clipboard_history.toggled.connect(
            lambda value: self._save_setting(
                settings, "clipboard_history_enabled", value
            )
        )
        smooth_guard = QCheckBox()
        smooth_guard.setChecked(settings.get("smooth_guard_enabled") is True)
        smooth_guard.toggled.connect(
            lambda value: self._save_setting(
                settings, "smooth_guard_enabled", value
            )
        )
        update_check = QCheckBox()
        update_check.setChecked(settings.get("update_check_enabled") is True)
        update_check.toggled.connect(
            lambda value: self._save_setting(
                settings, "update_check_enabled", value
            )
        )
        island_autostart = QCheckBox()
        island_autostart.setChecked(settings.get("island_autostart") is True)
        island_autostart.toggled.connect(self._set_island_autostart)
        update_status = QLabel("Update check is off until enabled.")
        check_updates = QPushButton("Check for an update")
        check_updates.clicked.connect(
            lambda: update_status.setText(
                self._check_for_update(settings)
            )
        )
        diagnostics_status = QLabel("")
        export_diagnostics_button = QPushButton("Export diagnostics")
        export_diagnostics_button.clicked.connect(
            lambda: self._export_diagnostics(settings, diagnostics_status)
        )
        settings_form.addRow("Island enabled", enabled)
        settings_form.addRow("Position", position)
        settings_form.addRow("Open on", open_on)
        settings_form.addRow("Hide in full screen", hide_fullscreen)
        settings_form.addRow("Allow clipboard text sync to phone", clipboard_sync)
        settings_form.addRow("Clipboard history (memory only)", clipboard_history)
        settings_form.addRow("Smooth Guard", smooth_guard)
        settings_form.addRow("Island autostart", island_autostart)
        settings_form.addRow("Update check (opt-in)", update_check)
        settings_form.addRow("", check_updates)
        settings_form.addRow("", update_status)
        settings_form.addRow("", export_diagnostics_button)
        settings_form.addRow("", diagnostics_status)
        tabs.addTab(settings_page, "Settings")
        legacy_widgets = {
            "wallpapers": tabs.widget(1),
            "widgets": tabs.widget(3),
            "tools": tabs.widget(4),
            "scenes": tabs.widget(5),
            "settings": tabs.widget(6),
        }
        for index in reversed(range(tabs.count())):
            widget = tabs.widget(index)
            tabs.removeTab(index)
            if index:
                widget.setParent(None)
            else:
                widget.deleteLater()
        tabs.deleteLater()

        data_dir = Path(__file__).resolve().parent.parent / "data"
        self.look_library = LookLibrary(
            data_dir / "looks", server_config.DATA_DIR / "looks",
        )
        self.theme_manager = ThemeManager(self.look_library)
        application = QApplication.instance()
        if application is not None:
            self.theme_manager.attach(application)
        look_id = self.settings.get("look_id")
        overrides = Overrides(
            accent=self.settings.get("look_accent"),
            material=self.settings.get("look_material"),
            roundness=self.settings.get("look_roundness"),
        )
        result = self.theme_manager.apply(
            look_id if isinstance(look_id, str) else "midnight", overrides,
        )
        if result.rejected:
            self.theme_manager.apply("midnight")

        self.hub_worker = IpcWorker(client)
        self.hub = Hub(self.hub_worker)
        self.phone_worker = IpcWorker(client)
        page_factories = {
            "home": lambda: HomePage(
                self.settings, lambda page_id: self.shell.navigate(page_id),
                theme_manager=self.theme_manager,
            ),
            "phone": lambda: PhonePage(self.phone_worker),
            "island": lambda: IslandPage(
                self.settings, self.theme_manager,
                lambda page_id: self.shell.navigate(page_id),
                brightness_reader=(
                    None
                    if os.environ.get("QT_QPA_PLATFORM") == "offscreen"
                    else read_brightness
                ),
            ),
            "looks": lambda: LooksPage(self.settings, self.theme_manager),
        }
        for page_id, content in legacy_widgets.items():
            page_factories[page_id] = (
                lambda selected=page_id, widget=content:
                LegacyPage(selected, widget)
            )
        self.shell = StudioShell(
            self.settings, self.hub, self.theme_manager,
            page_factories, initial_page,
        )
        self.setCentralWidget(self.shell)
        self._restore_studio_geometry()
        self.desk_timer = QTimer(self)
        self.desk_timer.timeout.connect(self._poll_phone_command)

    def _set_island_autostart(self, enabled: bool) -> None:
        self._save_setting(self.settings, "island_autostart", enabled)
        executable = Path(sys.executable)
        try:
            set_island_autostart(enabled, executable)
        except (OSError, RuntimeError, KeyError) as exc:
            self.native_status.setText(
                f"Island autostart could not be changed: {exc}"
            )

    def _check_for_update(self, settings: SettingsStore) -> str:
        if settings.get("update_check_enabled") is not True:
            return "Update check is disabled."
        try:
            status = check_github_release(
                "izaan16sep", "padremote", "v2.0"
            )
        except (OSError, RuntimeError, ValueError) as exc:
            return f"Update check unavailable: {exc}"
        return (
            "Update available."
            if status == "available"
            else "You are using the latest known release."
        )

    def _export_diagnostics(
        self, settings: SettingsStore, status: QLabel
    ) -> None:
        destination, _ = QFileDialog.getSaveFileName(
            self,
            "Export PadRemote diagnostics",
            str(Path.home() / "PadRemote-diagnostics.zip"),
            "ZIP archive (*.zip)",
        )
        if not destination:
            return
        try:
            result = export_diagnostics(
                Path(destination),
                log_path=server_config.LOG_PATH,
                settings_path=server_config.SETTINGS_PATH,
                monitor_text="pending real-PC test",
                jitter_p99_ms=0.0,
                adapter_status="detection available in Tool Hub",
                firewall_status="pending real-PC test",
            )
        except (OSError, ValueError, RuntimeError) as exc:
            status.setText(f"Diagnostics export failed: {exc}")
            return
        status.setText(f"Diagnostics exported: {result}")

    def _apply_native_setting(self, key: str, value: object) -> None:
        try:
            applied = self.native_settings.apply(key, value)
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            self.native_status.setText(f"Could not apply {key}: {exc}")
            return
        self.native_status.setText(
            f"{key} updated; it will be restored when padstudio closes."
            if applied
            else f"{key} could not be changed; recovery data was retained if needed."
        )

    def _choose_wallpaper(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose wallpaper", "", "Images (*.jpg *.jpeg *.png *.bmp)"
        )
        if path:
            self._apply_native_setting("wallpaper", path)

    def _choose_accent(self) -> None:
        color = QColorDialog.getColor(parent=self)
        if color.isValid():
            self._apply_native_setting("accent", {
                "red": color.red(),
                "green": color.green(),
                "blue": color.blue(),
            })

    def _restore_native_settings(self) -> None:
        try:
            self.native_settings.restore_all()
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            self.native_status.setText(f"Could not restore Windows settings: {exc}")
            return
        self.native_settings_ready = True
        for control in self.native_setting_controls:
            control.setEnabled(True)
        self.native_status.setText("Previous Windows settings restored.")

    def _confirm_winget_install(self, package_id: str, log: QLabel) -> None:
        try:
            verification = self.winget.verify_package(package_id)
        except (OSError, ValueError, RuntimeError) as exc:
            log.setText(f"winget package unavailable: {exc}")
            return
        if verification.returncode != 0:
            log.setText(
                verification.stderr.strip()
                or "This package ID was not found by winget."
            )
            return
        confirmed = QMessageBox.question(
            self,
            "Confirm winget install",
            f"Install {package_id} with winget?\n\n"
            "The package publisher and this action are shown by winget.",
        )
        if confirmed != QMessageBox.StandardButton.Yes:
            log.setText("Installation cancelled.")
            return
        log.setText("Installing; live output follows...")
        try:
            self.winget.install(
                package_id,
                lambda line: log.setText(
                    f"Installing {package_id}\n{line}" if line
                    else f"Installing {package_id}"
                ),
            )
        except (OSError, ValueError, RuntimeError) as exc:
            log.setText(f"winget install could not start: {exc}")

    def _apply_display_mode(self, mode: str, status: QLabel) -> None:
        try:
            applied = self.native_settings.apply("display_mode", mode)
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            status.setText(f"Display mode unavailable: {exc}")
            return
        status.setText(
            f"Display mode set to {mode}; original mode will be restored on exit."
            if applied else f"Windows could not set display mode {mode}."
        )

    def _set_slideshow_enabled(self, enabled: bool) -> None:
        self._save_setting(self.settings, "slideshow_enabled", enabled)
        if enabled:
            self.slideshow_timer.start(
                self.slideshow_interval.value() * 1000
            )
        else:
            self.slideshow_timer.stop()

    def _slideshow_next(self) -> None:
        current_id = self.settings.get("wallpaper_current_id")
        wallpaper = self.wallpaper_library.adjacent(current_id, 1)
        if wallpaper is None:
            self.native_status.setText(
                "Wallpaper slideshow needs images in the PadRemote wallpaper folder."
            )
            return
        try:
            applied = self.native_settings.apply("wallpaper", str(wallpaper.path))
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            self.native_status.setText(f"Slideshow could not change wallpaper: {exc}")
            return
        if applied:
            self.settings.set("wallpaper_current_id", wallpaper.id)
            self.settings.save()

    def _start_tool(self, item: dict, status: QLabel,
                    start: QPushButton, stop: QPushButton) -> None:
        tool_id = item["id"]
        slot = item["slot"]
        previous = self.slots.active.get(slot)
        if previous and previous != tool_id and self.tool_manager.is_running(previous):
            answer = QMessageBox.question(
                self,
                "Replace active tool?",
                f"Stop {previous} before starting {tool_id} in the {slot} slot?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            stopped, message = self.tool_manager.stop(previous)
            if not stopped:
                status.setText(message)
                return
            self.slots.set(slot, None)
            previous_row = self.tool_rows.get(previous)
            if previous_row:
                previous_row[0].setText(f"{previous} — stopped")
                previous_row[1].setEnabled(True)
                previous_row[2].setEnabled(False)
        started, message = self.tool_manager.start(tool_id)
        status.setText(message)
        if started:
            self.slots.set(slot, tool_id)
            start.setEnabled(False)
            stop.setEnabled(True)

    def _stop_tool(self, item: dict, status: QLabel,
                   start: QPushButton, stop: QPushButton) -> None:
        tool_id = item["id"]
        stopped, message = self.tool_manager.stop(tool_id)
        status.setText(message)
        if stopped:
            self.slots.set(item["slot"], None)
            if item["slot"] == "desktop_widgets":
                self.slots.remove_widget(tool_id)
            start.setEnabled(True)
            stop.setEnabled(False)

    def _run_scene(self, scene) -> None:
        self.scene_error = ""
        if self.scene_executor.apply(scene):
            self.scene_status.setText(f"{scene.name} scene applied.")
            return
        details = (
            self.scene_error
            or self.scene_executor.last_error
            or "Unknown scene error"
        )
        if self.scene_executor.rollback_errors:
            details += "; " + "; ".join(self.scene_executor.rollback_errors)
        self.scene_status.setText(f"Could not apply {scene.name}: {details}")

    def _scene_theme(self, value: str | None) -> bool:
        if value is None:
            return self.native_settings.restore("theme")
        if value not in {"dark", "light"} or not self.native_settings_ready:
            return False
        return self.native_settings.apply("theme", value == "dark")

    def _scene_desktop_icons(self, value: str | None) -> bool:
        if value is None:
            return self.native_settings.restore("desktop_icons")
        if value not in {"true", "false"} or not self.native_settings_ready:
            return False
        return self.native_settings.apply("desktop_icons", value == "true")

    def _scene_wallpaper_pause(self, value: str | None) -> bool:
        action = "play" if value is None else "pause" if value == "true" else None
        if action is None:
            self.scene_error = "Invalid wallpaper pause action"
            return False
        result = self.wallpaper_adapter.control(action)
        self.scene_error = result.message
        if result.ok:
            self._save_setting(self.settings, "wallpaper_paused", action == "pause")
        return result.ok

    def _add_time_trigger(self, time_value: str, scene_id: str) -> None:
        try:
            datetime.strptime(time_value, "%H:%M")
        except ValueError:
            self.scene_status.setText("Time trigger must use HH:MM.")
            return
        self.trigger_engine.add(
            Trigger(f"time:{time_value}", "time", time_value, scene_id)
        )
        self.scene_status.setText(f"Time trigger added for {time_value}.")

    def _add_process_trigger(self, executable: str, scene_id: str) -> None:
        if not executable or "\\" in executable or "/" in executable:
            self.scene_status.setText("App trigger requires a plain executable name.")
            return
        self.trigger_engine.add(
            Trigger(
                f"process:{executable.lower()}",
                "process",
                executable.lower(),
                scene_id,
            )
        )
        self.scene_status.setText(f"App-start trigger added for {executable}.")

    def _poll_scene_triggers(self) -> None:
        now = datetime.now().strftime("%H:%M")
        for trigger in self.trigger_engine.matching("time", now):
            if trigger.id in self._fired_triggers:
                continue
            self._fired_triggers.add(trigger.id)
            scene = next(
                (item for item in BUILTIN_SCENES if item.id == trigger.scene_id),
                None,
            )
            if scene is not None:
                self._run_scene(scene)
        for trigger in self.trigger_engine.triggers:
            if trigger.kind == "time" and trigger.value != now:
                self._fired_triggers.discard(trigger.id)
        for trigger in (
            item for item in self.trigger_engine.triggers
            if item.kind == "process"
        ):
            if process_running(trigger.value):
                if trigger.id in self._fired_triggers:
                    continue
                self._fired_triggers.add(trigger.id)
                scene = next(
                    (item for item in BUILTIN_SCENES
                     if item.id == trigger.scene_id),
                    None,
                )
                if scene is not None:
                    self._run_scene(scene)
            else:
                self._fired_triggers.discard(trigger.id)

    def closeEvent(self, event) -> None:
        self.desk_timer.stop()
        self.shell.router.hide_current()
        self.hub.hide()
        self.hub_worker.stop()
        self.phone_worker.stop()
        self._save_studio_geometry()
        try:
            self.native_settings.restore_all()
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            QMessageBox.warning(
                self,
                "Settings restore incomplete",
                f"Windows settings could not all be restored: {exc}\n"
                "Recovery data remains and will be retried the next time padstudio starts.",
            )
        super().closeEvent(event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.hub.show()
        if not self.desk_timer.isActive():
            self.desk_timer.start(500)
        apply_dark_title_bar(self)

    def hideEvent(self, event) -> None:
        self.hub.hide()
        self.desk_timer.stop()
        super().hideEvent(event)

    def _restore_studio_geometry(self) -> None:
        value = self.settings.get("studio_geometry")
        if not isinstance(value, str) or not value:
            return
        try:
            geometry = QByteArray.fromBase64(value.encode("ascii"))
        except (UnicodeEncodeError, ValueError):
            return
        self.restoreGeometry(geometry)

    def _save_studio_geometry(self) -> None:
        geometry = bytes(self.saveGeometry().toBase64()).decode("ascii")
        self.settings.set("studio_geometry", geometry)
        self.settings.save()

    @staticmethod
    def _save_setting(store: SettingsStore, key: str, value) -> None:
        store.set(key, value)
        store.save()

    @staticmethod
    def _open_island() -> None:
        argv = (
            [sys.executable, "--island"]
            if getattr(sys, "frozen", False)
            else [sys.executable, "-m", "padstudio", "--island"]
        )
        Runner().start(argv)

    def _poll_phone_command(self) -> None:
        self._poll_scene_triggers()
        try:
            status = self.ipc.request({"t": "status"})
            jitter = status.get("jitter_p99_ms")
            if isinstance(jitter, (int, float)) and not isinstance(jitter, bool):
                self.smooth_guard.enabled = (
                    self.settings.get("smooth_guard_enabled") is True
                )
                self.scene_jitter.setText(
                    self.smooth_guard.readout(float(jitter))
                )
        except (OSError, ValueError):
            pass
        try:
            response = self.ipc.request({"t": "studio_poll"}, timeout=0.5)
        except (OSError, ValueError):
            return
        if response.get("t") != "desk_command":
            return
        request_id = response.get("request_id")
        ok, message = self._execute_phone_command(response)
        try:
            self.ipc.request({
                "t": "studio_result",
                "request_id": request_id,
                "ok": ok,
                "msg": message,
            })
        except (OSError, ValueError):
            return

    def _execute_phone_command(self, command: dict) -> tuple[bool, str]:
        action = command.get("a")
        item_id = command.get("id")
        if action == "tool":
            result = (
                self.tool_manager.start(item_id)
                if command.get("v") is True
                else self.tool_manager.stop(item_id)
            )
            row = self.tool_rows.get(item_id)
            if row:
                row[0].setText(f"{item_id} — {'running' if result[0] else 'stopped'}")
                row[1].setEnabled(not result[0])
                row[2].setEnabled(result[0])
            return result
        if action == "island":
            self.settings.set("island_enabled", item_id == "show")
            self.settings.save()
            return True, "Island visibility setting updated"
        if action == "scene":
            if item_id == "restore":
                restored = self.scene_executor.rollback()
                return restored, (
                    "Previous scene settings restored" if restored
                    else "Could not restore the previous scene settings"
                )
            scene = next((scene for scene in BUILTIN_SCENES if scene.id == item_id), None)
            if scene is None:
                return False, "Unknown scene"
            self._run_scene(scene)
            succeeded = self.scene_status.text().startswith(f"{scene.name} scene applied.")
            return succeeded, self.scene_status.text()
        if action == "toggle" and item_id == "mute":
            value = command.get("v")
            result = self.ipc.request({"t": "media", "a": "mute", "v": value})
            succeeded = result.get("ok") is True
            return succeeded, "PC mute updated" if succeeded else "PC mute unavailable"
        if action == "toggle":
            value = command.get("v") is True
            if item_id == "dark_mode":
                self._apply_native_setting("theme", value)
                return self.native_status.text().startswith("theme updated"), self.native_status.text()
            if item_id == "desktop_icons":
                self._apply_native_setting("desktop_icons", value)
                return self.native_status.text().startswith("desktop_icons updated"), self.native_status.text()
            if item_id == "taskbar_hide":
                self._apply_native_setting("taskbar", not value)
                return self.native_status.text().startswith("taskbar updated"), self.native_status.text()
            if item_id == "wallpaper_pause":
                result = self.wallpaper_adapter.control("pause" if value else "play")
                if result.ok:
                    self._save_setting(self.settings, "wallpaper_paused", value)
                return result.ok, result.message
            if item_id == "island":
                self.settings.set("island_enabled", value)
                self.settings.save()
                return True, "Island visibility updated"
        if action == "wp":
            library = WallpaperLibrary(server_config.WALLPAPERS_PATH)
            if item_id in {"next", "previous"}:
                direction = 1 if item_id == "next" else -1
                wallpaper = library.adjacent(
                    self.settings.get("wallpaper_current_id"), direction
                )
            else:
                wallpaper = library.find(item_id)
            if wallpaper is None:
                return False, "No wallpaper is available in the padstudio wallpaper folder"
            try:
                applied = self.native_settings.apply("wallpaper", str(wallpaper.path))
            except (OSError, ValueError, RuntimeError, KeyError) as exc:
                return False, f"Could not apply wallpaper: {exc}"
            if applied:
                self.settings.set("wallpaper_current_id", wallpaper.id)
                self.settings.save()
            return applied, f"Applied {wallpaper.name}" if applied else "Wallpaper could not be changed"
        if action == "layout":
            try:
                if item_id == "save":
                    succeeded = window_layouts.save_layout(
                        server_config.WINDOW_LAYOUT_PATH
                    )
                    return succeeded, (
                        "Window layout saved" if succeeded
                        else "No eligible windows to save"
                    )
                if item_id == "restore":
                    succeeded = window_layouts.restore_layout(
                        server_config.WINDOW_LAYOUT_PATH
                    )
                    return succeeded, (
                        "Window layout restored" if succeeded
                        else "Saved layout unavailable"
                    )
                succeeded = window_layouts.tile_foreground(item_id)
                return succeeded, "Window positioned" if succeeded else "Window layout unavailable"
            except (OSError, RuntimeError, ValueError) as exc:
                return False, f"Window layout unavailable: {exc}"
        if action == "display":
            try:
                applied = self.native_settings.apply("display_mode", item_id)
            except (OSError, ValueError, KeyError, TimeoutError) as exc:
                return False, f"Display mode unavailable: {exc}"
            except RuntimeError as exc:
                return False, f"Display mode unavailable: {exc}"
            return applied, (
                "Display mode changed and original mode journaled" if applied
                else "Windows refused the display mode change"
            )
        return False, "This desktop action is not available yet"
