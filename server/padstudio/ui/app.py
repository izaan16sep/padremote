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

from .status_label import StatusLabel
from .studio import StudioWindow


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
