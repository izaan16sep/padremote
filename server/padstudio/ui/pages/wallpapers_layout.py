from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QSizePolicy, QSpinBox, QVBoxLayout,
)

from ..kit.button import Button
from ..kit.focus_ring import install_composite_lineedit_ring
from ..kit.screen_map import ScreenMap
from ..kit.status_chip import StatusChip
from ..kit.thumb_grid import ThumbGrid
from ..kit.toggle import Toggle
from ..metrics import (
    BUTTON_HEIGHT, COMPACT_GAP, SPACING, SLIDESHOW_INTERVAL_MAX_S,
    SLIDESHOW_INTERVAL_MIN_S, WALLPAPER_SCREEN_MAP_WIDTH, WALLPAPER_THUMB_COLUMNS,
)
from ..strings import text


_FIT_OPTIONS = (
    ("fill", "wallpapers_fit_fill"),
    ("fit", "wallpapers_fit_fit"),
    ("stretch", "wallpapers_fit_stretch"),
    ("tile", "wallpapers_fit_tile"),
    ("center", "wallpapers_fit_center"),
    ("span", "wallpapers_fit_span"),
)
_APPEARANCE_BUTTONS = (
    ("wallpapers_dark_mode", "theme", True),
    ("wallpapers_light_mode", "theme", False),
    ("wallpapers_show_icons", "desktop_icons", True),
    ("wallpapers_hide_icons", "desktop_icons", False),
    ("wallpapers_show_taskbar", "taskbar", True),
    ("wallpapers_hide_taskbar", "taskbar", False),
)
_DISPLAY_BUTTONS = (
    ("internal", "wallpapers_internal"),
    ("clone", "wallpapers_clone"),
    ("extend", "wallpapers_extend"),
    ("external", "wallpapers_external"),
)


