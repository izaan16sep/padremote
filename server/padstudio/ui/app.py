from __future__ import annotations

import sys
import base64
import io
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QComboBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPushButton, QSlider,
    QStackedWidget, QTabWidget, QVBoxLayout, QWidget,
)

from ..native.guarded import create_native_settings
from ..core.catalog import ToolCatalog
from ..core.runner import Runner
from ..core.scenes import BUILTIN_SCENES, SceneExecutor
from ..core.settings import SettingsStore
from ..core.slots import SlotModel
from ..core.tool_manager import EXECUTABLES, ToolManager
from ..core.wallpapers import WallpaperLibrary
from ..adapters.wallpaper_engine import WallpaperEngineAdapter
from ..ipc import IpcClient
from padserver import config as server_config
from ..winapi import window_layouts


class StatusLabel(QLabel):
    def __init__(self, client: IpcClient) -> None:
        super().__init__("Connecting...")
        self.client = client
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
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
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("padstudio")
        self.resize(900, 600)
        settings = SettingsStore(server_config.SETTINGS_PATH)
        self.settings = settings
        client = IpcClient(token_path=server_config.STUDIO_TOKEN_PATH)
        self.ipc = client
        self.tool_manager = ToolManager()
        self.slots = SlotModel()
        self.tool_rows = {}
        self.scene_error = ""
        self.wallpaper_adapter = WallpaperEngineAdapter(Runner())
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
        layout.addWidget(StatusLabel(client))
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
        settings_form.addRow("Island enabled", enabled)
        settings_form.addRow("Position", position)
        settings_form.addRow("Open on", open_on)
        settings_form.addRow("Hide in full screen", hide_fullscreen)
        settings_form.addRow("Allow clipboard text sync to phone", clipboard_sync)
        tabs.addTab(settings_page, "Settings")
        self.setCentralWidget(tabs)
        self.desk_timer = QTimer(self)
        self.desk_timer.timeout.connect(self._poll_phone_command)
        self.desk_timer.start(500)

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

    def closeEvent(self, event) -> None:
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
            modes = {
                "internal": "/internal",
                "clone": "/clone",
                "extend": "/extend",
                "external": "/external",
            }
            try:
                result = Runner().run(["DisplaySwitch.exe", modes[item_id]], timeout=5.0)
            except (OSError, ValueError, KeyError, TimeoutError) as exc:
                return False, f"Display mode unavailable: {exc}"
            return result.returncode == 0, (
                "Display mode changed" if result.returncode == 0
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
        self.setFixedSize(560, 220)
        self.client = IpcClient(token_path=server_config.STUDIO_TOKEN_PATH)
        self.settings = SettingsStore(server_config.SETTINGS_PATH)
        self._closed = False
        self._position_settings = None
        self.status = StatusLabel(self.client)
        self.status.setStyleSheet(
            "background:#202124;color:white;border-radius:24px;"
            "padding:16px;font-size:18px;"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(QLabel("padremote Island"))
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
        self.widget_page = QLabel("Clock, battery, network, CPU and RAM")
        self.widget_page.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tool_page = QLabel("Tool controls are available from the padstudio window.")
        self.tool_page.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.settings_page = QLabel("padstudio Island settings")
        self.settings_page.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for page in (
            status_page,
            self.pair_page,
            self.now_page,
            self.widget_page,
            self.tool_page,
            self.settings_page,
        ):
            self.pages.addWidget(page)
        layout.addWidget(self.pages)
        nav = QHBoxLayout()
        for label, index in (
            ("Status", 0), ("Pair", 1), ("Now", 2),
            ("Widgets", 3), ("Tools", 4), ("Settings", 5),
        ):
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, value=index: self._show_page(value))
            nav.addWidget(button)
        layout.addLayout(nav)
        self.pages.setCurrentIndex(0)
        self.media_timer = QTimer(self)
        self.media_timer.timeout.connect(self._refresh_media)
        self.media_timer.start(1000)
        self.widget_timer = QTimer(self)
        self.widget_timer.timeout.connect(self._refresh_widgets)
        self.widget_timer.start(1000)
        self.visibility_timer = QTimer(self)
        self.visibility_timer.timeout.connect(self._sync_visibility)
        self.visibility_timer.start(1000)
        self._sync_position()

    def _show_page(self, index: int) -> None:
        if self.pages.currentIndex() == 1 and index != 1:
            try:
                self.client.request({"t": "pair_close"})
            except (OSError, ValueError):
                pass
        self.pages.setCurrentIndex(index)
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
            title = response.get("title", "")
            artist = response.get("artist", "")
            self.now_title.setText(f"{title}\n{artist}".strip() or "Nothing playing")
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
                    pixmap.loadFromData(base64.b64decode(art, validate=True))
                except (ValueError, TypeError):
                    pixmap = QPixmap()
                if not pixmap.isNull():
                    self.now_art.setPixmap(
                        pixmap.scaled(72, 72, Qt.AspectRatioMode.KeepAspectRatio)
                    )
        except (OSError, ValueError):
            self.now_title.setText("Media unavailable")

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
        if self.pages.currentIndex() != 3:
            return
        try:
            response = self.client.request({"t": "widgets"})
            if response.get("ok"):
                self.widget_page.setText(
                    f"{datetime.now().strftime('%a %b %d  %H:%M:%S')}  |  "
                    f"CPU {response.get('cpu', '--')}%  "
                    f"RAM {response.get('ram', '--')}%  "
                    f"GPU {response.get('gpu', '--')}%  "
                    f"Battery {response.get('battery', '--')}%  "
                    f"Network "
                    f"{'online' if response.get('network') is True else 'offline' if response.get('network') is False else '--'}"
                )
        except (OSError, ValueError):
            self.widget_page.setText("Widgets unavailable")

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

def run(island: bool = False) -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(True)
    window = IslandWindow() if island else StudioWindow()
    if not island or window.settings.load().get("island_enabled", True):
        window.show()
    return app.exec()
