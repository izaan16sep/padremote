from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QEasingCurve, QObject, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QPalette

from ..core.theme.colors import format_hex, mix, parse_hex
from ..core.theme.library import LookLibrary
from ..core.theme.model import Overrides, ValidationResult
from ..core.theme.qss import build_qss
from ..core.theme.validate import validate

_UNSET = object()
DYNAMIC_FADE_MS = 400


class ThemeManager(QObject):
    theme_changed = Signal(object)
    _instance = None

    def __init__(self, library: LookLibrary) -> None:
        super().__init__()
        self.library = library
        self.theme = library.resolve("midnight")
        self._base_theme = self.theme
        self.overrides = Overrides()
        self.look_id = "midnight"
        self._previous = None
        self._app = None
        self.reduced_motion = False
        self._pad_active = False
        self._pending_dynamic_accent = _UNSET
        self._dynamic_accent_target = _UNSET
        self._fade_animation: QVariantAnimation | None = None
        self._fade_start = None
        self._fade_end = None

    @classmethod
    def instance(cls) -> "ThemeManager | None":
        return cls._instance

    @property
    def base_theme(self):
        return self._base_theme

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
            return ValidationResult(
                self.theme, (), True, str(exc),
            )
        result = validate(resolved)
        if not result.rejected:
            self._cancel_dynamic()
            # Store the look's own theme, never a transient dynamic accent
            # (D18: dynamic accents never enter Undo).
            self._previous = (
                self.look_id, self.overrides,
                self._base_theme or self.theme,
            )
            self.look_id = look_id
            self.overrides = next_overrides
            self.theme = result.theme
            self._base_theme = result.theme
            self._apply_to_app()
            self.theme_changed.emit(self.theme)
        return result

    def undo(self) -> bool:
        if self._previous is None:
            return False
        self._cancel_dynamic()
        look_id, overrides, theme = self._previous
        self._previous = None
        self.look_id = look_id
        self.overrides = overrides
        self.theme = theme
        self._base_theme = theme
        self._apply_to_app()
        self.theme_changed.emit(theme)
        return True

    def set_reduced_motion(self, enabled: bool) -> None:
        self.reduced_motion = bool(enabled)
        if self.reduced_motion and self._fade_animation is not None:
            self._finish_fade()

    def set_pad_active(self, active: bool) -> None:
        active = bool(active)
        if active == self._pad_active:
            return
        self._pad_active = active
        if not active and self._pending_dynamic_accent is not _UNSET:
            accent = self._pending_dynamic_accent
            self._pending_dynamic_accent = _UNSET
            self.apply_dynamic_accent(accent)

    def apply_dynamic_accent(self, accent: str | None):
        """Apply a transient accent derived from media or wallpaper.

        The colour is validated against the current look, fades in over
        400 ms (instant with reduced motion), never touches settings and
        never enters the Undo stack (D18).  ``None`` or an empty string
        restores the look's own accent.  While the pad is active the
        request is remembered and applied when it stops.
        """
        base = self._base_theme or self.theme
        normalized = None
        if accent not in (None, ""):
            if not isinstance(accent, str):
                return ValidationResult(
                    self.theme, (), True, "Invalid accent colour",
                )
            try:
                normalized = format_hex(accent)
            except ValueError:
                return ValidationResult(
                    self.theme, (), True, "Invalid accent colour",
                )
            candidate = replace(
                base,
                colors=dict(
                    base.colors, accent=normalized, glow=normalized,
                ),
            )
            result = validate(candidate)
            if result.rejected:
                return result
            target = result.theme
        else:
            result = ValidationResult(base, (), False, "")
            target = base
        if self._pad_active:
            self._pending_dynamic_accent = normalized
            return result
        self._start_dynamic(target, normalized)
        return result

    def _start_dynamic(self, target, normalized) -> None:
        if (
            self._dynamic_accent_target is not _UNSET
            and self._dynamic_accent_target == normalized
        ):
            return
        self._cancel_dynamic()
        self._dynamic_accent_target = normalized
        if target.colors == self.theme.colors:
            return
        if self.reduced_motion:
            self.theme = target
            self._apply_to_app()
            self.theme_changed.emit(target)
            return
        animation = QVariantAnimation(self)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setDuration(DYNAMIC_FADE_MS)
        animation.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self._fade_start = self.theme
        self._fade_end = target
        animation.valueChanged.connect(self._fade_step)
        animation.finished.connect(self._fade_finished)
        self._fade_animation = animation
        animation.start()

    def _fade_step(self, value) -> None:
        if self._fade_start is None or self._fade_end is None:
            return
        try:
            amount = max(0.0, min(1.0, float(value)))
        except (TypeError, ValueError):
            return
        if amount >= 1.0:
            return
        start_colors = self._fade_start.colors
        end_colors = self._fade_end.colors
        blended = {}
        for role, end_value in end_colors.items():
            start_value = start_colors.get(role, end_value)
            if (
                parse_hex(start_value) is not None
                and parse_hex(end_value) is not None
            ):
                blended[role] = mix(start_value, end_value, amount)
            else:
                blended[role] = end_value
        blended_theme = replace(self._fade_start, colors=blended)
        self.theme = blended_theme
        self.theme_changed.emit(blended_theme)

    def _fade_finished(self) -> None:
        self._finish_fade()

    def _finish_fade(self) -> None:
        animation = self._fade_animation
        self._fade_animation = None
        if animation is not None:
            try:
                animation.stop()
            except RuntimeError:
                pass
            animation.deleteLater()
        target = self._fade_end
        self._fade_start = None
        self._fade_end = None
        if target is None:
            return
        self.theme = target
        self._apply_to_app()
        self.theme_changed.emit(target)

    def _cancel_dynamic(self) -> None:
        animation = self._fade_animation
        self._fade_animation = None
        if animation is not None:
            try:
                animation.stop()
            except RuntimeError:
                pass
            animation.deleteLater()
        self._fade_start = None
        self._fade_end = None
        self._dynamic_accent_target = _UNSET
        self._pending_dynamic_accent = _UNSET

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
