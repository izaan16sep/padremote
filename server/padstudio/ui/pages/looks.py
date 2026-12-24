from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import (
    QColorDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
    QInputDialog, QLabel, QMessageBox, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

from ...core.theme import dominant
from ...core.theme.generate import generate_from_accent
from ...core.theme.model import Look, Overrides, Theme
from ...native import wallpaper as wallpaper_native
from ..metrics import ISLAND_PEEK_SIZE
from ..strings import text
from ..island.preview import IslandPreview
from ..kit.button import Button
from ..kit.pill import Pill
from ..kit.segmented import SegmentedControl
from ..kit.settings_row import SettingsRow
from ..kit.slider import Slider
from ..kit.swatch_row import SwatchRow
from ..kit.toast import Toast
from ..shell.pages import Page


_ACCENT_SWATCHES = (
    "#f0c264", "#7fb8f5", "#6fd6a8", "#f19ab5", "#b9a2f5",
)
_SETTING_KEYS = (
    "look_id", "look_accent", "look_accent_source",
    "look_material", "look_roundness",
)
_UNSET = object()


class _LookCard(QPushButton):
    def __init__(
        self, look: Look, theme: Theme, selected: bool, focus_accent: str,
    ) -> None:
        title = look.name
        if look.id.startswith("custom-"):
            title = f"{title}\n{text('looks_custom_tag')}"
        super().__init__(title)
        self.look_id = look.id
        self.setCheckable(True)
        self.setChecked(selected)
        self.setAccessibleName(look.name)
        self.setAccessibleDescription(look.description or look.mode)
        self.setMinimumHeight(58)
        self.setToolTip(look.description)
        self.set_look_theme(theme, selected, focus_accent)

    def set_look_theme(
        self, theme: Theme, selected: bool, focus_accent: str,
    ) -> None:
        colors = theme.colors
        border = colors["accent"] if selected else colors["line"]
        self.setStyleSheet(
            "QPushButton {"
            f"background: {colors['surface']}; color: {colors['text']};"
            f"border: 2px solid {border}; border-radius: {theme.shape.medium}px;"
            "text-align: left; padding: 8px;"
            "}"
            f"QPushButton:focus {{ border: 4px solid {focus_accent}; }}"
        )
        self.setMinimumHeight(58)


class _PreviewBanner(QWidget):
    def __init__(self, theme_manager, parent=None) -> None:
        super().__init__(parent)
        self.theme_manager = theme_manager
        self.setAccessibleName(text("looks_preview").format(name=""))
        self.setMinimumHeight(176)
        self.setMaximumHeight(176)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(6)
        layout.addStretch(1)
        self.preview = IslandPreview(theme_manager, self)
        self.preview.setMinimumSize(*ISLAND_PEEK_SIZE)
        layout.addWidget(self.preview, 0, Qt.AlignmentFlag.AlignHCenter)
        footer = QHBoxLayout()
        self.clock = QLabel("9:41")
        self.clock.setAccessibleName(text("looks_preview_clock"))
        footer.addWidget(self.clock)
        footer.addStretch(1)
        self.live = Pill()
        footer.addWidget(self.live)
        layout.addLayout(footer)
        self.theme_manager.theme_changed.connect(self._sync_theme)
        self._sync_theme(theme_manager.theme)

    def _sync_theme(self, theme: Theme) -> None:
        name = text("looks_preview").format(name=theme.name)
        self.live.setText(name)
        self.live.setAccessibleName(name)
        self.clock.setStyleSheet(f"color: {theme.colors['text']};")
        self.update()

    def paintEvent(self, event) -> None:
        del event
        first, second = self.theme_manager.theme.thumb.backdrop
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, QColor(first))
        gradient.setColorAt(1, QColor(second))
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        radius = self.theme_manager.theme.shape.large
        painter.drawRoundedRect(self.rect(), radius, radius)


