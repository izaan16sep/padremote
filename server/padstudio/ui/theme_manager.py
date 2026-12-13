from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtCore import QObject, Signal

from ..core.theme.library import LookLibrary
from ..core.theme.model import Overrides
from ..core.theme.qss import build_qss
from ..core.theme.validate import validate


class ThemeManager(QObject):
    theme_changed = Signal(object)
    _instance = None

    def __init__(self, library: LookLibrary) -> None:
        super().__init__()
        self.library = library
        self.theme = library.resolve("midnight")
        self.overrides = Overrides()
        self.look_id = "midnight"
        self._previous = None
        self._app = None

    @classmethod
    def instance(cls) -> "ThemeManager | None":
        return cls._instance

    def attach(self, app) -> None:
        type(self)._instance = self
        self._app = app
        app.setStyle("Fusion")
        self._apply_to_app()

    def apply(self, look_id: str, overrides: Overrides | None = None):
        next_overrides = overrides or Overrides()
        try:
            resolved = self.library.resolve(look_id, next_overrides)
        except (KeyError, ValueError) as exc:
            from ..core.theme.validate import ValidationResult
            return ValidationResult(
                self.theme, (), True, str(exc),
            )
        result = validate(resolved)
        if not result.rejected:
            self._previous = (self.look_id, self.overrides, self.theme)
            self.look_id = look_id
            self.overrides = next_overrides
            self.theme = result.theme
            self._apply_to_app()
            self.theme_changed.emit(self.theme)
        return result

    def undo(self) -> bool:
        if self._previous is None:
            return False
        look_id, overrides, theme = self._previous
        self._previous = None
        self.look_id = look_id
        self.overrides = overrides
        self.theme = theme
        self._apply_to_app()
        self.theme_changed.emit(theme)
        return True

    def _apply_to_app(self) -> None:
        if self._app is None:
            return
        colors = self.theme.colors
        palette = QPalette()
        for role, name in (
            (QPalette.ColorRole.Window, "background"),
            (QPalette.ColorRole.WindowText, "text"),
            (QPalette.ColorRole.Base, "surface"),
            (QPalette.ColorRole.AlternateBase, "raised"),
            (QPalette.ColorRole.ToolTipBase, "raised"),
            (QPalette.ColorRole.ToolTipText, "text"),
            (QPalette.ColorRole.Text, "text"),
            (QPalette.ColorRole.Button, "surface"),
            (QPalette.ColorRole.ButtonText, "text"),
            (QPalette.ColorRole.Highlight, "accent"),
            (QPalette.ColorRole.HighlightedText, "on_accent"),
        ):
            palette.setColor(role, QColor(colors[name]))
        palette.setColor(QPalette.ColorRole.BrightText, QColor(colors["danger"]))
        self._app.setPalette(palette)
        self._app.setStyleSheet(build_qss(self.theme))

    @property
    def can_undo(self) -> bool:
        return self._previous is not None

    def color(self, role: str) -> QColor:
        return QColor(self.theme.colors.get(role, "#000000"))

    def font(self, size_role: str, strong: bool = False) -> QFont:
        sizes = {
            "caption": 12, "body": 14, "subtitle": 20,
            "title": 28, "island_clock": 40,
        }
        font = QFont("Segoe UI")
        font.setPointSize(sizes.get(size_role, 14))
        font.setWeight(QFont.Weight.DemiBold if strong else QFont.Weight.Normal)
        return font
