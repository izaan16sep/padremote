from __future__ import annotations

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


class StatusLabel(QLabel):
    def __init__(self, client: IpcClient, auto_refresh: bool = True) -> None:
        super().__init__("Connecting...")
        self.client = client
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        if auto_refresh:
            self.timer.start(1000)
            self.refresh()

    def refresh(self) -> None:
        try:
            status = self.client.request({"t": "status"})
            if status.get("ok"):
                phone = "connected" if status.get("phone_connected") else "waiting"
                self.setText(f"{status.get('pc', 'PC')}  |  Phone {phone}")
                return
        except (OSError, ValueError):
            pass
        self.setText("Server unavailable")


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
            "island": tabs.widget(2),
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
            ),
            "phone": lambda: PhonePage(self.phone_worker),
            "looks": lambda: LegacyPage(
                "looks", QLabel(text("looks_coming")),
            ),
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


class IslandWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        # REPLACED IN M32: the token-based IslandSurface owns this paint.
        self.setPalette(self._temporary_island_palette())
        self.setFixedSize(240, 64)
        self.client = IpcClient(token_path=server_config.STUDIO_TOKEN_PATH)
        self.settings = SettingsStore(server_config.SETTINGS_PATH)
        self._closed = False
        self._position_settings = None
        self._expanded = False
        self._peek_expanded = False
        self._current_track: str | None = None
        self._pointer_activity = PointerActivity(server_config.ISLAND_PAD_ACTIVE_S)
        self._peek = PeekController(server_config.ISLAND_PEEK_S)
        self._productivity = ProductivityStore(server_config.ISLAND_NOTES_PATH)
        self._shelf = FileShelf(server_config.ISLAND_SHELF_PATH)
        self._clipboard_history = ClipboardHistory(
            enabled=self.settings.get("clipboard_history_enabled") is True,
            max_items=server_config.CLIP_MAX_ITEMS,
            max_chars=server_config.CLIP_MAX_CHARS,
        )
        self._timers = TimerList()
        self._stopwatch = Stopwatch()
        self._launcher = Launcher()
        self._apps = AppCatalog()
        self.status = StatusLabel(self.client, auto_refresh=False)
        # REPLACED IN M32: legacy status styling before design tokens.
        self.status.setStyleSheet(
            "background:#202124;color:white;border-radius:24px;"
            "padding:16px;font-size:18px;"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        self.header = QPushButton("PadRemote · click to open")
        self.header.clicked.connect(self._toggle_expanded)
        layout.addWidget(self.header)
        status_page = QWidget()
        status_layout = QVBoxLayout(status_page)
        status_layout.addWidget(self.status)
        self.pages = QStackedWidget()
        self.pair_page = QWidget()
        pair_layout = QVBoxLayout(self.pair_page)
        self.pair_details = QLabel("Pair with the QR or enter the displayed address and PIN.")
        self.pair_details.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pair_image = QLabel()
        self.pair_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pair_layout.addWidget(self.pair_details)
        pair_layout.addWidget(self.pair_image)
        self.now_page = QWidget()
        now_layout = QVBoxLayout(self.now_page)
        self.now_art = QLabel()
        self.now_art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        now_layout.addWidget(self.now_art)
        self.now_title = QLabel("Nothing playing")
        self.now_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        now_layout.addWidget(self.now_title)
        self.now_source = QLabel("")
        self.now_source.setAlignment(Qt.AlignmentFlag.AlignCenter)
        now_layout.addWidget(self.now_source)
        self.now_seek = QSlider(Qt.Orientation.Horizontal)
        self.now_seek.setRange(0, 0)
        self.now_seek.setTracking(False)
        self.now_seek.sliderReleased.connect(self._seek)
        now_layout.addWidget(self.now_seek)
        controls = QHBoxLayout()
        for label, action in (("Previous", "prev"), ("Play/Pause", "playpause"), ("Next", "next")):
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, value=action: self._media(value))
            controls.addWidget(button)
        now_layout.addLayout(controls)
        now_layout.addWidget(QLabel("Volume"))
        self.now_volume = QSlider(Qt.Orientation.Horizontal)
        self.now_volume.setRange(0, 100)
        self.now_volume.setTracking(False)
        self.now_volume.sliderReleased.connect(self._set_volume)
        now_layout.addWidget(self.now_volume)
        self.widget_page = QWidget()
        widget_layout = QVBoxLayout(self.widget_page)
        self.widget_summary = QLabel("Clock, battery, network, CPU and RAM")
        self.widget_summary.setAlignment(Qt.AlignmentFlag.AlignCenter)
        widget_layout.addWidget(self.widget_summary)
        timer_row = QHBoxLayout()
        self.timer_seconds = QSpinBox()
        self.timer_seconds.setRange(1, 86_400)
        self.timer_seconds.setValue(60)
        self.timer_label = QLineEdit("Timer")
        self.timer_label.setMaxLength(64)
        add_timer = QPushButton("Start timer")
        add_timer.clicked.connect(self._add_timer)
        timer_row.addWidget(self.timer_seconds)
        timer_row.addWidget(self.timer_label)
        timer_row.addWidget(add_timer)
        widget_layout.addLayout(timer_row)
        stopwatch_row = QHBoxLayout()
        self.stopwatch_label = QLabel("00:00")
        stopwatch_button = QPushButton("Start / pause stopwatch")
        stopwatch_button.clicked.connect(self._toggle_stopwatch)
        reset_stopwatch = QPushButton("Reset")
        reset_stopwatch.clicked.connect(self._reset_stopwatch)
        stopwatch_row.addWidget(self.stopwatch_label)
        stopwatch_row.addWidget(stopwatch_button)
        stopwatch_row.addWidget(reset_stopwatch)
        widget_layout.addLayout(stopwatch_row)
        self.timer_list = QListWidget()
        self.timer_list.setMaximumHeight(70)
        widget_layout.addWidget(self.timer_list)
        note_row = QHBoxLayout()
        self.note_entry = QLineEdit()
        self.note_entry.setMaxLength(2000)
        self.note_entry.setPlaceholderText("Note")
        add_note = QPushButton("Add note")
        add_note.clicked.connect(self._add_note)
        note_row.addWidget(self.note_entry)
        note_row.addWidget(add_note)
        widget_layout.addLayout(note_row)
        self.note_list = QListWidget()
        self.note_list.setMaximumHeight(70)
        widget_layout.addWidget(self.note_list)
        todo_row = QHBoxLayout()
        self.todo_entry = QLineEdit()
        self.todo_entry.setMaxLength(256)
        self.todo_entry.setPlaceholderText("To-do")
        add_todo = QPushButton("Add to-do")
        add_todo.clicked.connect(self._add_todo)
        todo_row.addWidget(self.todo_entry)
        todo_row.addWidget(add_todo)
        widget_layout.addLayout(todo_row)
        self.todo_list = QListWidget()
        self.todo_list.setMaximumHeight(70)
        self.todo_list.itemChanged.connect(self._todo_changed)
        widget_layout.addWidget(self.todo_list)
        self._refresh_productivity_lists()
        calculator_row = QHBoxLayout()
        self.calculator_entry = QLineEdit()
        self.calculator_entry.setPlaceholderText("Calculator")
        calculate = QPushButton("Calculate")
        calculate.clicked.connect(self._calculate)
        calculator_row.addWidget(self.calculator_entry)
        calculator_row.addWidget(calculate)
        widget_layout.addLayout(calculator_row)
        self.calculator_result = QLabel("")
        widget_layout.addWidget(self.calculator_result)
        self.tool_page = QWidget()
        tool_page_layout = QVBoxLayout(self.tool_page)
        tool_page_layout.addWidget(QLabel("Island scene chips"))
        for scene in BUILTIN_SCENES:
            chip = QPushButton(scene.name)
            chip.clicked.connect(
                lambda checked=False, selected=scene.id:
                self._island_run_scene(selected)
            )
            tool_page_layout.addWidget(chip)
        self.clipboard_page = QWidget()
        clipboard_layout = QVBoxLayout(self.clipboard_page)
        self.notification_verdict = QLabel(
            island_notification_verdict() + "\n" + quick_controls_verdict()
        )
        self.notification_verdict.setWordWrap(True)
        clipboard_layout.addWidget(self.notification_verdict)
        self.clipboard_list = QListWidget()
        clipboard_layout.addWidget(self.clipboard_list)
        clipboard_buttons = QHBoxLayout()
        copy_clipboard = QPushButton("Copy selected")
        copy_clipboard.clicked.connect(self._copy_clipboard_item)
        clear_clipboard = QPushButton("Clear history")
        clear_clipboard.clicked.connect(self._clear_clipboard)
        clipboard_buttons.addWidget(copy_clipboard)
        clipboard_buttons.addWidget(clear_clipboard)
        clipboard_layout.addLayout(clipboard_buttons)
        self.shelf_list = QListWidget()
        clipboard_layout.addWidget(self.shelf_list)
        shelf_buttons = QHBoxLayout()
        add_shelf = QPushButton("Add files")
        add_shelf.clicked.connect(self._add_shelf_files)
        open_shelf = QPushButton("Open selected file")
        open_shelf.clicked.connect(self._open_shelf_file)
        remove_shelf = QPushButton("Remove selected")
        remove_shelf.clicked.connect(self._remove_shelf_file)
        shelf_buttons.addWidget(add_shelf)
        shelf_buttons.addWidget(open_shelf)
        shelf_buttons.addWidget(remove_shelf)
        clipboard_layout.addLayout(shelf_buttons)
        self.launcher_entry = QLineEdit()
        self.launcher_entry.setPlaceholderText("Search configured apps or calculate")
        self.launcher_entry.textChanged.connect(self._search_apps)
        clipboard_layout.addWidget(self.launcher_entry)
        self.launcher_list = QListWidget()
        self.launcher_list.itemDoubleClicked.connect(self._launch_app_item)
        clipboard_layout.addWidget(self.launcher_list)
        self.settings_page = QLabel("padstudio Island settings")
        self.settings_page.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for page in (
            status_page,
            self.pair_page,
            self.now_page,
            self.widget_page,
            self.tool_page,
            self.clipboard_page,
            self.settings_page,
        ):
            self.pages.addWidget(page)
        layout.addWidget(self.pages)
        nav_widget = QWidget()
        nav = QHBoxLayout(nav_widget)
        for label, index in (
            ("Status", 0), ("Pair", 1), ("Now", 2),
            ("Widgets", 3), ("Tools", 4), ("More", 5), ("Settings", 6),
        ):
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, value=index: self._show_page(value))
            nav.addWidget(button)
        layout.addWidget(nav_widget)
        self.nav_widget = nav_widget
        self.pages.setCurrentIndex(0)
        self._set_expanded(False)
        self.media_timer = QTimer(self)
        self.media_timer.timeout.connect(self._refresh_media)
        self.media_timer.setInterval(int(server_config.ISLAND_IDLE_TICK_S * 1000))
        self.widget_timer = QTimer(self)
        self.widget_timer.timeout.connect(self._refresh_widgets)
        self.widget_timer.setInterval(int(server_config.ISLAND_IDLE_TICK_S * 1000))
        self.visibility_timer = QTimer(self)
        self.visibility_timer.timeout.connect(self._sync_visibility)
        self.visibility_timer.start(1000)
        self.status_timer = QTimer(self)
        self.status_timer.timeout.connect(self._refresh_status)
        self.status_timer.setInterval(int(server_config.ISLAND_IDLE_TICK_S * 1000))
        self._sync_polling_timers()
        self._refresh_productivity_lists()
        self._refresh_shelf()
        self._sync_position()

    @staticmethod
    def _temporary_island_palette():
        palette = QApplication.palette()
        palette.setColor(palette.ColorRole.Window, QColor("#0d1012"))  # REPLACED IN M32
        palette.setColor(palette.ColorRole.WindowText, QColor("#e8eaf0"))  # REPLACED IN M32
        return palette

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        # REPLACED IN M32: solid interim surface; shape matches the window bounds.
        path = QPainterPath()
        path.addRoundedRect(self.rect(), 28, 28)
        painter.fillPath(path, QColor("#0d1012"))
        painter.end()

    def _toggle_expanded(self) -> None:
        self._peek_expanded = False
        self._set_expanded(not self._expanded)

    def _set_expanded(self, expanded: bool, peek: bool = False) -> None:
        self._expanded = expanded
        self._peek_expanded = peek
        self.pages.setVisible(expanded)
        self.nav_widget.setVisible(expanded)
        self._sync_polling_timers()
        height = (
            640 if expanded and self.pages.currentIndex() in {3, 5}
            else 420 if expanded and self.pages.currentIndex() == 2
            else 300 if expanded else 64
        )
        self.setFixedSize(560 if expanded else 240, height)
        self.header.setText(
            "PadRemote · click to close" if expanded
            else "PadRemote · click to open"
        )
        self._sync_position()

    def _sync_polling_timers(self) -> None:
        interval = int(server_config.ISLAND_IDLE_TICK_S * 1000)
        if not getattr(self, "_expanded", False):
            for timer_name in ("status_timer", "widget_timer", "media_timer"):
                timer = getattr(self, timer_name, None)
                if timer is not None:
                    timer.stop()
            return
        status_timer = getattr(self, "status_timer", None)
        widget_timer = getattr(self, "widget_timer", None)
        media_timer = getattr(self, "media_timer", None)
        if status_timer is None or widget_timer is None or media_timer is None:
            return
        status_timer.start(interval)
        index = self.pages.currentIndex()
        if index == 2:
            media_timer.start(interval)
        else:
            media_timer.stop()
        if index == 3:
            widget_timer.start(interval)
            self._refresh_widgets()
        else:
            widget_timer.stop()

    def _show_peek(self) -> None:
        self.pages.setCurrentIndex(2)
        self._set_expanded(True, peek=True)
        QTimer.singleShot(
            int(server_config.ISLAND_PEEK_S * 1000), self._collapse_peek
        )

    def _collapse_peek(self) -> None:
        if self._peek_expanded and self._peek.active(
            time.monotonic(), self._pointer_activity.is_active(time.monotonic())
        ):
            QTimer.singleShot(250, self._collapse_peek)
            return
        if self._peek_expanded:
            self._set_expanded(False)

    def _refresh_status(self) -> None:
        try:
            response = self.client.request({"t": "island_snapshot"})
        except (OSError, ValueError):
            self.status.setText("Server unavailable")
            return
        phone = "connected" if response.get("phone_connected") else "waiting"
        self.status.setText(f"{response.get('pc', 'PC')}  |  Phone {phone}")
        self.header.setText(
            f"{self.status.text()} · click to "
            f"{'close' if self._expanded else 'open'}"
        )
        self._observe_track(response)

    def _show_page(self, index: int) -> None:
        if self.pages.currentIndex() == 1 and index != 1:
            try:
                self.client.request({"t": "pair_close"})
            except (OSError, ValueError):
                pass
        self.pages.setCurrentIndex(index)
        if self._expanded:
            self._set_expanded(True)
        self._sync_polling_timers()
        if index == 1:
            self._open_pairing()
        elif index == 2:
            self._refresh_media()

    def _open_pairing(self) -> None:
        try:
            response = self.client.request({"t": "pair_open"})
            if not response.get("ok"):
                self.pair_details.setText(response.get("error", "Pairing unavailable"))
                return
            self.pair_details.setText(
                f"{response.get('host', 'IP unavailable')}:{response.get('port')}  "
                f"PIN {response.get('pin', 'unavailable')}"
            )
            self.pair_image.clear()
            try:
                import qrcode
                image = qrcode.make(response.get("uri", ""))
                buffer = io.BytesIO()
                image.save(buffer, format="PNG")
                pixmap = QPixmap()
                pixmap.loadFromData(QByteArray(buffer.getvalue()), "PNG")
                if not pixmap.isNull():
                    self.pair_image.setPixmap(
                        pixmap.scaled(90, 90, Qt.AspectRatioMode.KeepAspectRatio)
                    )
            except ImportError:
                self.pair_image.setText("QR unavailable; type the address and PIN above.")
        except (OSError, ValueError) as exc:
            self.pair_details.setText(f"Pairing unavailable: {exc}")

    def _refresh_media(self) -> None:
        if self.pages.currentIndex() != 2:
            return
        try:
            response = self.client.request({"t": "now"})
            self._observe_track(response)
            title = response.get("title", "")
            artist = response.get("artist", "")
            self.now_title.setText(f"{title}\n{artist}".strip() or "Nothing playing")
            source = response.get("source")
            self.now_source.setText(
                source.rsplit(".", 1)[-1] if isinstance(source, str) else ""
            )
            duration = response.get("dur")
            position = response.get("pos")
            if (isinstance(duration, int) and not isinstance(duration, bool)
                    and duration > 0):
                self.now_seek.setRange(0, duration)
                self.now_seek.setValue(
                    max(0, min(duration, position))
                    if isinstance(position, int) and not isinstance(position, bool)
                    else 0
                )
                self.now_seek.setEnabled(True)
            else:
                self.now_seek.setRange(0, 0)
                self.now_seek.setEnabled(False)
            volume = response.get("vol")
            if isinstance(volume, int) and not isinstance(volume, bool):
                self.now_volume.setValue(max(0, min(100, volume)))
            art = response.get("art")
            self.now_art.clear()
            if isinstance(art, str):
                pixmap = QPixmap()
                try:
                    art_bytes = base64.b64decode(art, validate=True)
                    if len(art_bytes) > 30_720:
                        art_bytes = b""
                    pixmap.loadFromData(art_bytes)
                except (ValueError, TypeError):
                    art_bytes = b""
                    pixmap = QPixmap()
                if not pixmap.isNull():
                    self.now_art.setPixmap(
                        pixmap.scaled(72, 72, Qt.AspectRatioMode.KeepAspectRatio)
                    )
                    accent = dominant_accent(art_bytes)
                    if accent:
                        self.now_art.setStyleSheet(
                            f"border: 2px solid {accent}; border-radius: 8px;"
                        )
                else:
                    self.now_art.setStyleSheet("")
            else:
                self.now_art.setStyleSheet("")
        except (OSError, ValueError):
            self.now_title.setText("Media unavailable")

    def _island_run_scene(self, scene_id: str) -> None:
        try:
            response = self.client.request({
                "t": "desk", "a": "scene", "id": scene_id,
            })
            if response.get("ok") is not True:
                self.tool_page.setToolTip(
                    response.get("error", "Scene command unavailable")
                )
        except (OSError, ValueError):
            self.tool_page.setToolTip("Scene command unavailable")

    def _seek(self) -> None:
        try:
            response = self.client.request({
                "t": "media", "a": "seek", "pos": self.now_seek.value(),
            })
            if response.get("ok"):
                return
        except (OSError, ValueError):
            pass
        self.now_title.setText("Seeking unavailable")

    def _set_volume(self) -> None:
        try:
            response = self.client.request({
                "t": "media", "vol": self.now_volume.value(),
            })
            if response.get("ok"):
                return
        except (OSError, ValueError):
            pass
        self.now_title.setText("Volume control unavailable")

    def _refresh_widgets(self) -> None:
        if self.pages.currentIndex() == 3:
            try:
                response = self.client.request({"t": "widgets"})
                if response.get("ok"):
                    self.widget_summary.setText(
                        f"{datetime.now().strftime('%a %b %d  %H:%M:%S')}  |  "
                        f"CPU {response.get('cpu', '--')}%  "
                        f"RAM {response.get('ram', '--')}%  "
                        f"GPU {response.get('gpu', '--')}%  "
                        f"Battery {response.get('battery', '--')}%  "
                        f"Network "
                        f"{'online' if response.get('network') is True else 'offline' if response.get('network') is False else '--'}"
                    )
            except (OSError, ValueError):
                self.widget_summary.setText("Widgets unavailable")
        now = time.monotonic()
        finished = self._timers.pop_finished(now)
        if finished:
            if self.pages.currentIndex() == 3:
                self._refresh_productivity_lists()
            if self._peek.start(
                now, self._pointer_activity.is_active(now)
            ):
                self._show_peek()
        if self.pages.currentIndex() == 3:
            self._update_stopwatch_label()
            self.timer_list.clear()
            for label, remaining in self._timers.remaining(now):
                self.timer_list.addItem(f"{label}: {remaining}s")

    def _add_timer(self) -> None:
        self._timers.add(self.timer_seconds.value(), self.timer_label.text())
        self._refresh_widgets()

    def _add_note(self) -> None:
        if self._productivity.add_note(self.note_entry.text()):
            self.note_entry.clear()
            self._refresh_productivity_lists()

    def _add_todo(self) -> None:
        if self._productivity.add_todo(self.todo_entry.text()):
            self.todo_entry.clear()
            self._refresh_productivity_lists()

    def _refresh_productivity_lists(self) -> None:
        self.note_list.clear()
        self.note_list.addItems(self._productivity.notes)
        self.todo_list.blockSignals(True)
        self.todo_list.clear()
        for todo in self._productivity.todos:
            item = QListWidgetItem(todo["text"])
            item.setData(Qt.ItemDataRole.UserRole, todo["id"])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked if todo["done"] else Qt.CheckState.Unchecked
            )
            self.todo_list.addItem(item)
        self.todo_list.blockSignals(False)

    def _set_clipboard_history(self, enabled: bool) -> None:
        self._clipboard_history.enabled = enabled
        self.settings.set("clipboard_history_enabled", enabled)
        self.settings.save()
        if not enabled:
            self._clipboard_history.clear()
        self._refresh_clipboard_list()

    def _poll_clipboard(self, settings: dict) -> None:
        enabled = settings.get("clipboard_history_enabled") is True
        if self._clipboard_history.enabled != enabled:
            self._clipboard_history.enabled = enabled
            if not enabled:
                self._clipboard_history.clear()
                self._refresh_clipboard_list()
        if not enabled:
            return
        try:
            text = read_clipboard_text(server_config.CLIP_MAX_CHARS)
        except (OSError, RuntimeError, ValueError) as exc:
            self.clipboard_list.setToolTip(f"Clipboard history unavailable: {exc}")
            return
        if text is not None and self._clipboard_history.add(text):
            self._refresh_clipboard_list()

    def _refresh_clipboard_list(self) -> None:
        self.clipboard_list.clear()
        self.clipboard_list.addItems(self._clipboard_history.items)

    def _clear_clipboard(self) -> None:
        self._clipboard_history.clear()
        self._refresh_clipboard_list()

    def _copy_clipboard_item(self) -> None:
        item = self.clipboard_list.currentItem()
        if item is None:
            return
        try:
            QApplication.clipboard().setText(item.text())
        except RuntimeError as exc:
            self.clipboard_list.setToolTip(f"Clipboard unavailable: {exc}")

    def _add_shelf_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Add files to Shelf")
        for path in paths:
            self._shelf.add(path)
        self._refresh_shelf()

    def _refresh_shelf(self) -> None:
        self.shelf_list.clear()
        self.shelf_list.addItems(self._shelf.paths)

    def _open_shelf_file(self) -> None:
        item = self.shelf_list.currentItem()
        if item is None:
            return
        if not launcher_api.open_path(item.text()):
            self.shelf_list.setToolTip("File is unavailable or could not be opened.")

    def _remove_shelf_file(self) -> None:
        item = self.shelf_list.currentItem()
        if item is not None:
            self._shelf.remove(item.text())
            self._refresh_shelf()

    def _search_apps(self, query: str) -> None:
        self.launcher_list.clear()
        entries = self._apps.list_apps()
        targets = {
            entry["name"]: f"app:{entry['id']}"
            for entry in entries
        }
        targets.update(self._launcher.start_menu_shortcuts())
        for name, app_id in self._launcher.search(query, targets):
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, app_id)
            self.launcher_list.addItem(item)
        result = self._launcher.calculate(query)
        if result is not None:
            item = QListWidgetItem(f"{query} = {result}")
            item.setData(Qt.ItemDataRole.UserRole, None)
            self.launcher_list.addItem(item)

    def _launch_app_item(self, item: QListWidgetItem) -> None:
        target = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(target, str):
            return
        if target.startswith("app:"):
            succeeded = self._apps.launch(target[4:])
        else:
            succeeded = launcher_api.open_path(target)
        if not succeeded:
            self.launcher_list.setToolTip("The configured app could not be opened.")

    def _calculate(self) -> None:
        result = self._launcher.calculate(self.calculator_entry.text())
        self.calculator_result.setText(
            str(result) if result is not None else "Invalid calculation"
        )

    def _toggle_stopwatch(self) -> None:
        if self._stopwatch.is_running:
            self._stopwatch.pause()
        else:
            self._stopwatch.start()
        self._update_stopwatch_label()

    def _reset_stopwatch(self) -> None:
        self._stopwatch.reset()
        self._update_stopwatch_label()

    def _update_stopwatch_label(self) -> None:
        elapsed = int(self._stopwatch.elapsed())
        minutes, seconds = divmod(elapsed, 60)
        self.stopwatch_label.setText(f"{minutes:02d}:{seconds:02d}")

    def _observe_track(self, response: dict) -> None:
        now = time.monotonic()
        self._pointer_activity.observe(response.get("move_packets"), now)
        track_id = response.get("track_id")
        if not isinstance(track_id, str):
            return
        if self._current_track is not None and track_id != self._current_track:
            if self._peek.start(now, self._pointer_activity.is_active(now)):
                self._show_peek()
        self._current_track = track_id

    def _todo_changed(self, item: QListWidgetItem) -> None:
        todo_id = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(todo_id, str):
            self._productivity.set_todo_done(
                todo_id, item.checkState() == Qt.CheckState.Checked
            )

    def _media(self, action: str) -> None:
        try:
            self.client.request({"t": "media", "a": action})
            self._refresh_media()
        except (OSError, ValueError):
            self.now_title.setText("Media unavailable")

    def _sync_visibility(self) -> None:
        if self._closed:
            return
        settings = self.settings.load()
        self._sync_position(settings)
        self._poll_clipboard(settings)
        if settings.get("island_enabled", True):
            if not self.isVisible():
                self.show()
            return
        if self.pages.currentIndex() == 1:
            try:
                self.client.request({"t": "pair_close"})
            except (OSError, ValueError):
                pass
        self.hide()

    def _sync_position(self, settings: dict | None = None) -> None:
        settings = settings or self.settings.load()
        position = settings.get("island_position", "top_center")
        offset = settings.get("island_offset_dp", 8)
        state = (position, offset)
        if state == self._position_settings:
            return
        self._position_settings = state
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        rect = screen.availableGeometry()
        offset = max(0, int(offset)) if isinstance(offset, int) else 8
        x = rect.center().x() - self.width() // 2
        y = rect.top() + offset
        if position == "top_left":
            x = rect.left() + offset
        elif position == "top_right":
            x = rect.right() - self.width() + 1 - offset
        elif position == "bottom_center":
            y = rect.bottom() - self.height() + 1 - offset
        self.move(x, y)

    def closeEvent(self, event) -> None:
        self._closed = True
        if self.pages.currentIndex() == 1:
            try:
                self.client.request({"t": "pair_close"})
            except (OSError, ValueError):
                pass
        super().closeEvent(event)

def run(island: bool = False, page: str | None = None) -> int:
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(True)
    window = IslandWindow() if island else StudioWindow(page)
    if not island or window.settings.load().get("island_enabled", True):
        window.show()
    return app.exec()
