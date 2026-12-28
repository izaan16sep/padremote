from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QVBoxLayout,
    QWidget,
)

from ...core.scenes import (
    BUILTIN_SCENES, SCENE_ACTIONS, Scene, SceneStep, validate_scene,
)
from ...core.tool_manager import EXECUTABLES
from ..kit.icon import Icon
from ..metrics import ICON_SIZE
from ..shell.pages import Page


_ACTION_LABELS = {
    "look": "Look",
    "wallpaper": "Wallpaper",
    "theme": "Windows theme",
    "desktop_icons": "Desktop icons",
    "taskbar": "Taskbar",
    "island_profile": "Island profile",
    "tool": "Tool start/stop",
    "performance": "Performance mode",
    "island": "Island show/hide",
}


class SceneEditorDialog(QDialog):
    def __init__(
        self, scene, look_library, wallpaper_library, profile_store, parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit scene" if scene else "New scene")
        self.setProperty("role", "background")
        self.look_library = look_library
        self.wallpaper_library = wallpaper_library
        self.profile_store = profile_store
        self._scene = scene

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.scene_id = QLineEdit(scene.id if scene else "")
        self.scene_id.setReadOnly(scene is not None and scene.id in {
            item.id for item in BUILTIN_SCENES
        })
        self.name = QLineEdit(scene.name if scene else "")
        self.icon_name = QComboBox()
        icon_directory = Path(__file__).resolve().parents[2] / "data" / "icons"
        for path in sorted(icon_directory.glob("*.svg")):
            self.icon_name.addItem(path.stem, path.stem)
        icon_index = self.icon_name.findData(
            scene.icon if scene else "clapperboard"
        )
        if icon_index >= 0:
            self.icon_name.setCurrentIndex(icon_index)
        self.summary = QLineEdit(scene.summary if scene else "")
        form.addRow("Scene ID", self.scene_id)
        form.addRow("Name", self.name)
        form.addRow("Lucide icon ID", self.icon_name)
        form.addRow("Summary", self.summary)
        layout.addLayout(form)

        self.step_list = QListWidget()
        for step in scene.steps if scene else ():
            self._append_step(step.action, step.value)
        layout.addWidget(QLabel("Steps"))
        layout.addWidget(self.step_list)
        step_form = QHBoxLayout()
        self.action = QComboBox()
        for action in sorted(SCENE_ACTIONS):
            if action in _ACTION_LABELS:
                self.action.addItem(_ACTION_LABELS[action], action)
        self.action.currentIndexChanged.connect(self._refresh_values)
        self.step_value = QComboBox()
        add_step = QPushButton("Add step")
        add_step.clicked.connect(self._add_step)
        remove_step = QPushButton("Remove selected")
        remove_step.clicked.connect(self._remove_step)
        step_form.addWidget(self.action, 2)
        step_form.addWidget(self.step_value, 2)
        step_form.addWidget(add_step)
        step_form.addWidget(remove_step)
        layout.addLayout(step_form)

        layout.addWidget(QLabel("Triggers"))
        self.trigger_list = QListWidget()
        for trigger in scene.triggers if scene else ():
            self._append_trigger(trigger.kind, trigger.value)
        layout.addWidget(self.trigger_list)
        trigger_form = QHBoxLayout()
        self.trigger_kind = QComboBox()
        model = QStandardItemModel(self.trigger_kind)
        for kind, label in (
            ("time", "Time"),
            ("process", "App starts"),
            ("phone", "Phone connection"),
            ("power", "Power source"),
            ("idle", "Idle"),
        ):
            item = QStandardItem(label)
            item.setData(kind, Qt.ItemDataRole.UserRole)
            if kind not in {"time", "process"}:
                item.setEnabled(False)
                item.setToolTip(
                    "This trigger is disabled because Studio has no reliable "
                    "source for this signal yet."
                )
            model.appendRow(item)
        self.trigger_kind.setModel(model)
        self.trigger_value = QLineEdit()
        self.trigger_value.setPlaceholderText("22:00 or game.exe")
        add_trigger = QPushButton("Add trigger")
        add_trigger.clicked.connect(self._add_trigger)
        remove_trigger = QPushButton("Remove selected")
        remove_trigger.clicked.connect(self._remove_trigger)
        trigger_form.addWidget(self.trigger_kind)
        trigger_form.addWidget(self.trigger_value, 1)
        trigger_form.addWidget(add_trigger)
        trigger_form.addWidget(remove_trigger)
        layout.addLayout(trigger_form)

        self.on_error = QComboBox()
        self.on_error.addItem("Roll back if a step fails", "rollback")
        self.on_error.addItem("Continue after a failed step", "continue")
        if scene:
            self.on_error.setCurrentIndex(
                self.on_error.findData(scene.on_error)
            )
        form.addRow("On error", self.on_error)
        self._refresh_values()

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel,
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def scene(self) -> Scene:
        steps = tuple(
            SceneStep(*item.data(Qt.ItemDataRole.UserRole))
            for index in range(self.step_list.count())
            if (item := self.step_list.item(index)) is not None
        )
        triggers = []
        from ...core.triggers import Trigger
        for index in range(self.trigger_list.count()):
            item = self.trigger_list.item(index)
            kind, value = item.data(Qt.ItemDataRole.UserRole)
            triggers.append(Trigger(
                f"{self.scene_id.text()}:{kind}:{value}",
                kind,
                value,
                self.scene_id.text(),
            ))
        return validate_scene({
            "schema": 1,
            "id": self.scene_id.text().strip(),
            "name": self.name.text().strip(),
            "icon": self.icon_name.currentData(),
            "summary": self.summary.text().strip(),
            "steps": [
                {"action": item.action, "value": item.value}
                for item in steps
            ],
            "triggers": [
                {"id": item.id, "kind": item.kind, "value": item.value}
                for item in triggers
            ],
            "on_error": self.on_error.currentData(),
        })

    def _refresh_values(self, *_args) -> None:
        action = self.action.currentData()
        current = self.step_value.currentData()
        self.step_value.clear()
        choices = {
            "look": [(item.id, item.name) for item in self.look_library.list()],
            "wallpaper": [
                (item.id, item.name) for item in self.wallpaper_library.list()
            ],
            "theme": [("light", "Light"), ("dark", "Dark")],
            "desktop_icons": [("true", "Show"), ("false", "Hide")],
            "taskbar": [("true", "Show"), ("false", "Hide")],
            "island_profile": [
                (item["id"], item["name"]) for item in self.profile_store.list()
            ],
            "tool": [
                ({"id": tool_id, "action": action_name},
                 f"{action_name.title()} {tool_id.replace('_', ' ')}")
                for tool_id in EXECUTABLES
                for action_name in ("start", "stop")
            ],
            "performance": [("true", "On"), ("false", "Off")],
            "island": [("show", "Show"), ("hide", "Hide")],
        }.get(action, [])
        for value, label in choices:
            self.step_value.addItem(label, value)
        if current is not None:
            index = self.step_value.findData(current)
            if index >= 0:
                self.step_value.setCurrentIndex(index)

    def _append_step(self, action: str, value: object) -> None:
        label = _ACTION_LABELS.get(action, action)
        if isinstance(value, dict):
            label = f"{label}: {value.get('action')} {value.get('id')}"
        else:
            label = f"{label}: {value}"
        item = QListWidgetItem(label)
        item.setData(Qt.ItemDataRole.UserRole, (action, value))
        self.step_list.addItem(item)

    def _add_step(self) -> None:
        value = self.step_value.currentData()
        if value is not None:
            self._append_step(self.action.currentData(), value)

    def _remove_step(self) -> None:
        row = self.step_list.currentRow()
        if row >= 0:
            self.step_list.takeItem(row)

    def _append_trigger(self, kind: str, value: str) -> None:
        item = QListWidgetItem(f"{kind.title()}: {value}")
        item.setData(Qt.ItemDataRole.UserRole, (kind, value))
        self.trigger_list.addItem(item)

    def _add_trigger(self) -> None:
        kind = self.trigger_kind.currentData()
        value = self.trigger_value.text().strip()
        if kind in {"time", "process"} and value:
            self._append_trigger(kind, value)
            self.trigger_value.clear()

    def _remove_trigger(self) -> None:
        row = self.trigger_list.currentRow()
        if row >= 0:
            self.trigger_list.takeItem(row)

    def _accept(self) -> None:
        try:
            self.scene()
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid scene", str(exc))
            return
        self.accept()


class ScenesPage(Page):
    def __init__(
        self, scene_store, profile_store, look_library, wallpaper_library,
        theme_manager, settings, apply_scene, on_changed, status=None,
        scene_jitter=None, parent=None,
    ) -> None:
        super().__init__("scenes", parent)
        self.scene_store = scene_store
        self.profile_store = profile_store
        self.look_library = look_library
        self.wallpaper_library = wallpaper_library
        self.theme_manager = theme_manager
        self.settings = settings
        self.apply_scene = apply_scene
        self.on_changed = on_changed
        self.status = status or QLabel()
        self.status.setWordWrap(True)
        self.layout().addWidget(self.status)
        if scene_jitter is not None:
            self.layout().addWidget(scene_jitter)

        self.profiles = QComboBox()
        save_profile = QPushButton("Save current Island settings as profile")
        save_profile.clicked.connect(self._save_profile)
        apply_profile = QPushButton("Apply profile")
        apply_profile.clicked.connect(self._apply_profile)
        delete_profile = QPushButton("Delete profile")
        delete_profile.clicked.connect(self._delete_profile)
        export_profile = QPushButton("Export profile")
        export_profile.clicked.connect(self._export_profile)
        import_profile = QPushButton("Import profile")
        import_profile.clicked.connect(self._import_profile)
        profile_row = QHBoxLayout()
        profile_row.addWidget(self.profiles, 1)
        for button in (apply_profile, delete_profile, export_profile, import_profile):
            profile_row.addWidget(button)
        self.layout().addWidget(save_profile)
        self.layout().addLayout(profile_row)

        self.new_scene = QPushButton("New scene")
        self.new_scene.clicked.connect(self._new_scene)
        self.layout().addWidget(self.new_scene, alignment=Qt.AlignmentFlag.AlignLeft)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        self.cards = QWidget()
        self.cards.setProperty("role", "background")
        self.cards_layout = QVBoxLayout(self.cards)
        self.cards_layout.setContentsMargins(0, 0, 0, 0)
        scroll.setWidget(self.cards)
        self.layout().addWidget(scroll, 1)
        self.refresh()

    def refresh(self) -> None:
        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        for scene in self.scene_store.list():
            self._add_card(scene)
        self.cards_layout.addStretch(1)
        selected = self.profiles.currentData()
        self.profiles.clear()
        for profile in self.profile_store.list():
            self.profiles.addItem(profile["name"], profile["id"])
        if selected is not None:
            index = self.profiles.findData(selected)
            if index >= 0:
                self.profiles.setCurrentIndex(index)

    def _add_card(self, scene: Scene) -> None:
        card = QFrame(self.cards)
        card.setProperty("role", "card")
        card.setObjectName("scene-card")
        row = QHBoxLayout(card)
        row.addWidget(Icon(
            scene.icon, ICON_SIZE, "accent",
            theme_manager=self.theme_manager,
        ))
        text_column = QVBoxLayout()
        title = QLabel(scene.name)
        title.setAccessibleName(scene.name)
        summary = QLabel(scene.summary or "No summary")
        summary.setProperty("role", "muted")
        summary.setWordWrap(False)
        summary.setAccessibleName(scene.summary or "No summary")
        summary.setToolTip(scene.summary or "No summary")
        text_column.addWidget(title)
        text_column.addWidget(summary)
        row.addLayout(text_column, 1)
        apply = QPushButton("Apply")
        apply.clicked.connect(lambda _checked=False, selected=scene: self._apply(selected))
        edit = QPushButton("Edit")
        edit.clicked.connect(lambda _checked=False, selected=scene: self._edit(selected))
        row.addWidget(apply)
        row.addWidget(edit)
        if scene.id not in {item.id for item in BUILTIN_SCENES}:
            delete = QPushButton("Delete")
            delete.clicked.connect(
                lambda _checked=False, selected=scene: self._delete_scene(selected)
            )
            row.addWidget(delete)
        self.cards_layout.addWidget(card)

    def _apply(self, scene: Scene) -> None:
        self.apply_scene(scene)

    def _edit(self, scene: Scene) -> None:
        source = scene
        if scene.id in {item.id for item in BUILTIN_SCENES}:
            source = Scene(
                f"{scene.id}-copy", f"{scene.name} copy", scene.steps,
                scene.icon, scene.summary, scene.triggers, scene.on_error,
            )
        dialog = SceneEditorDialog(
            source, self.look_library, self.wallpaper_library,
            self.profile_store, self,
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                self.scene_store.save(dialog.scene())
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, "Could not save scene", str(exc))
                return
            self.on_changed()
            self.refresh()

    def _new_scene(self) -> None:
        dialog = SceneEditorDialog(
            None, self.look_library, self.wallpaper_library,
            self.profile_store, self,
        )
        dialog.scene_id.setText("new-scene")
        if dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                self.scene_store.save(dialog.scene())
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, "Could not save scene", str(exc))
                return
            self.on_changed()
            self.refresh()

    def _delete_scene(self, scene: Scene) -> None:
        if self.scene_store.delete(scene.id):
            self.on_changed()
            self.refresh()

    def _save_profile(self) -> None:
        name, accepted = QInputDialog.getText(self, "Island profile", "Profile name")
        if not accepted:
            return
        try:
            self.profile_store.save_current(
                self.settings, name,
            )
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Could not save profile", str(exc))
            return
        self.refresh()

    def _apply_profile(self) -> None:
        profile_id = self.profiles.currentData()
        if profile_id and self.profile_store.apply(
            profile_id, self.settings,
        ):
            self.status.setText("Island profile applied.")

    def _delete_profile(self) -> None:
        profile_id = self.profiles.currentData()
        if profile_id and self.profile_store.delete(profile_id):
            self.refresh()

    def _export_profile(self) -> None:
        profile_id = self.profiles.currentData()
        if not profile_id:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Island profile", f"{profile_id}.json", "JSON (*.json)",
        )
        if path:
            try:
                self.profile_store.export_file(profile_id, path)
            except (OSError, ValueError, KeyError) as exc:
                QMessageBox.warning(self, "Profile export failed", str(exc))

    def _import_profile(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Import Island profile", "", "JSON (*.json)",
        )
        if path:
            try:
                self.profile_store.import_file(path)
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, "Profile import failed", str(exc))
                return
            self.refresh()
