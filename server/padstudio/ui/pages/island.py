from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...core.theme.model import Theme
from ..island.preview import IslandPreview
from ..kit.segmented import SegmentedControl
from ..kit.settings_row import SettingsRow
from ..kit.slider import Slider
from ..kit.toggle import Toggle
from ..metrics import ISLAND_PEEK_SIZE
from ..strings import text
from ..shell.pages import Page


class IslandPage(Page):
    def __init__(self, settings, theme_manager, parent=None) -> None:
        super().__init__("island", parent)
        self.settings = settings
        self.theme_manager = theme_manager
        self._syncing = False

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setAccessibleName(text("island_title"))
        content = QWidget()
        content.setProperty("role", "background")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(8)
        scroll.setWidget(content)
        self.layout().addWidget(scroll)

        preview_row = QWidget(content)
        preview_layout = QVBoxLayout(preview_row)
        preview_layout.setContentsMargins(16, 12, 16, 12)
        self.preview = IslandPreview(theme_manager, preview_row)
        self.preview.setFixedSize(*ISLAND_PEEK_SIZE)
        preview_layout.addWidget(
            self.preview, 0, Qt.AlignmentFlag.AlignHCenter,
        )
        content_layout.addWidget(preview_row)

        self.visible_toggle = self._toggle_row(
            content_layout,
            "island_show_title",
            "island_show_description",
            "island_enabled",
        )
        self.position = self._label_row(
            content_layout,
            "island_position",
            "island_position_description",
            "Top centre",
        )
        self.horizontal = self._slider_row(
            content_layout,
            "island_horizontal_offset",
            "island_horizontal_offset_description",
            "island_horizontal_offset_dp",
            -400,
            400,
        )
        self.scale = self._slider_row(
            content_layout,
            "island_size",
            "island_size_description",
            "island_scale",
            75,
            150,
        )
        self.idle = self._segmented_row(
            content_layout,
            "island_idle_style",
            "island_idle_style_description",
            ("island_compact", "island_minimal"),
            ("compact", "minimal"),
            self.settings.get("island_idle_style"),
        )
        self.open_on = self._segmented_row(
            content_layout,
            "island_open_with",
            "island_open_with_description",
            ("island_click", "island_hover"),
            ("click", "hover"),
            self.settings.get("island_open_on"),
        )
        self.hover = self._slider_row(
            content_layout,
            "island_hover_delay",
            "island_hover_delay_description",
            "island_hover_delay_ms",
            0,
            500,
        )
        self.hover_row.setVisible(
            self.settings.get("island_open_on") == "hover"
        )
        self.open_on.group.buttonClicked.connect(self._open_on_changed)
        self.hover.valueChanged.connect(
            lambda value: self._save("island_hover_delay_ms", value)
        )
        self.reduce_motion = self._segmented_row(
            content_layout,
            "island_reduce_motion",
            "island_reduce_motion_description",
            ("island_motion_system", "island_motion_on", "island_motion_off"),
            ("system", "on", "off"),
            self.settings.get("ui_reduce_motion"),
        )
        self._build_modules(content_layout)
        self.theme_manager.theme_changed.connect(self._sync_preview)
        self._sync_preview(self.theme_manager.theme)

    def _toggle_row(self, layout, title_key, description_key, setting_key):
        row = SettingsRow(
            text(title_key), text(description_key), self,
        )
        toggle = Toggle(text(title_key), row)
        toggle.setChecked(self.settings.get(setting_key) is True)
        toggle.toggled.connect(
            lambda value: self._save(setting_key, bool(value))
        )
        row.layout().addWidget(toggle)
        layout.addWidget(row)
        return toggle

    def _label_row(self, layout, title_key, description_key, value):
        row = SettingsRow(
            text(title_key), text(description_key), self,
        )
        label = QLabel(value)
        label.setAccessibleName(value)
        row.layout().addWidget(label)
        layout.addWidget(row)
        return label

    def _slider_row(
        self, layout, title_key, description_key, setting_key, minimum, maximum,
    ):
        row = SettingsRow(
            text(title_key), text(description_key), self,
        )
        slider = Slider(row)
        slider.setRange(minimum, maximum)
        value = self.settings.get(setting_key)
        if isinstance(value, bool) or not isinstance(value, int):
            value = 0 if setting_key == "island_horizontal_offset_dp" else (
                100 if setting_key == "island_scale"
                else 150
            )
        slider.setValue(value)
        slider.setAccessibleName(text(title_key))
        slider.valueChanged.connect(
            lambda selected: self._save(setting_key, int(selected))
        )
        row.layout().addWidget(slider)
        layout.addWidget(row)
        if setting_key == "island_hover_delay_ms":
            self.hover_row = row
        return slider

    def _segmented_row(
        self, layout, title_key, description_key, label_keys, values, selected,
    ):
        row = SettingsRow(
            text(title_key), text(description_key), self,
        )
        row.setMinimumHeight(72)
        control = SegmentedControl([text(key) for key in label_keys], row)
        control.setMinimumHeight(56)
        control.layout().setSpacing(4)
        setting_key = (
            "island_idle_style" if title_key == "island_idle_style"
            else "island_open_on" if title_key == "island_open_with"
            else "ui_reduce_motion"
        )
        for button, value in zip(control.buttons, values):
            button.setChecked(value == selected)
            button.clicked.connect(
                lambda checked=False, selected_value=value:
                self._save(setting_key, selected_value)
            )
        row.layout().addWidget(control)
        layout.addWidget(row)
        return control

    def _build_modules(self, layout) -> None:
        row = SettingsRow(
            text("island_modules"), text("island_modules_description"), self,
        )
        row.setMinimumHeight(196)
        modules = QWidget(row)
        modules_layout = QVBoxLayout(modules)
        modules_layout.setContentsMargins(8, 8, 8, 8)
        modules_layout.setSpacing(8)
        enabled = self.settings.get("island_modules")
        enabled = tuple(
            item for item in enabled
            if item in ("phone", "now", "system")
        ) if isinstance(enabled, list) else ("phone", "now", "system")
        enabled = enabled or ("phone",)
        self.module_rows = []
        for index, module in enumerate(("phone", "now", "system")):
            module_row = QHBoxLayout()
            toggle = Toggle(text(f"island_module_{module}"), modules)
            toggle.setChecked(module in enabled)
            toggle.setAccessibleName(text(f"island_module_{module}"))
            toggle.toggled.connect(
                lambda checked=False, selected=module:
                self._module_toggled(selected, checked)
            )
            module_row.addWidget(toggle)
            module_row.addStretch(1)
            up = QPushButton(text("island_module_up"))
            up.setAccessibleName(
                text("island_module_move_up").format(module=text(f"island_module_{module}"))
            )
            up.setMinimumHeight(28)
            up.clicked.connect(
                lambda checked=False, selected=module: self._move_module(selected, -1)
            )
            down = QPushButton(text("island_module_down"))
            down.setAccessibleName(
                text("island_module_move_down").format(module=text(f"island_module_{module}"))
            )
            down.setMinimumHeight(28)
            down.clicked.connect(
                lambda checked=False, selected=module: self._move_module(selected, 1)
            )
            module_row.addWidget(up)
            module_row.addWidget(down)
            module_rows = getattr(self, "_module_controls", {})
            module_rows[module] = (toggle, up, down)
            setattr(self, "_module_controls", module_rows)
            modules_layout.addLayout(module_row)
        row.layout().addWidget(modules)
        layout.addWidget(row)
        self._order = list(enabled)

    def _open_on_changed(self, _button) -> None:
        value = next(
            value for button, value in zip(
                self.open_on.buttons, ("click", "hover")
            )
            if button.isChecked()
        )
        self.hover_row.setVisible(value == "hover")
        self._save("island_open_on", value)

    def _module_toggled(self, module: str, checked: bool) -> None:
        if checked:
            if module not in self._order:
                self._order.append(module)
        else:
            if len([item for item in self._order if item != module]) == 0:
                controls = getattr(self, "_module_controls", {})
                toggle = controls.get(module, (None, None))[0]
                if toggle is not None:
                    toggle.blockSignals(True)
                    toggle.setChecked(True)
                    toggle.blockSignals(False)
                return
            self._order = [item for item in self._order if item != module]
        self._save("island_modules", list(self._order))

    def _move_module(self, module: str, delta: int) -> None:
        if module not in self._order:
            return
        index = self._order.index(module)
        target = index + delta
        if target < 0 or target >= len(self._order):
            return
        self._order[index], self._order[target] = (
            self._order[target],
            self._order[index],
        )
        self._save("island_modules", list(self._order))

    def _sync_preview(self, _theme: Theme) -> None:
        self.preview.set_content(
            text("looks_demo_track"),
            text("looks_demo_artist"),
            None,
            42000,
            100000,
        )

    def _save(self, key: str, value) -> None:
        self.settings.set(key, value)
        self.settings.save()
