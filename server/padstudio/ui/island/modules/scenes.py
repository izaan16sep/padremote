from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPalette, QPen
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...kit.empty_state import EmptyState
from ...metrics import (
    ISLAND_HIT,
    ISLAND_PAGE_HEIGHTS,
    ISLAND_SCENES_COMMAND_TIMEOUT_MS,
    ISLAND_SCENES_SPINNER_MS,
    ISLAND_SCENES_SPINNER_SIZE,
    ISLAND_SCENES_SPINNER_STEP_DEG,
    ISLAND_SCENES_SPINNER_WIDTH,
    ISLAND_SCENES_STATE_POLL_MS,
    ISLAND_SCENES_STRIP_HEIGHT,
)
from ...services.models import Snapshot
from ...services.studio_command_client import StudioCommandClient
from ...strings import text


_TOGGLE_KEYS = (
    "dark_mode", "desktop_icons", "taskbar_autohide",
    "wallpaper_paused", "mute",
)


class _SpinnerButton(QPushButton):
    def __init__(self, label: str, parent=None) -> None:
        super().__init__(label, parent)
        self.busy = False
        self._angle = 0
        self.setFixedHeight(ISLAND_HIT)
        self.setAccessibleName(label)
        self.setAccessibleDescription(label)

    def set_busy(self, busy: bool) -> None:
        self.busy = bool(busy)
        self.setEnabled(not self.busy)
        self.setAccessibleDescription(
            text("island_scenes_waiting") if self.busy else self.text()
        )
        self.update()

    def advance(self) -> None:
        self._angle = (
            self._angle + ISLAND_SCENES_SPINNER_STEP_DEG
        ) % 360
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if not self.busy:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = self.palette().color(QPalette.ColorRole.Highlight)
        painter.setPen(QPen(color, ISLAND_SCENES_SPINNER_WIDTH))
        size = ISLAND_SCENES_SPINNER_SIZE
        rect = QRectF(
            self.width() - size - 6,
            (self.height() - size) / 2,
            size,
            size,
        )
        painter.drawArc(rect, self._angle * 16, 270 * 16)