class WallpapersLayoutMixin:
    """Builds the three M38 Wallpapers cards using theme tokens and metrics."""

    def _card(self, title_value: str) -> tuple[QFrame, QVBoxLayout]:
        box = QFrame(self.content)
        box.setProperty("role", "card")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(SPACING[3], SPACING[2], SPACING[3], SPACING[2])
        layout.setSpacing(COMPACT_GAP)
        header = QLabel(title_value, box)
        header.setAccessibleName(title_value)
        font = QFont(header.font())
        font.setWeight(QFont.Weight.DemiBold)
        header.setFont(font)
        layout.addWidget(header)
        return box, layout

    def _button(self, parent, label: str, callback, *, name: str = "", primary=False):
        button = Button(label, "primary" if primary else "secondary", parent)
        if primary:
            button.setProperty("role", "primary")
        button.setMinimumHeight(BUTTON_HEIGHT)
        button.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        if name:
            button.setObjectName(name)
        button.setAccessibleName(label)
        button.setAccessibleDescription(label)
        button.clicked.connect(lambda _checked=False: callback())
        return button

    def _build_library_card(self, start_worker: bool) -> QFrame:
        box, layout = self._card(text("wallpapers_library_title"))
        self.thumb_grid = ThumbGrid(
            self.theme_manager, box, columns=WALLPAPER_THUMB_COLUMNS,
            start_worker=start_worker,
        )
        self.thumb_grid.setAccessibleDescription(text("wallpapers_library_title"))
        self.thumb_grid.set_current(self.settings.get("wallpaper_current_id") or "")
        self.thumb_grid.selected.connect(self._select_wallpaper)
        layout.addWidget(self.thumb_grid)
        self.library_hint = QLabel("", box)
        self.library_hint.setWordWrap(True)
        self.library_hint.setProperty("role", "muted")
        layout.addWidget(self.library_hint)
        self.reload_library()

        self.choose_wallpaper_button = self._button(
            box, text("wallpapers_choose_button"), self.choose_wallpaper,
            name="wallpapers-choose",
        )
        self._track_native_control(self.choose_wallpaper_button)
        layout.addWidget(self.choose_wallpaper_button, 0, Qt.AlignmentFlag.AlignLeft)

        monitor_label = QLabel(text("wallpapers_monitor_title"), box)
        monitor_label.setAccessibleName(text("wallpapers_monitor_title"))
        layout.addWidget(monitor_label)
        self.screen_map = ScreenMap(
            self.theme_manager, box, monitor_picker=True,
        )
        saved_monitor = self.settings.get("wallpaper_monitor") or "all"
        self.screen_map.set_selected_monitor(saved_monitor)
        self.screen_map.setMaximumWidth(WALLPAPER_SCREEN_MAP_WIDTH)
        self.screen_map.monitorSelected.connect(self._select_monitor)
        layout.addWidget(self.screen_map, 0, Qt.AlignmentFlag.AlignLeft)
        self.all_monitors_button = self._button(
            box, text("wallpapers_monitor_all"),
            lambda: self._select_monitor("all"), name="wallpapers-monitor-all",
        )
        self.all_monitors_button.setAccessibleDescription(text("wallpapers_monitor_description"))
        layout.addWidget(self.all_monitors_button, 0, Qt.AlignmentFlag.AlignLeft)
        monitor_hint = QLabel(text("wallpapers_monitor_hint"), box)
        monitor_hint.setWordWrap(True)
        monitor_hint.setProperty("role", "muted")
        layout.addWidget(monitor_hint)

        fit_row = QHBoxLayout()
        fit_label = QLabel(text("wallpapers_fit_title"), box)
        fit_label.setAccessibleName(text("wallpapers_fit_title"))
        self.fit_mode_combo = QComboBox(box)
        self.fit_mode_combo.setMinimumHeight(BUTTON_HEIGHT)
        for mode, key in _FIT_OPTIONS:
            self.fit_mode_combo.addItem(text(key), mode)
        fit_label.setBuddy(self.fit_mode_combo)
        saved_fit = self.settings.get("wallpaper_fit") or "fill"
        index = max(0, self.fit_mode_combo.findData(saved_fit))
        self.fit_mode_combo.setCurrentIndex(index)
        self.fit_mode_combo.setAccessibleName(text("wallpapers_fit_title"))
        self.fit_mode_combo.setAccessibleDescription(text("wallpapers_fit_title"))
        self.fit_mode_combo.currentIndexChanged.connect(self._apply_fit_mode)
        self._track_native_control(self.fit_mode_combo)
        fit_row.addWidget(fit_label)
        fit_row.addWidget(self.fit_mode_combo, 1)
        layout.addLayout(fit_row)

        slide_row = QHBoxLayout()
        self.slideshow_enabled = Toggle(text("wallpapers_slideshow_enable"), box)
        self.slideshow_enabled.setMinimumHeight(BUTTON_HEIGHT)
        self.slideshow_enabled.setMaximumHeight(BUTTON_HEIGHT)
        self.slideshow_enabled.setAccessibleName(text("wallpapers_slideshow_enable"))
        self.slideshow_enabled.setAccessibleDescription(text("wallpapers_slideshow_card"))
        self.slideshow_enabled.setChecked(self.settings.get("slideshow_enabled") is True)
        self.slideshow_interval = QSpinBox(box)
        self.slideshow_interval.setRange(SLIDESHOW_INTERVAL_MIN_S, SLIDESHOW_INTERVAL_MAX_S)
        self.slideshow_interval.setSuffix(text("wallpapers_interval_suffix"))
        self.slideshow_interval.setMinimumHeight(BUTTON_HEIGHT)
        self.slideshow_interval.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed,
        )
        interval = self.settings.get("slideshow_interval_s")
        self.slideshow_interval.setValue(interval if isinstance(interval, int) and not isinstance(interval, bool) else SLIDESHOW_INTERVAL_MIN_S * 10)
        self.slideshow_interval.setAccessibleName(text("wallpapers_slideshow_interval"))
        self.slideshow_interval.setAccessibleDescription(text("wallpapers_slideshow_card"))
        interval_edit = self.slideshow_interval.lineEdit()
        interval_edit.setObjectName("wallpapers-interval-edit")
        interval_edit.setAccessibleName(text("wallpapers_slideshow_interval"))
        interval_edit.setAccessibleDescription(text("wallpapers_slideshow_card"))
        install_composite_lineedit_ring(interval_edit, self.theme_manager)
        slide_row.addWidget(self.slideshow_enabled, 1)
        slide_row.addWidget(self.slideshow_interval)
        layout.addLayout(slide_row)

        self.slideshow_shuffle = Toggle(text("wallpapers_slideshow_shuffle"), box)
        self.slideshow_shuffle.setMinimumHeight(BUTTON_HEIGHT)
        self.slideshow_shuffle.setMaximumHeight(BUTTON_HEIGHT)
        self.slideshow_shuffle.setEnabled(False)
        self.slideshow_shuffle.setAccessibleName(text("wallpapers_slideshow_shuffle"))
        self.slideshow_shuffle.setAccessibleDescription(text("wallpapers_slideshow_shuffle_unsupported"))
        layout.addWidget(self.slideshow_shuffle)
        shuffle_reason = QLabel(text("wallpapers_slideshow_shuffle_unsupported"), box)
        shuffle_reason.setWordWrap(True)
        shuffle_reason.setProperty("role", "muted")
        layout.addWidget(shuffle_reason)
        return box

    def _build_live_card(self) -> QFrame:
        box, layout = self._card(text("wallpapers_live_card"))
        top = QHBoxLayout()
        self.engine_status_label = QLabel(text("wallpapers_live_not_installed"), box)
        self.engine_status_label.setWordWrap(True)
        self.engine_status_label.setAccessibleName(text("wallpapers_live_card"))
        top.addWidget(self.engine_status_label, 1)
        self.engine_chip = StatusChip("not_installed", self.theme_manager, box)
        top.addWidget(self.engine_chip)
        layout.addLayout(top)

        buttons_row = QHBoxLayout()
        self.wallpaper_pause_button = self._button(
            box, text("wallpapers_live_pause"),
            lambda: self.control_wallpaper("pause"), name="wallpapers-live-pause",
        )
        self.wallpaper_play_button = self._button(
            box, text("wallpapers_live_play"),
            lambda: self.control_wallpaper("play"), name="wallpapers-live-play",
        )
        buttons_row.addWidget(self.wallpaper_pause_button)
        buttons_row.addWidget(self.wallpaper_play_button)
        buttons_row.addStretch(1)
        layout.addLayout(buttons_row)

        self.fullscreen_pause_toggle = Toggle(
            text("wallpapers_live_pause_fullscreen"), box,
        )
        self.fullscreen_pause_toggle.setChecked(self.settings.get("game_mode") is True)
        self.fullscreen_pause_toggle.setAccessibleDescription(text("wallpapers_pause_fullscreen_description"))
        self.fullscreen_pause_toggle.toggled.connect(self._toggle_fullscreen_pause)
        layout.addWidget(self.fullscreen_pause_toggle)
        fs_hint = QLabel(text("wallpapers_pause_fullscreen_description"), box)
        fs_hint.setWordWrap(True)
        fs_hint.setProperty("role", "muted")
        layout.addWidget(fs_hint)

        self.battery_pause_toggle = Toggle(
            text("wallpapers_live_pause_battery"), box,
        )
        self.battery_pause_toggle.setEnabled(False)
        self.battery_pause_toggle.setAccessibleDescription(text("wallpapers_live_pause_battery_unsupported"))
        layout.addWidget(self.battery_pause_toggle)
        battery_hint = QLabel(text("wallpapers_live_pause_battery_unsupported"), box)
        battery_hint.setWordWrap(True)
        battery_hint.setProperty("role", "muted")
        layout.addWidget(battery_hint)
        return box

    def _build_appearance_card(self) -> QFrame:
        box, layout = self._card(text("wallpapers_windows_card"))
        grid_row = QHBoxLayout()
        grid_row.setSpacing(COMPACT_GAP)
        self.appearance_buttons = {}
        for index, (key, setting, value) in enumerate(_APPEARANCE_BUTTONS):
            label = text(key)
            button = self._button(
                box, label, lambda s=setting, v=value: self.apply_native(s, v),
                name=f"wallpapers-native-{index}",
            )
            self.appearance_buttons[(setting, value)] = button
            self._track_native_control(button)
            if index % 2 == 0 and index:
                layout.addLayout(grid_row)
                grid_row = QHBoxLayout()
                grid_row.setSpacing(COMPACT_GAP)
            grid_row.addWidget(button)
        layout.addLayout(grid_row)
        self.accent_button = self._button(
            box, text("wallpapers_choose_accent"), self.choose_accent,
            name="wallpapers-accent",
        )
        self._track_native_control(self.accent_button)
        layout.addWidget(self.accent_button, 0, Qt.AlignmentFlag.AlignLeft)

        self.transparency_label = QLabel(text("wallpapers_transparency_unsupported"), box)
        self.transparency_label.setWordWrap(True)
        self.transparency_label.setProperty("role", "muted")
        layout.addWidget(self.transparency_label)
        self.transparency_toggle = Toggle(text("wallpapers_transparency_title"), box)
        self.transparency_toggle.setEnabled(False)
        self.transparency_toggle.setAccessibleDescription(text("wallpapers_transparency_unsupported"))
        layout.addWidget(self.transparency_toggle)

        self.display_status_label = QLabel(text("wallpapers_display_note"), box)
        self.display_status_label.setWordWrap(True)
        self.display_status_label.setProperty("role", "muted")
        self.display_status_label.setAccessibleName(text("wallpapers_display_note"))
        layout.addWidget(self.display_status_label)
        display_row = QHBoxLayout()
        display_row.setSpacing(COMPACT_GAP)
        self.display_buttons = {}
        for mode, key in _DISPLAY_BUTTONS:
            button = self._button(
                box, text(key), lambda m=mode: self.apply_display_mode(m),
                name=f"wallpapers-display-{mode}",
            )
            self.display_buttons[mode] = button
            self._track_native_control(button)
            display_row.addWidget(button)
        layout.addLayout(display_row)
        self.restore_button = self._button(
            box, text("wallpapers_restore"), self.restore_previous,
            name="wallpapers-restore",
        )
        layout.addWidget(self.restore_button, 0, Qt.AlignmentFlag.AlignLeft)
        return box

    def _track_native_control(self, widget) -> None:
        widget.setEnabled(self.native_settings_ready)
        self.native_setting_controls.append(widget)