class LooksPage(Page):
    def __init__(self, settings, theme_manager, parent=None) -> None:
        super().__init__("looks", parent)
        self.settings = settings
        self.theme_manager = theme_manager
        self.library = theme_manager.library
        self._undo_settings: dict | None = None
        self._syncing = False
        self._cards: dict[str, _LookCard] = {}
        self._look_themes: dict[str, Theme] = {}
        self._custom_actions: dict[str, QPushButton] = {}
        self._toast: Toast | None = None

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setAccessibleName(text("looks_title"))
        self.content = QWidget()
        self.content.setProperty("role", "background")
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(8)
        scroll.setWidget(self.content)
        self.layout().addWidget(scroll)
        self.preview_banner = _PreviewBanner(theme_manager, self.content)
        self.content_layout.addWidget(self.preview_banner)

        self.looks_heading = QLabel(text("looks_ready_made"))
        self.looks_heading.setAccessibleName(text("looks_ready_made"))
        self.content_layout.addWidget(self.looks_heading)
        self.looks_grid = QGridLayout()
        self.looks_grid.setContentsMargins(0, 0, 0, 0)
        self.looks_grid.setHorizontalSpacing(8)
        self.looks_grid.setVerticalSpacing(8)
        self.content_layout.addLayout(self.looks_grid)
        self.refresh_looks()

        self.customize_heading = QLabel()
        self.customize_heading.setAccessibleName(text("looks_customize"))
        self.content_layout.addWidget(self.customize_heading)
        self._build_customize_controls()
        self._build_actions()
        self.theme_manager.theme_changed.connect(self._sync_controls)
        if hasattr(self, "customize_heading"):
            self._sync_controls(self.theme_manager.theme)

    def _build_customize_controls(self) -> None:
        material_row = SettingsRow(
            text("looks_material"), text("looks_material_description"),
            self.content,
        )
        material_row.layout().setContentsMargins(8, 2, 8, 2)
        self.material = SegmentedControl([
            text("looks_solid"), text("looks_glass"), text("looks_acrylic"),
        ])
        self.material.buttons[2].setToolTip(text("looks_acrylic_tooltip"))
        for button, value in zip(
            self.material.buttons, ("solid", "glass", "acrylic"),
        ):
            button.setAccessibleName(text(f"looks_{value}"))
            button.clicked.connect(
                lambda checked=False, selected=value:
                self._apply_override(material=selected)
            )
        material_row.layout().addWidget(self.material)
        self.content_layout.addWidget(material_row)
        self.acrylic_fallback = QWidget(self.content)
        fallback_layout = QHBoxLayout(self.acrylic_fallback)
        fallback_layout.setContentsMargins(8, 0, 8, 0)
        self.acrylic_fallback_label = QLabel(
            text("looks_acrylic_fallback"), self.acrylic_fallback,
        )
        self.acrylic_fallback_label.setProperty("role", "muted")
        fallback_layout.addWidget(self.acrylic_fallback_label, 1)
        self.open_island_setting = Button(
            text("looks_open_setting"), "secondary", self.acrylic_fallback,
        )
        self.open_island_setting.clicked.connect(
            self._open_island_blur_setting,
        )
        fallback_layout.addWidget(self.open_island_setting)
        self.content_layout.addWidget(self.acrylic_fallback)
        self.acrylic_fallback.hide()

        accent_row = SettingsRow(
            text("looks_accent"), text("looks_accent_description"),
            self.content,
        )
        accent_row.layout().setContentsMargins(8, 2, 8, 2)
        self.swatches = SwatchRow(list(_ACCENT_SWATCHES), self.content)
        for button, color in zip(self.swatches.buttons, _ACCENT_SWATCHES):
            button.setCheckable(True)
            button.clicked.connect(
                lambda checked=False, selected=color:
                self._apply_override(accent=selected)
            )
        self.more_colors = Button("+", "secondary", self.content)
        self.more_colors.setAccessibleName(text("looks_accent"))
        self.more_colors.clicked.connect(self._choose_accent)
        accent_row.layout().addWidget(self.swatches)
        accent_row.layout().addWidget(self.more_colors)
        self.content_layout.addWidget(accent_row)

        source_row = SettingsRow(
            text("looks_accent_source"),
            text("looks_accent_source_description"),
            self.content,
        )
        source_row.layout().setContentsMargins(8, 2, 8, 2)
        self.accent_source = SegmentedControl([
            text("looks_source_fixed"),
            text("looks_source_album"),
            text("looks_source_wallpaper"),
        ])
        for button, value in zip(
            self.accent_source.buttons, ("fixed", "album", "wallpaper"),
        ):
            button.setAccessibleName(text(f"looks_source_{value}"))
            button.clicked.connect(
                lambda checked=False, selected=value:
                self._set_accent_source(selected)
            )
        source_row.layout().addWidget(self.accent_source)
        self.match_wallpaper_button = Button(
            text("looks_match_wallpaper"), "secondary", self.content,
        )
        self.match_wallpaper_button.setAccessibleName(
            text("looks_match_wallpaper"),
        )
        self.match_wallpaper_button.clicked.connect(
            lambda checked=False: self.match_wallpaper()
        )
        source_row.layout().addWidget(self.match_wallpaper_button)
        self.content_layout.addWidget(source_row)

        roundness_row = SettingsRow(
            text("looks_roundness"), text("looks_roundness_description"),
            self.content,
        )
        self.sharp_label = QLabel(text("looks_sharp"))
        self.roundness = Slider(self.content)
        self.roundness.setRange(0, 100)
        self.round_label = QLabel(text("looks_round"))
        self.roundness.valueChanged.connect(self._roundness_changed)
        roundness_row.layout().addWidget(self.sharp_label)
        roundness_row.layout().addWidget(self.roundness, 1)
        roundness_row.layout().addWidget(self.round_label)
        self.content_layout.addWidget(roundness_row)

    def _build_actions(self) -> None:
        actions = QHBoxLayout()
        self.save_button = Button(
            text("looks_save_custom"), parent=self.content,
        )
        self.import_button = Button(text("looks_import"), parent=self.content)
        self.export_button = Button(text("looks_export"), parent=self.content)
        self.reset_button = Button(text("looks_reset"), parent=self.content)
        for button in (
            self.save_button, self.import_button,
            self.export_button, self.reset_button,
        ):
            actions.addWidget(button)
        actions.addStretch(1)
        self.content_layout.addLayout(actions)
        self.save_button.clicked.connect(self._ask_save_custom)
        self.import_button.clicked.connect(self._ask_import)
        self.export_button.clicked.connect(self._ask_export)
        self.reset_button.clicked.connect(self._reset_overrides)

    def refresh_looks(self) -> None:
        self._clear_layout(self.looks_grid)
        self._cards.clear()
        self._look_themes.clear()
        self._custom_actions.clear()
        builtin_ids = {
            path.stem for path in self.library.builtin_dir.glob("*.json")
        }
        items = self.library.list()
        columns = self._column_count()
        for index, look in enumerate(items):
            theme = self.library.resolve(look.id)
            self._look_themes[look.id] = theme
            cell = QWidget(self.content)
            cell_layout = QHBoxLayout(cell)
            cell_layout.setContentsMargins(0, 0, 0, 0)
            card = _LookCard(
                look, theme, look.id == self.theme_manager.look_id,
                self.theme_manager.theme.colors["accent"],
            )
            cell.setMinimumHeight(card.minimumHeight())
            card.clicked.connect(
                lambda checked=False, look_id=look.id:
                self.apply_look(look_id)
            )
            cell_layout.addWidget(card, 1)
            self._cards[look.id] = card
            if look.id not in builtin_ids:
                delete = QPushButton(text("looks_delete"), cell)
                delete.setAccessibleName(
                    f"{text('looks_delete')} {look.name}"
                )
                delete.clicked.connect(
                    lambda checked=False, look_id=look.id:
                    self._confirm_delete(look_id)
                )
                cell_layout.addWidget(delete)
                self._custom_actions[look.id] = delete
            self.looks_grid.addWidget(
                cell, index // columns, index % columns,
            )
        if hasattr(self, "customize_heading"):
            self._sync_controls(self.theme_manager.theme)

    def apply_look(self, look_id: str) -> bool:
        previous = self._settings_snapshot()
        result = self.theme_manager.apply(look_id)
        if result.rejected:
            self._show_toast(result.message, show_undo=False)
            return False
        self._undo_settings = previous
        self._save_preferences(
            look_id, Overrides(), accent_source=None,
        )
        self._sync_controls(self.theme_manager.theme)
        self._show_toast(
            text("looks_changed").format(name=self.theme_manager.theme.name),
            show_undo=True,
        )
        return True

    def _apply_override(
        self, *, accent: str | None = None, material: str | None = None,
        roundness: float | None = None,
    ) -> bool:
        if self._syncing:
            return False
        current = self.theme_manager.overrides
        overrides = Overrides(
            accent=current.accent if accent is None else accent,
            material=current.material if material is None else material,
            roundness=(
                current.roundness if roundness is None else roundness
            ),
        )
        previous = self._settings_snapshot()
        result = self.theme_manager.apply(
            self.theme_manager.look_id, overrides,
        )
        if result.rejected:
            self._show_toast(result.message, show_undo=False)
            return False
        if accent is not None:
            self.settings.set("look_accent_source", "fixed")
        self._undo_settings = previous
        self._save_preferences(self.theme_manager.look_id, overrides)
        self._sync_controls(self.theme_manager.theme)
        self._show_toast(
            text("looks_changed").format(name=self.theme_manager.theme.name),
            show_undo=True,
        )
        if result.issues:
            self.adjusted_note = QLabel(text("looks_adjusted"), self)
            self.layout().insertWidget(
                self.layout().indexOf(self.customize_heading) + 1,
                self.adjusted_note,
            )
        return True

    def _roundness_changed(self, value: int) -> None:
        if not self._syncing:
            self._apply_override(roundness=value / 100.0)

    def _set_accent_source(self, source: str) -> bool:
        if self._syncing or source not in {"fixed", "album", "wallpaper"}:
            return False
        previous = self._settings_snapshot()
        self.settings.set("look_accent_source", source)
        result = self.theme_manager.apply(
            self.theme_manager.look_id, self.theme_manager.overrides,
        )
        if result.rejected:
            for key, value in previous.items():
                self.settings.set(key, value)
            self._sync_controls(self.theme_manager.theme)
            self._show_toast(result.message, show_undo=False)
            return False
        self._undo_settings = previous
        try:
            self.settings.save()
        except OSError as exc:
            self._show_toast(
                text("looks_save_failed").format(message=str(exc)),
                show_undo=False,
            )
            return False
        self._sync_controls(self.theme_manager.theme)
        self._show_toast(
            text("looks_changed").format(name=self.theme_manager.theme.name),
            show_undo=True,
        )
        return True

    def match_wallpaper(self) -> Theme | None:
        try:
            path = wallpaper_native.get_wallpaper()
        except (OSError, ValueError):
            path = ""
        accent = dominant.accent_from_image_file(path) if path else None
        if not accent:
            self._show_toast(
                text("looks_match_wallpaper_failed"), show_undo=False,
            )
            return None
        name = text("looks_match_wallpaper_name")
        try:
            generated = generate_from_accent(
                accent, mode=self.theme_manager.theme.mode, name=name,
            )
            saved = self.library.save_custom(generated, name)
        except (OSError, ValueError) as exc:
            self._show_toast(
                text("looks_import_failed").format(message=str(exc)),
                show_undo=False,
            )
            return None
        self.refresh_looks()
        if not self.apply_look(saved.id):
            return None
        self.settings.set("look_accent_source", None)
        try:
            self.settings.save()
        except OSError as exc:
            self._show_toast(
                text("looks_save_failed").format(message=str(exc)),
                show_undo=False,
            )
        self._sync_controls(self.theme_manager.theme)
        return saved

    def _choose_accent(self) -> None:
        selected = QColorDialog.getColor(
            QColor(self.theme_manager.theme.colors["accent"]), self,
            text("looks_accent"),
        )
        if selected.isValid():
            self._apply_override(accent=selected.name())

    def _reset_overrides(self) -> None:
        previous = self._settings_snapshot()
        result = self.theme_manager.apply(
            self.theme_manager.look_id, Overrides(),
        )
        if result.rejected:
            self._show_toast(result.message, show_undo=False)
            return
        self._undo_settings = previous
        self._save_preferences(
            self.theme_manager.look_id, Overrides(), accent_source=None,
        )
        self._sync_controls(self.theme_manager.theme)
        self._show_toast(
            text("looks_changed").format(name=self.theme_manager.theme.name),
            show_undo=True,
        )

    def _save_preferences(
        self, look_id: str, overrides: Overrides,
        accent_source: object = _UNSET,
    ) -> None:
        self.settings.set("look_id", look_id)
        self.settings.set("look_accent", overrides.accent)
        if accent_source is not _UNSET:
            self.settings.set("look_accent_source", accent_source)
        self.settings.set("look_material", overrides.material)
        self.settings.set("look_roundness", overrides.roundness)
        try:
            self.settings.save()
        except OSError as exc:
            self._show_toast(
                text("looks_save_failed").format(message=str(exc)),
                show_undo=False,
            )

    def _settings_snapshot(self) -> dict:
        return {key: self.settings.get(key) for key in _SETTING_KEYS}

    def _undo(self) -> None:
        if self._undo_settings is None or not self.theme_manager.undo():
            return
        for key, value in self._undo_settings.items():
            self.settings.set(key, value)
        try:
            self.settings.save()
        except OSError as exc:
            self._show_toast(
                text("looks_save_failed").format(message=str(exc)),
                show_undo=False,
            )
            return
        self._undo_settings = None
        self._show_toast(
            text("looks_changed").format(name=self.theme_manager.theme.name),
            show_undo=False,
        )

    def save_custom_look(self, name: str) -> Theme | None:
        name = name.strip()
        if not name:
            self._show_toast(text("looks_save_prompt"), show_undo=False)
            return None
        try:
            saved = self.library.save_custom(self.theme_manager.theme, name)
        except (OSError, ValueError) as exc:
            self._show_toast(
                text("looks_import_failed").format(message=str(exc)),
                show_undo=False,
            )
            return None
        self.refresh_looks()
        self.apply_look(saved.id)
        return saved

    def import_look(self, path: Path) -> bool:
        try:
            result = self.library.import_file(path)
        except (KeyError, OSError, TypeError, ValueError) as exc:
            self._show_toast(
                text("looks_import_failed").format(message=str(exc)),
                show_undo=False,
            )
            return False
        if result.error or result.theme is None:
            self._show_toast(
                text("looks_import_failed").format(
                    message=result.error or text("theme_import_rejected"),
                ),
                show_undo=False,
            )
            return False
        self.refresh_looks()
        return self.apply_look(result.theme.id)

    def export_look(self, path: Path) -> bool:
        try:
            self.library.export_file(self.theme_manager.look_id, path)
        except (KeyError, OSError, ValueError) as exc:
            self._show_toast(
                text("looks_export_failed").format(message=str(exc)),
                show_undo=False,
            )
            return False
        self._show_toast(text("looks_export"), show_undo=False)
        return True

    def _ask_save_custom(self) -> None:
        name, accepted = QInputDialog.getText(
            self, text("looks_save_custom"), text("looks_save_prompt"),
        )
        if accepted:
            self.save_custom_look(name)

    def _ask_import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, text("looks_import"), str(Path.home()),
            "PadRemote look (*.json)",
        )
        if path:
            self.import_look(Path(path))

    def _ask_export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, text("looks_export"),
            str(Path.home() / f"{self.theme_manager.look_id}.json"),
            "PadRemote look (*.json)",
        )
        if path:
            self.export_look(Path(path))

    def _confirm_delete(self, look_id: str) -> None:
        look = next(
            (item for item in self.library.list() if item.id == look_id),
            None,
        )
        if look is None:
            return
        answer = QMessageBox.question(
            self, text("looks_delete"),
            text("looks_delete_confirm").format(name=look.name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.delete_custom_look(look_id)

    def delete_custom_look(self, look_id: str) -> bool:
        if not self.library.delete_custom(look_id):
            return False
        if self.theme_manager.look_id == look_id:
            self.apply_look("midnight")
        self.refresh_looks()
        return True

    def _show_toast(self, message: str, *, show_undo: bool) -> None:
        if self._toast is not None:
            self.layout().removeWidget(self._toast)
            self._toast.deleteLater()
        self._toast = Toast(message, self, show_undo=show_undo)
        self._toast.undo_requested.connect(self._undo)
        self.layout().addWidget(self._toast)
        self._toast.show()
        QTimer.singleShot(8000, self._toast.hide)

    def _sync_controls(self, theme: Theme) -> None:
        self._syncing = True
        try:
            self.customize_heading.setText(
                text("looks_customize").format(name=theme.name)
            )
            self.preview_banner._sync_theme(theme)
            for look_id, card in self._cards.items():
                selected = look_id == self.theme_manager.look_id
                card.setChecked(selected)
                card_theme = (
                    theme if selected else self._look_themes[look_id]
                )
                card.set_look_theme(
                    card_theme, selected, theme.colors["accent"],
                )
            if not hasattr(self, "material"):
                return
            material = self.theme_manager.overrides.material or theme.material
            for button, value in zip(
                self.material.buttons, ("solid", "glass", "acrylic"),
            ):
                button.setChecked(value == material)
            self.acrylic_fallback.setVisible(
                material == "acrylic"
                and self.settings.get("island_blur") == "off"
            )
            accent = (
                self.theme_manager.overrides.accent
                or theme.colors["accent"]
            ).lower()
            for button, color in zip(self.swatches.buttons, _ACCENT_SWATCHES):
                button.setChecked(accent == color.lower())
            setting = self.settings.get("look_accent_source")
            if setting in {"fixed", "album", "wallpaper"}:
                source = setting
            else:
                base = getattr(
                    self.theme_manager, "base_theme", theme,
                )
                source = getattr(base, "accent_source", "fixed")
            if source not in {"fixed", "album", "wallpaper"}:
                source = "fixed"
            for button, value in zip(
                self.accent_source.buttons, ("fixed", "album", "wallpaper"),
            ):
                button.setChecked(value == source)
            roundness = self.theme_manager.overrides.roundness
            self.roundness.setValue(round(theme.roundness * 100) if roundness is None
                                    else round(roundness * 100))
        finally:
            self._syncing = False

    def on_show(self) -> None:
        self._sync_controls(self.theme_manager.theme)

    def _open_island_blur_setting(self) -> None:
        shell = getattr(self.window(), "shell", None)
        navigate = getattr(shell, "navigate", None)
        if callable(navigate):
            navigate("island")

    def _column_count(self) -> int:
        width = self.width()
        return 4 if width >= 820 else 3 if width >= 620 else 2

    def resizeEvent(self, event) -> None:
        previous = self._column_count()
        super().resizeEvent(event)
        if previous != self._column_count() and self._cards:
            self.refresh_looks()

    @staticmethod
    def _clear_layout(layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