class ScenesModule(QWidget):
    """Scene chips and desktop quick controls through the K10 channel (M40)."""

    open_studio_requested = Signal()

    def __init__(
        self,
        parent=None,
        *,
        client=None,
        command_timeout_ms: int = ISLAND_SCENES_COMMAND_TIMEOUT_MS,
        state_interval_ms: int = ISLAND_SCENES_STATE_POLL_MS,
    ) -> None:
        super().__init__(parent)
        self.client = client or StudioCommandClient(parent=self)
        self._command_timeout_ms = max(1, int(command_timeout_ms))
        self._online: bool | None = None
        self._state_pending = False
        self._state_token: object | None = None
        self._refresh_after_state = False
        self._scenes: list[dict[str, str]] = []
        self._scene_signature: tuple = ()
        self._toggles = {key: False for key in _TOGGLE_KEYS}
        self._volume: int | None = None
        self._pending: dict[object, dict] = {}
        self.scene_buttons: dict[str, _SpinnerButton] = {}
        self.toggles: dict[str, _SpinnerButton] = {}
        self._action_buttons: dict[str, _SpinnerButton] = {}

        self.loading_label = QLabel(text("island_scenes_loading"), self)
        self.loading_label.setProperty("role", "muted")
        self.loading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.off_state = EmptyState(
            text("island_scenes_off_title"),
            text("island_scenes_off_description"),
            self,
        )
        self.open_studio_button = QPushButton(
            text("island_scenes_open_background"), self.off_state,
        )
        self.open_studio_button.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
        self.open_studio_button.setAccessibleName(
            self.open_studio_button.text()
        )
        self.open_studio_button.clicked.connect(
            self.open_studio_requested.emit
        )
        self.off_state.layout().addWidget(self.open_studio_button)

        self.content = QWidget(self)
        content_layout = QVBoxLayout(self.content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(4)

        self.scene_scroll = QScrollArea(self.content)
        self.scene_scroll.setWidgetResizable(True)
        self.scene_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scene_scroll.setFixedHeight(ISLAND_SCENES_STRIP_HEIGHT)
        self.scene_scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.scene_container = QWidget()
        self.scene_layout = QHBoxLayout(self.scene_container)
        self.scene_layout.setContentsMargins(0, 0, 0, 0)
        self.scene_layout.setSpacing(4)
        self.scene_layout.addStretch(1)
        self.scene_scroll.setWidget(self.scene_container)
        content_layout.addWidget(self.scene_scroll)
        self.empty_scenes = EmptyState(
            text("island_scenes_empty_title"),
            text("island_scenes_empty_description"),
            self.content,
        )
        content_layout.addWidget(self.empty_scenes)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(4)
        for row, col, key, label_key in (
            (0, 0, "dark_mode", "island_scenes_dark_mode"),
            (0, 1, "desktop_icons", "island_scenes_desktop_icons"),
            (1, 0, "taskbar_autohide", "island_scenes_taskbar_autohide"),
            (1, 1, "wallpaper_paused", "island_scenes_wallpaper_pause"),
        ):
            button = _SpinnerButton(text(label_key), self.content)
            button.setCheckable(True)
            button.clicked.connect(
                lambda checked=False, selected=key:
                self._toggle_clicked(selected, checked)
            )
            self.toggles[key] = button
            self._action_buttons[key] = button
            grid.addWidget(button, row, col)
        mute = _SpinnerButton(text("island_scenes_mute"), self.content)
        mute.setCheckable(True)
        mute.clicked.connect(
            lambda checked=False: self._toggle_clicked("mute", checked)
        )
        self.toggles["mute"] = mute
        self._action_buttons["mute"] = mute
        grid.addWidget(mute, 2, 0)
        volume_row = QHBoxLayout()
        volume_row.setContentsMargins(0, 0, 0, 0)
        volume_row.setSpacing(4)
        self.volume_down = _SpinnerButton(
            text("island_scenes_volume_down"), self.content,
        )
        self.volume_up = _SpinnerButton(
            text("island_scenes_volume_up"), self.content,
        )
        self.volume_down.clicked.connect(
            lambda: self._volume_clicked(-5)
        )
        self.volume_up.clicked.connect(lambda: self._volume_clicked(5))
        self._action_buttons["volume:-5"] = self.volume_down
        self._action_buttons["volume:5"] = self.volume_up
        self.volume_label = QLabel(
            text("island_scenes_volume_unavailable"), self.content,
        )
        self.volume_label.setProperty("role", "muted")
        volume_row.addWidget(self.volume_down)
        volume_row.addWidget(self.volume_up)
        volume_row.addWidget(self.volume_label, 1)
        grid.addLayout(volume_row, 2, 1)
        content_layout.addLayout(grid)

        self.error_label = QLabel(self.content)
        self.error_label.setAccessibleName(text("island_scenes_status"))
        self.error_label.setWordWrap(True)
        self.error_label.setProperty("role", "warning")
        self.error_label.hide()
        content_layout.addWidget(self.error_label)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(self.loading_label, 1)
        layout.addWidget(self.off_state, 1)
        layout.addWidget(self.content, 1)

        self.state_timer = QTimer(self)
        self.state_timer.setInterval(max(1, int(state_interval_ms)))
        self.state_timer.timeout.connect(self._poll_state)
        self.spinner_timer = QTimer(self)
        self.spinner_timer.setInterval(ISLAND_SCENES_SPINNER_MS)
        self.spinner_timer.timeout.connect(self._advance_spinners)
        self._render_mode()

    def preferred_height(self) -> int:
        return ISLAND_PAGE_HEIGHTS["scenes"]

    def glance(self) -> tuple[str, int, str]:
        return text("island_module_scenes"), 0, text("island_scenes_icon")

    def update_snapshot(self, _snapshot: Snapshot) -> None:
        return None

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self.state_timer.isActive():
            self.state_timer.start()
        if any(state["button"].busy for state in self._pending.values()):
            self.spinner_timer.start()
        self._poll_state()

    def hideEvent(self, event) -> None:
        self.state_timer.stop()
        self.spinner_timer.stop()
        super().hideEvent(event)

    def stop(self) -> None:
        self.state_timer.stop()
        self.spinner_timer.stop()
        self._state_token = None
        for state in list(self._pending.values()):
            state["timer"].stop()
            state["button"].set_busy(False)
        self._pending.clear()
        cancel = getattr(self.client, "cancel_all", None)
        if callable(cancel):
            cancel()

    def _poll_state(self) -> None:
        if not self.isVisible() or self._state_pending:
            return
        self._state_pending = True
        token = object()
        self._state_token = token

        def done(response, token=token) -> None:
            if token is not self._state_token:
                return
            self._state_pending = False
            if not self.isVisible():
                return
            self._state_response(response)
            if self._refresh_after_state:
                self._refresh_after_state = False
                self._poll_state()

        self.client.request({"c": "state"}, done)

    def _state_response(self, response: object) -> None:
        if (
            not isinstance(response, dict)
            or response.get("unavailable") is True
            or response.get("timeout") is True
        ):
            self._online = False
            self._render_mode()
            return
        if response.get("ok") is not True:
            message = str(
                response.get("msg") or response.get("error") or ""
            )
            if self._online is not True:
                self._online = False
                self._render_mode()
            if message:
                self._show_error(text("island_scenes_state_error").format(
                    message=message,
                ))
            return
        state = (
            response.get("state")
            if isinstance(response.get("state"), dict) else response
        )
        self._apply_state(state)
        self._online = True
        self._clear_error()
        self._render_mode()

    def _apply_state(self, state: dict) -> None:
        scenes = []
        raw_scenes = state.get("scenes")
        if isinstance(raw_scenes, list):
            for item in raw_scenes:
                if isinstance(item, dict) and isinstance(item.get("id"), str):
                    scene_id = item["id"]
                    name = item.get("name")
                    icon = item.get("icon")
                    summary = item.get("summary")
                    scenes.append({
                        "id": scene_id,
                        "name": name if isinstance(name, str) and name else scene_id,
                        "icon": icon if isinstance(icon, str) and icon else "clapperboard",
                        "summary": summary if isinstance(summary, str) else "",
                    })
                elif isinstance(item, str) and item:
                    scenes.append({
                        "id": item, "name": item,
                        "icon": "clapperboard", "summary": "",
                    })
        elif isinstance(state.get("scene_ids"), list):
            for item in state["scene_ids"]:
                if isinstance(item, str) and item:
                    scenes.append({
                        "id": item, "name": item,
                        "icon": "clapperboard", "summary": "",
                    })
        signature = tuple(
            (item["id"], item["name"], item["icon"]) for item in scenes
        )
        if signature != self._scene_signature:
            self._scene_signature = signature
            self._scenes = scenes
            self._render_scenes()
        toggles = state.get("toggles")
        if isinstance(toggles, dict):
            for key in _TOGGLE_KEYS:
                if key in toggles:
                    self._apply_toggle_state(key, toggles[key] is True)
        volume = state.get("volume")
        if isinstance(volume, int) and not isinstance(volume, bool):
            self._volume = max(0, min(100, volume))
        else:
            self._volume = None
        self._render_volume()

    def _render_mode(self) -> None:
        self.loading_label.setVisible(self._online is None)
        self.off_state.setVisible(self._online is False)
        self.content.setVisible(self._online is True)

    def _render_scenes(self) -> None:
        for button in self.scene_buttons.values():
            self._action_buttons.pop(f"scene:{button.property('scene_id')}", None)
            button.hide()
            button.deleteLater()
        self.scene_buttons.clear()
        while self.scene_layout.count():
            self.scene_layout.takeAt(0)
        for scene in self._scenes:
            scene_id = scene["id"]
            button = _SpinnerButton(scene["name"], self.scene_container)
            button.setProperty("scene_id", scene_id)
            button.setToolTip(scene["summary"] or scene["name"])
            button.setAccessibleName(scene["name"])
            button.clicked.connect(
                lambda checked=False, selected=scene_id:
                self._scene_clicked(selected)
            )
            key = f"scene:{scene_id}"
            self.scene_buttons[scene_id] = button
            self._action_buttons[key] = button
            self.scene_layout.addWidget(button)
            if any(
                state["key"] == key for state in self._pending.values()
            ):
                button.set_busy(True)
        self.scene_layout.addStretch(1)
        has_scenes = bool(self._scenes)
        self.scene_scroll.setVisible(has_scenes)
        self.empty_scenes.setVisible(not has_scenes)

    def _apply_toggle_state(self, key: str, value: bool) -> None:
        self._toggles[key] = bool(value)
        button = self.toggles[key]
        button.setChecked(bool(value))
        if key == "wallpaper_paused":
            label = text(
                "island_scenes_wallpaper_play" if value
                else "island_scenes_wallpaper_pause"
            )
            button.setText(label)
            button.setAccessibleName(label)
        elif key == "mute":
            label = text(
                "island_scenes_unmute" if value else "island_scenes_mute"
            )
            button.setText(label)
            button.setAccessibleName(label)

    def _render_volume(self) -> None:
        self.volume_label.setText(
            text("island_scenes_volume").format(value=self._volume)
            if self._volume is not None
            else text("island_scenes_volume_unavailable")
        )

    def _scene_clicked(self, scene_id: str) -> None:
        scene = next(
            (item for item in self._scenes if item["id"] == scene_id),
            None,
        )
        name = scene["name"] if scene else scene_id
        self._send_action(
            f"scene:{scene_id}",
            {"c": "scene", "id": scene_id},
            f"apply {name}",
        )

    def _toggle_clicked(self, key: str, checked: bool) -> None:
        previous = not checked
        actions = {
            "dark_mode": (
                "turn on Dark mode" if checked else "turn off Dark mode"
            ),
            "desktop_icons": (
                "show desktop icons" if checked else "hide desktop icons"
            ),
            "taskbar_autohide": (
                "turn on taskbar auto-hide" if checked
                else "turn off taskbar auto-hide"
            ),
            "wallpaper_paused": (
                "pause wallpaper" if checked else "play wallpaper"
            ),
            "mute": "mute" if checked else "unmute",
        }
        self._apply_toggle_state(key, checked)
        self._send_action(
            key,
            {"c": "toggle", "id": key, "v": 1 if checked else 0},
            actions[key],
            revert=lambda: self._apply_toggle_state(key, previous),
        )

    def _volume_clicked(self, step: int) -> None:
        self._send_action(
            f"volume:{step}",
            {"c": "volume", "step": step},
            "turn volume down" if step < 0 else "turn volume up",
        )

    def _send_action(
        self, key: str, command: dict, action: str, *, revert=None,
    ) -> None:
        if any(state["key"] == key for state in self._pending.values()):
            return
        if self._online is not True:
            self._show_error(text("island_scenes_offline_error"))
            if revert is not None:
                revert()
            return
        self._clear_error()
        token = object()
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.setInterval(self._command_timeout_ms)
        button = self._action_buttons.get(key)
        if button is not None:
            button.set_busy(True)
        state = {
            "key": key,
            "button": button,
            "timer": timer,
            "action": action,
            "revert": revert,
        }
        self._pending[token] = state
        timer.timeout.connect(
            lambda token=token: self._finish_action(
                token, {"ok": False, "timeout": True},
            )
        )
        timer.start()
        if button is not None and not self.spinner_timer.isActive():
            self.spinner_timer.start()

        def done(response, token=token) -> None:
            self._finish_action(token, response)

        self.client.request(command, done)

    def _finish_action(self, token: object, response: object) -> None:
        state = self._pending.pop(token, None)
        if state is None:
            return
        state["timer"].stop()
        state["timer"].deleteLater()
        button = state["button"]
        if button is not None:
            button.set_busy(False)
        if not any(item["button"] is not None and item["button"].busy
                   for item in self._pending.values()):
            self.spinner_timer.stop()
        if isinstance(response, dict) and response.get("ok") is True:
            self._clear_error()
            if self._state_pending:
                self._refresh_after_state = True
            else:
                self._poll_state()
            return
        revert = state["revert"]
        if revert is not None:
            revert()
        if not isinstance(response, dict):
            message = text("island_scenes_offline_error")
        elif response.get("timeout") is True:
            message = text("island_scenes_timeout_error")
        elif response.get("unavailable") is True:
            message = text("island_scenes_offline_error")
        else:
            message = str(
                response.get("msg")
                or response.get("error")
                or "Studio couldn't complete that action."
            )
        self._show_error(text("island_scenes_action_failed").format(
            action=state["action"], message=message,
        ))

    def _show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.setAccessibleName(message)
        self.error_label.show()

    def _clear_error(self) -> None:
        self.error_label.clear()
        self.error_label.hide()

    def _advance_spinners(self) -> None:
        for button in self._action_buttons.values():
            if button.busy:
                button.advance()
