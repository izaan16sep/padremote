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
    QApplication, QColorDialog, QFileDialog, QHBoxLayout, QLabel, QMainWindow,
    QMenu, QMessageBox, QPushButton, QSlider, QSpinBox, QStackedWidget,
    QSystemTrayIcon, QVBoxLayout, QWidget,
)

from ..native.guarded import create_native_settings
from ..core.catalog import ToolCatalog
from ..core.runner import Runner
from ..core.scenes import SceneExecutor, SceneStore
from ..core.island_profiles import IslandProfileStore
from ..core.studio_commands import StudioCommandDispatcher
from ..core.studio_lifecycle import BackgroundExitMonitor
from ..core.studio_server import StudioCommandServer, send_studio_command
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
    ICON_SIZE, STUDIO_BACKGROUND_POLL_MS, STUDIO_DEFAULT_HEIGHT,
    STUDIO_DEFAULT_WIDTH, STUDIO_POLL_MS,
    STUDIO_MIN_HEIGHT, STUDIO_MIN_WIDTH,
)
from ..ui.theme_manager import ThemeManager
from ..ui.pages.scenes import ScenesPage
from ..ui.pages.settings import SettingsPage
from ..ui.kit.icon import make_icon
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

class StudioWindow(QMainWindow):
    def __init__(
        self, initial_page: str | None = None, background: bool = False,
        *, audio_backend=None,
    ) -> None:
        super().__init__()
        self._audio_backend = audio_backend
        self.setWindowTitle(text("app_title"))
        self.resize(
            STUDIO_DEFAULT_WIDTH, STUDIO_DEFAULT_HEIGHT,
        )
        self.setMinimumSize(
            STUDIO_MIN_WIDTH, STUDIO_MIN_HEIGHT,
        )
        settings = SettingsStore(server_config.SETTINGS_PATH)
        self.settings = settings
        self._background_running = background
        self._quit_requested = False
        self._shutdown_complete = False
        self.tray = None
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
        self.native_recovery_error = str(recovery_error or "")
        widgets_placeholder = QLabel("Clock, battery, network, CPU and RAM widgets")
        self.scene_status = QLabel("Choose a scene to apply.")
        self.scene_jitter = QLabel("Jitter: no packets")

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

        self.scene_store = SceneStore(server_config.STUDIO_SCENES_PATH)
        self.profile_store = IslandProfileStore(server_config.ISLAND_PROFILES_PATH)
        self._scene_history: dict[str, list[object]] = {}
        self._scene_native_applied: set[str] = set()
        self.scene_executor = SceneExecutor({
            "theme": self._scene_theme,
            "desktop_icons": self._scene_desktop_icons,
            "wallpaper_pause": self._scene_wallpaper_pause,
            "wallpaper": self._scene_wallpaper,
            "taskbar": self._scene_taskbar,
            "island_profile": self._scene_island_profile,
            "look": self._scene_look,
            "tool": self._scene_tool,
            "performance": self._scene_performance,
            "island": self._scene_island,
        })
        self._reload_scene_triggers()

        self.hub_worker = IpcWorker(client)
        self.hub = Hub(self.hub_worker)
        self.phone_worker = IpcWorker(client)
        self.phone_worker.result.connect(self._handle_phone_poll_response)
        self._studio_status_pending = False
        self._studio_command_pending = False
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
            "scenes": self._create_scenes_page,
            "settings": self._create_settings_page,
            "tools": self._create_tools_page,
            "wallpapers": self._create_wallpapers_page,
            "widgets": lambda: LegacyPage("widgets", widgets_placeholder),
        }
        self.shell = StudioShell(
            self.settings, self.hub, self.theme_manager,
            page_factories, initial_page,
        )
        self.setCentralWidget(self.shell)
        # The island page is the heaviest to construct (~200-300 ms); build
        # it at startup so the first navigation stays snappy (C12), matching
        # the tools and wallpapers preloads below.
        self.shell.router.preload("island")
        self.shell.router.preload("tools")
        self.shell.router.preload("wallpapers")
        self._restore_studio_geometry()
        self.desk_timer = QTimer(self)
        self.desk_timer.timeout.connect(self._poll_phone_command)
        self._background_monitor = BackgroundExitMonitor()
        self._background_request_pending = False
        self._background_worker = None
        self.background_timer = QTimer(self)
        self.background_timer.setInterval(STUDIO_BACKGROUND_POLL_MS)
        self.background_timer.timeout.connect(self._check_background_server)
        dispatcher = StudioCommandDispatcher(
            self.scene_store, self.look_library, self.profile_store,
            self._execute_studio_command,
        )
        self.command_server = StudioCommandServer(dispatcher, parent=self)
        self.instance_primary = self.command_server.listen()
        if not self.instance_primary:
            QTimer.singleShot(0, self._activate_existing_instance)

    def _create_scenes_page(self):
        return ScenesPage(
            self.scene_store, self.profile_store, self.look_library,
            self.wallpaper_library, self.theme_manager, self.settings,
            self._run_scene, self._reload_scene_triggers,
            status=self.scene_status, scene_jitter=self.scene_jitter,
        )

    def _create_settings_page(self):
        self.settings_page = SettingsPage(
            self.settings, self._check_for_update,
            lambda status: self._export_diagnostics(self.settings, status),
            self._set_island_autostart,
        )
        return self.settings_page

    def _activate_existing_instance(self) -> None:
        result = send_studio_command({"command": "raise"})
        if not result or result.get("ok") is not True:
            from ..winapi.windowstyle import raise_existing_studio

            raise_existing_studio()
        application = QApplication.instance()
        if application is not None:
            application.quit()

    def _execute_studio_command(
        self, command: str, item_id: str | None, value: object,
    ) -> object:
        if command == "raise":
            if item_id is not None and item_id not in self.shell.router.page_ids:
                return {
                    "ok": False,
                    "error": "Unknown page.",
                    "msg": "Unknown page.",
                }
            self._show_studio()
            if item_id is not None:
                self.shell.navigate(item_id)
            return True
        if command == "quit":
            self._request_quit()
            return True
        if command == "state":
            return self._studio_command_state()
        if command == "volume":
            return self._studio_volume_step(value)
        if command == "scene":
            scene = self.scene_store.get(item_id)
            if scene is None:
                return {"ok": False, "error": "Unknown scene."}
            self._run_scene(scene)
            return {
                "ok": self.scene_status.text().startswith(
                    f"{scene.name} scene applied."
                ),
                "message": self.scene_status.text(),
            }
        if command == "look":
            result = self._apply_look(item_id)
            return {"ok": result, "error": "" if result else "Could not apply look."}
        if command == "profile":
            result = self.profile_store.apply(item_id, self.settings)
            return {
                "ok": result,
                "error": "" if result else "Could not apply Island profile.",
            }
        if command == "toggle":
            if item_id in {"island", "island_visible"}:
                self.settings.set("island_enabled", value)
                self.settings.save()
                return True
            if item_id == "dark_mode":
                return self._scene_theme("dark" if value else "light")
            if item_id == "desktop_icons":
                return self._scene_desktop_icons("true" if value else "false")
            if item_id in {"taskbar_hide", "taskbar_autohide"}:
                return self._scene_taskbar("false" if value else "true")
            if item_id in {"wallpaper_pause", "wallpaper_paused"}:
                return self._scene_wallpaper_pause(
                    "true" if value else "false"
                )
            if item_id == "mute":
                self.phone_worker.request({
                    "t": "media", "a": "mute", "v": value,
                })
                return {"ok": True, "queued": True, "msg": "Mute update queued."}
        return {"ok": False, "error": "Command is not available.", "msg": "Command is not available."}

    def _studio_command_state(self) -> dict:
        audio = self._studio_audio_sample()
        scene_list = self.scene_store.list()
        scenes = [{
            "id": scene.id,
            "name": scene.name,
            "icon": scene.icon,
            "summary": scene.summary,
        } for scene in scene_list]
        toggles = {
            "dark_mode": self._read_native_dark_mode(),
            "desktop_icons": self._read_native_bool("desktop_icons", False),
            "taskbar_autohide": not self._read_native_bool("taskbar", True),
            "wallpaper_paused": self.settings.get("wallpaper_paused") is True,
            "mute": bool(audio[1]) if audio is not None else False,
            "island_visible": self.settings.get("island_enabled") is True,
        }
        state = {
            "visible": bool(self.isVisible())
            if callable(getattr(self, "isVisible", None)) else False,
            "island_enabled": self.settings.get("island_enabled") is True,
            "scene_ids": [scene.id for scene in scene_list],
            "scenes": scenes,
            "look_id": self.settings.get("look_id"),
            "profile_ids": [
                profile["id"] for profile in self.profile_store.list()
            ],
            "toggles": toggles,
            "volume": audio[0] if audio is not None else None,
        }
        return {"ok": True, "msg": "Ready.", "state": state, **state}

    def _read_native_bool(self, key: str, default: bool) -> bool:
        if not getattr(self, "native_settings_ready", False):
            return default
        try:
            return bool(self.native_settings.read(key))
        except Exception:
            return default

    def _read_native_dark_mode(self) -> bool:
        if not getattr(self, "native_settings_ready", False):
            return False
        try:
            values = self.native_settings.read("theme")
        except Exception:
            return False
        if not isinstance(values, dict):
            return False
        value = values.get("AppsUseLightTheme")
        if isinstance(value, int) and not isinstance(value, bool):
            return value == 0
        return False

    def _studio_audio_backend(self):
        backend = getattr(self, "_audio_backend", None)
        if backend is None:
            try:
                from padserver.media import WindowsMediaBackend
                backend = WindowsMediaBackend()
            except Exception:
                backend = None
            self._audio_backend = backend
        return backend

    def _studio_audio_sample(self) -> tuple[int, bool] | None:
        backend = self._studio_audio_backend()
        if backend is None:
            return None
        try:
            sample = backend.read_volume_sample()
        except Exception:
            return None
        if (
            not isinstance(sample, (tuple, list))
            or len(sample) < 2
            or isinstance(sample[0], bool)
            or not isinstance(sample[0], int)
        ):
            return None
        return max(0, min(100, sample[0])), bool(sample[1])

    def _studio_volume_step(self, step: object) -> dict:
        if (
            isinstance(step, bool)
            or not isinstance(step, int)
            or step not in {-5, 5}
        ):
            return {
                "ok": False,
                "error": "Volume step must be -5 or 5.",
                "msg": "Volume step must be -5 or 5.",
            }
        sample = self._studio_audio_sample()
        if sample is None:
            message = "PC volume isn't available."
            return {"ok": False, "error": message, "msg": message}
        backend = self._studio_audio_backend()
        target = max(0, min(100, sample[0] + step))
        try:
            applied = bool(backend.set_volume(target))
        except Exception:
            applied = False
        if not applied:
            message = "PC volume could not be changed."
            return {"ok": False, "error": message, "msg": message}
        message = f"Volume set to {target}%."
        return {"ok": True, "msg": message, "volume": target}

    def _show_studio(self) -> None:
        self._background_running = False
        application = QApplication.instance()
        if application is not None:
            application.setQuitOnLastWindowClosed(True)
        self.background_timer.stop()
        if self._background_worker is not None:
            self._background_worker.stop()
            self._background_worker = None
        self.show()
        self.raise_()
        self.activateWindow()
        if self.tray is not None:
            self.tray.hide()

    def start_background(self) -> None:
        self._background_running = True
        application = QApplication.instance()
        if application is not None:
            application.setQuitOnLastWindowClosed(False)
        if self.tray is None:
            self.tray = QSystemTrayIcon(self)
            theme = self.theme_manager.theme
            self.tray.setIcon(make_icon(
                "clapperboard", ICON_SIZE,
                theme.colors["muted"], theme.colors["accent"],
            ))
            menu = QMenu()
            open_action = menu.addAction("Open padstudio")
            open_action.triggered.connect(self._show_studio)
            menu.addSeparator()
            quit_action = menu.addAction("Quit PadRemote Studio")
            quit_action.triggered.connect(self._request_quit)
            self.tray.setContextMenu(menu)
            self.tray.setToolTip("PadRemote Studio")
        self.tray.show()
        if self._background_worker is None:
            self._background_worker = IpcWorker(self.ipc)
            self._background_worker.result.connect(
                self._background_status_received
            )
        self.background_timer.start()
        self.desk_timer.start(STUDIO_POLL_MS)

    def _check_background_server(self) -> None:
        if self._background_worker is None or self._background_request_pending:
            return
        self._background_request_pending = True
        self._background_worker.request({"t": "status"})

    def _background_status_received(self, response: object) -> None:
        self._background_request_pending = False
        reachable = (
            isinstance(response, dict)
            and response.get("ok") is not False
            and "error" not in response
        )
        if self._background_monitor.update(reachable, time.monotonic()):
            self._request_quit()

    def _request_quit(self) -> None:
        self._quit_requested = True
        self.close()
        application = QApplication.instance()
        if application is not None:
            application.quit()

    def _create_tools_page(self):
        from ..ui.pages.tools import ToolsPage

        self.tools_page = ToolsPage(
            self.settings, self.theme_manager,
            tool_manager=self.tool_manager, slot_model=self.slots,
            winget=self.winget,
        )
        self.tools_page.open_settings_requested.connect(self._open_tool_settings)
        self.tool_rows = self.tools_page.tool_rows
        return self.tools_page

    def _open_tool_settings(self, tool_id: str) -> None:
        if tool_id == "padremote_island":
            self.shell.navigate("island")
            return
        catalog = ToolCatalog(
            Path(__file__).resolve().parent.parent / "data" / "tools.json"
        ).load()
        name = next(
            (item.get("name", tool_id) for item in catalog if item.get("id") == tool_id),
            tool_id,
        )
        QMessageBox.information(
            self, name, text("tool_settings_hint").format(tool=name),
        )

    def _create_wallpapers_page(self):
        from ..ui.pages.wallpapers import WallpapersPage

        self.wallpapers_page = WallpapersPage(
            self.settings, self.theme_manager,
            native_settings=self.native_settings,
            wallpaper_library=self.wallpaper_library,
            wallpaper_adapter=self.wallpaper_adapter,
            tool_manager=self.tool_manager,
            native_ready=self.native_settings_ready,
            initial_error=self.native_recovery_error,
            slideshow_timer=self.slideshow_timer,
            on_restore_native=self._restore_native_settings,
            on_choose_wallpaper=self._choose_wallpaper,
            on_choose_accent=self._choose_accent,
            on_slideshow_enabled=self._set_slideshow_enabled,
        )
        self.native_status = self.wallpapers_page.status_label
        self.native_setting_controls = self.wallpapers_page.native_setting_controls
        self.slideshow_enabled = self.wallpapers_page.slideshow_enabled
        self.slideshow_interval = self.wallpapers_page.slideshow_interval
        if self.settings.get("slideshow_enabled") is True:
            self._set_slideshow_enabled(True)
        return self.wallpapers_page

    def _set_island_autostart(self, enabled: bool) -> None:
        self._save_setting(self.settings, "island_autostart", enabled)
        executable = Path(sys.executable)
        try:
            set_island_autostart(enabled, executable)
        except (OSError, RuntimeError, KeyError) as exc:
            status = getattr(self, "settings_page", None)
            if status is not None:
                status.diagnostics_status.setText(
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
        wallpapers_page = getattr(self, "wallpapers_page", None)
        if wallpapers_page is not None:
            wallpapers_page.native_settings_ready = True
        for control in self.native_setting_controls:
            control.setEnabled(True)
        self.native_status.setText("Previous Windows settings restored.")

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
            wallpapers_page = getattr(self, "wallpapers_page", None)
            if wallpapers_page is not None:
                wallpapers_page.thumb_grid.set_current(wallpaper.id)

    def _run_scene(self, scene) -> None:
        self.scene_error = ""
        self._scene_history.clear()
        self._scene_native_applied.clear()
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

    def _reload_scene_triggers(self) -> None:
        triggers = [
            Trigger(
                f"{scene.id}:{trigger.id}", trigger.kind,
                trigger.value, scene.id,
            )
            for scene in self.scene_store.list()
            for trigger in scene.triggers
        ]
        self.trigger_engine.replace(triggers)
        self._fired_triggers.clear()

    def _scene_history_push(self, key: str, values: object) -> None:
        self._scene_history.setdefault(key, []).append(values)

    def _scene_history_pop(self, key: str):
        history = self._scene_history.get(key, [])
        if not history:
            return None
        return history.pop()

    def _scene_theme(self, value: str | None) -> bool:
        if value is None:
            if "theme" not in self._scene_native_applied:
                return True
            self._scene_native_applied.discard("theme")
            return self.native_settings.restore("theme")
        if value not in {"dark", "light"} or not self.native_settings_ready:
            return False
        applied = self.native_settings.apply("theme", value == "dark")
        if applied:
            self._scene_native_applied.add("theme")
        return applied

    def _scene_desktop_icons(self, value: str | None) -> bool:
        if value is None:
            if "desktop_icons" not in self._scene_native_applied:
                return True
            self._scene_native_applied.discard("desktop_icons")
            return self.native_settings.restore("desktop_icons")
        if value not in {"true", "false"} or not self.native_settings_ready:
            return False
        applied = self.native_settings.apply(
            "desktop_icons", value == "true",
        )
        if applied:
            self._scene_native_applied.add("desktop_icons")
        return applied

    def _scene_wallpaper_pause(self, value: str | None) -> bool:
        if value is None:
            previous = self._scene_history_pop("wallpaper_pause")
            if previous is None:
                return True
            action = "pause" if previous else "play"
        else:
            if value not in {"true", "false"}:
                return False
            previous = self.settings.get("wallpaper_paused") is True
            action = "pause" if value == "true" else "play"
        result = self.wallpaper_adapter.control(action)
        self.scene_error = result.message
        if result.ok:
            if value is not None:
                self._scene_history_push("wallpaper_pause", previous)
            self._save_setting(self.settings, "wallpaper_paused", action == "pause")
        return result.ok

    def _scene_wallpaper(self, value: str | None) -> bool:
        if value is None:
            previous_id = self._scene_history_pop("wallpaper")
            restored = True
            if "wallpaper" in self._scene_native_applied:
                self._scene_native_applied.discard("wallpaper")
                restored = self.native_settings.restore("wallpaper")
            if previous_id is not None:
                self._save_setting(self.settings, "wallpaper_current_id", previous_id)
            return restored
        if not isinstance(value, str):
            return False
        wallpaper = self.wallpaper_library.find(value)
        if wallpaper is None:
            self.scene_error = "Unknown wallpaper."
            return False
        try:
            applied = self.native_settings.apply("wallpaper", str(wallpaper.path))
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            self.scene_error = str(exc)
            return False
        if applied:
            self._scene_history_push(
                "wallpaper", self.settings.get("wallpaper_current_id"),
            )
            self._scene_native_applied.add("wallpaper")
            self._save_setting(self.settings, "wallpaper_current_id", wallpaper.id)
        return applied

    def _scene_taskbar(self, value: str | None) -> bool:
        if value is None:
            if "taskbar" not in self._scene_native_applied:
                return True
            self._scene_native_applied.discard("taskbar")
            return self.native_settings.restore("taskbar")
        if value not in {"true", "false"} or not self.native_settings_ready:
            return False
        applied = self.native_settings.apply("taskbar", value == "true")
        if applied:
            self._scene_native_applied.add("taskbar")
        return applied

    def _scene_island_profile(self, value: str | None) -> bool:
        if value is None:
            previous = self._scene_history_pop("island_profile")
            if previous is None:
                return True
            self.settings.update_atomically(previous)
            return True
        profile = self.profile_store.get(value) if isinstance(value, str) else None
        if profile is None:
            self.scene_error = "Unknown Island profile."
            return False
        previous = {
            key: self.settings.get(key)
            for key in profile["settings"]
        }
        self._scene_history_push("island_profile", previous)
        return self.profile_store.apply(value, self.settings)

    def _apply_look(self, look_id: str | None) -> bool:
        if not isinstance(look_id, str):
            return False
        if look_id not in {look.id for look in self.look_library.list()}:
            return False
        result = self.theme_manager.apply(look_id, Overrides())
        if result.rejected:
            return False
        self.settings.update_atomically({
            "look_id": look_id,
            "look_accent": None,
            "look_material": None,
            "look_roundness": None,
            "look_accent_source": None,
        })
        return True

    def _scene_look(self, value: str | None) -> bool:
        if value is None:
            previous = self._scene_history_pop("look")
            if previous is None:
                return True
            settings_values, look_id = previous
            result = self.theme_manager.apply(look_id, Overrides(
                accent=settings_values["look_accent"],
                material=settings_values["look_material"],
                roundness=settings_values["look_roundness"],
            ))
            if result.rejected:
                return False
            self.settings.update_atomically(settings_values)
            return True
        previous = {
            key: self.settings.get(key)
            for key in (
                "look_id", "look_accent", "look_accent_source",
                "look_material", "look_roundness",
            )
        }
        previous_id = previous["look_id"]
        self._scene_history_push("look", (previous, previous_id))
        if not self._apply_look(value):
            self.scene_error = f"Could not apply look {value}."
            return False
        return True

    def _scene_tool(self, value) -> bool:
        if value is None:
            previous = self._scene_history_pop("tool")
            if previous is None:
                return True
            tool_id, was_running = previous
            result = (
                self.tool_manager.start(tool_id)
                if was_running
                else self.tool_manager.stop(tool_id)
            )
            return result[0]
        if (
            not isinstance(value, dict)
            or value.get("id") not in EXECUTABLES
            or value.get("action") not in {"start", "stop"}
        ):
            return False
        tool_id = value["id"]
        was_running = self.tool_manager.is_running(tool_id)
        result = (
            self.tool_manager.start(tool_id)
            if value["action"] == "start"
            else self.tool_manager.stop(tool_id)
        )
        if result[0]:
            self._scene_history_push("tool", (tool_id, was_running))
        else:
            self.scene_error = result[1]
        return result[0]

    def _scene_performance(self, value: str | None) -> bool:
        if value is None:
            previous = self._scene_history_pop("performance")
            if previous is None:
                return True
            self._save_setting(self.settings, "performance_mode", previous)
            return True
        if value not in {"true", "false"}:
            return False
        self._scene_history_push(
            "performance", self.settings.get("performance_mode"),
        )
        self._save_setting(self.settings, "performance_mode", value == "true")
        return True

    def _scene_island(self, value: str | None) -> bool:
        if value is None:
            previous = self._scene_history_pop("island")
            if previous is None:
                return True
            self._save_setting(self.settings, "island_enabled", previous)
            return True
        if value not in {"show", "hide"}:
            return False
        self._scene_history_push(
            "island", self.settings.get("island_enabled"),
        )
        self._save_setting(self.settings, "island_enabled", value == "show")
        return True

    def _add_time_trigger(self, time_value: str, scene_id: str) -> None:
        try:
            datetime.strptime(time_value, "%H:%M")
        except ValueError:
            self.scene_status.setText("Time trigger must use HH:MM.")
            return
        self.trigger_engine.add(
            Trigger(f"{scene_id}:time:{time_value}", "time", time_value, scene_id)
        )
        self.scene_status.setText(f"Time trigger added for {time_value}.")

    def _add_process_trigger(self, executable: str, scene_id: str) -> None:
        if not executable or "\\" in executable or "/" in executable:
            self.scene_status.setText("App trigger requires a plain executable name.")
            return
        self.trigger_engine.add(
            Trigger(
                f"{scene_id}:process:{executable.lower()}",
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
                (item for item in self.scene_store.list()
                 if item.id == trigger.scene_id),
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
                    (item for item in self.scene_store.list()
                     if item.id == trigger.scene_id),
                    None,
                )
                if scene is not None:
                    self._run_scene(scene)
            else:
                self._fired_triggers.discard(trigger.id)

    def closeEvent(self, event) -> None:
        if not self._quit_requested:
            mode = self.settings.get("studio_background")
            if mode == "yes":
                event.ignore()
                self.start_background()
                self.hide()
                return
            if mode == "ask" and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
                prompt = QMessageBox(self)
                prompt.setWindowTitle("PadRemote Studio")
                prompt.setText(
                    "Keep PadRemote Studio running in the background…?"
                )
                keep = prompt.addButton(
                    "Keep running", QMessageBox.ButtonRole.AcceptRole,
                )
                quit_now = prompt.addButton(
                    "Quit", QMessageBox.ButtonRole.DestructiveRole,
                )
                dont_ask = prompt.addButton(
                    "Don't ask again", QMessageBox.ButtonRole.RejectRole,
                )
                prompt.exec()
                clicked = prompt.clickedButton()
                if clicked is keep:
                    self._save_setting(self.settings, "studio_background", "yes")
                    event.ignore()
                    self.start_background()
                    self.hide()
                    return
                if clicked is dont_ask:
                    self._save_setting(self.settings, "studio_background", "no")
                elif clicked is not quit_now:
                    event.ignore()
                    return
        self._shutdown_controller()
        event.accept()
        super().closeEvent(event)

    def _shutdown_controller(self) -> None:
        if self._shutdown_complete:
            return
        self._shutdown_complete = True
        self.desk_timer.stop()
        self.slideshow_timer.stop()
        self.background_timer.stop()
        if self._background_worker is not None:
            self._background_worker.stop()
            self._background_worker = None
        self.command_server.close()
        if self.tray is not None:
            self.tray.hide()
        self.shell.router.hide_current()
        if getattr(self, "wallpapers_page", None) is not None:
            self.wallpapers_page.shutdown()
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

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.hub.show()
        if not self.desk_timer.isActive():
            self.desk_timer.start(STUDIO_POLL_MS)
        apply_dark_title_bar(self)

    def hideEvent(self, event) -> None:
        self.hub.hide()
        if self._background_running:
            if not self.desk_timer.isActive():
                self.desk_timer.start(STUDIO_POLL_MS)
        else:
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
        if not self._studio_status_pending:
            self._studio_status_pending = True
            self.phone_worker.request({"t": "status"})
        if not self._studio_command_pending:
            self._studio_command_pending = True
            self.phone_worker.request({"t": "studio_poll"})

    def _handle_phone_poll_response(self, response: object) -> None:
        if not isinstance(response, dict):
            return
        kind = response.get("t")
        if kind == "status":
            self._studio_status_pending = False
            jitter = response.get("jitter_p99_ms")
            if isinstance(jitter, (int, float)) and not isinstance(jitter, bool):
                self.smooth_guard.enabled = (
                    self.settings.get("smooth_guard_enabled") is True
                )
                self.scene_jitter.setText(
                    self.smooth_guard.readout(float(jitter))
                )
            return
        if kind not in {"desk_command", "idle", "studio_poll"}:
            return
        self._studio_command_pending = False
        if kind != "desk_command":
            return
        request_id = response.get("request_id")
        ok, message = self._execute_phone_command(response)
        self.phone_worker.request({
            "t": "studio_result",
            "request_id": request_id,
            "ok": ok,
            "msg": message,
        })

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
            tools_page = getattr(self, "tools_page", None)
            if tools_page is not None:
                tools_page.refresh_status()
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
            scene = self.scene_store.get(item_id)
            if scene is None:
                return False, "Unknown scene"
            self._run_scene(scene)
            succeeded = self.scene_status.text().startswith(f"{scene.name} scene applied.")
            return succeeded, self.scene_status.text()
        if action == "toggle" and item_id == "mute":
            value = command.get("v")
            self.phone_worker.request({
                "t": "media", "a": "mute", "v": value,
            })
            return True, "PC mute update queued"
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
                wallpapers_page = getattr(self, "wallpapers_page", None)
                if wallpapers_page is not None:
                    wallpapers_page.thumb_grid.set_current(wallpaper.id)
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
