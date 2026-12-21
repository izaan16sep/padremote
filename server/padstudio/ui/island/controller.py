from __future__ import annotations

import time
from typing import Callable

from PySide6.QtCore import (
    QEasingCurve,
    QObject,
    QRect,
    QSize,
    QVariantAnimation,
)
from PySide6.QtWidgets import QApplication

from ..metrics import (
    ISLAND_ANIMATION_MS,
    ISLAND_OFFSET_DP,
    ISLAND_HORIZONTAL_OFFSET_DP,
    ISLAND_EXPANDED_WIDTH,
    ISLAND_PERCENT_SCALE,
    ISLAND_CONTENT_FADE_MS,
    ISLAND_TAB_COLUMNS,
    ISLAND_TAB_NARROW_WIDTH,
)
from .geometry import island_size
from .state import IslandState, IslandStateMachine
from .styles import style_for, style_radius


class IslandController(QObject):
    def __init__(
        self,
        window,
        machine: IslandStateMachine | None = None,
        *,
        system_animations_enabled: bool = True,
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__(window)
        self.window = window
        self.machine = machine or window.machine
        self.system_animations_enabled = system_animations_enabled
        self.reduce_motion = window.settings.get("ui_reduce_motion")
        self._now = now
        self._from_rect = QRect()
        self._to_rect = QRect()
        self._from_radius = 0.0
        self._to_radius = 0.0
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(ISLAND_ANIMATION_MS)
        self.animation.valueChanged.connect(self._apply_frame)
        self.animation.finished.connect(self.window.view.finish_transition)
        self.window.view.set_controller(self)

    @property
    def reduced_motion(self) -> bool:
        if self.reduce_motion == "on":
            return True
        if self.reduce_motion == "off":
            return False
        return not self.system_animations_enabled

    def _spec(self):
        return style_for(self.window.settings.get("island_style"))

    def _view_state(self, state: IslandState) -> None:
        spec = self._spec()
        self.window.view.set_style(spec.id)
        self.window.view.set_state(
            state,
            active_module=self.machine.active_module,
            peek_module=self.machine.peek_module,
            enabled_modules=self.machine.modules,
            peek_kind=self.machine.peek_kind,
            bar_kind=self.machine.bar_kind,
            bar_value=self.machine.bar_value,
            bar_muted=self.machine.bar_muted,
            style_id=spec.id,
        )

    def click(self) -> None:
        previous = self.machine.state
        self.machine.click()
        self._apply_state(previous)

    def escape(self) -> None:
        previous = self.machine.state
        self.machine.escape()
        self._apply_state(previous)

    def select_tab(self, module: str) -> bool:
        previous = self.machine.state
        if not self.machine.select_tab(module):
            return False
        self._apply_state(previous, force=True)
        return True

    def pointer_enter(self) -> None:
        self.machine.pointer_enter(self._now())
        self._schedule(self.machine.hover_delay_ms)

    def pointer_leave(self) -> None:
        self.machine.pointer_leave(self._now())
        if self.machine.state is IslandState.EXPANDED:
            self._schedule(self.machine.close_delay_ms)

    def request_peek(
        self,
        module: str,
        priority: int,
        duration_ms: int | None,
    ) -> bool:
        previous = self.machine.state
        accepted = self.machine.request_peek(
            module, priority, self._now(), duration_ms,
        )
        if accepted:
            self._apply_state(previous)
            if duration_ms is not None:
                self._schedule(duration_ms)
        return accepted

    def request_bar_peek(
        self,
        kind: str,
        value: int,
        *,
        muted: bool = False,
        duration_ms: int | None = None,
    ) -> bool:
        previous = self.machine.state
        accepted = self.machine.request_bar_peek(
            kind, value, muted=muted, now=self._now(),
            duration_ms=duration_ms,
        )
        if accepted:
            if previous is self.machine.state:
                self._view_state(self.machine.state)
                self.window.surface.update()
                self.window.view.update()
            else:
                self._apply_state(previous)
            delay = (
                self.machine.bar_deadline is not None
                and max(0, round(
                    (self.machine.bar_deadline - self._now()) * 1000
                ))
            )
            if delay:
                self._schedule(delay)
            elif duration_ms is not None:
                self._schedule(duration_ms)
        return accepted

    def end_peek(self, module: str | None = None) -> bool:
        previous = self.machine.state
        ended = self.machine.end_peek(module)
        if ended:
            if previous is self.machine.state:
                self._view_state(self.machine.state)
                self.window.surface.update()
            else:
                self._apply_state(previous)
        return ended

    def set_conditions(
        self, *, pad_active: bool, fullscreen: bool,
        hidden_by_rule: bool | None = None,
        hidden_by_user: bool | None = None,
    ) -> None:
        previous = self.machine.state
        self.machine.set_conditions(
            pad_active=pad_active,
            fullscreen=fullscreen,
            now=self._now(),
            hidden_by_rule=hidden_by_rule,
            hidden_by_user=hidden_by_user,
        )
        self._apply_state(previous)

    def set_reduced_motion(self, setting: str, system_animations_enabled: bool) -> None:
        self.reduce_motion = setting
        self.system_animations_enabled = system_animations_enabled
        if self.reduced_motion and self.animation.state() == QVariantAnimation.State.Running:
            self.animation.stop()
            self.window.view.finish_transition()
            self._view_state(self.machine.state)
            self._set_geometry(self._to_rect, self._to_radius)

    def refresh(self) -> None:
        self._apply_state(self.machine.state, force=True)

    def apply_transition(self, previous: IslandState) -> None:
        self._apply_state(previous)

    def stop(self) -> None:
        if self.animation.state() == QVariantAnimation.State.Running:
            self.animation.stop()

    def _schedule(self, delay_ms: int) -> None:
        from PySide6.QtCore import QTimer

        QTimer.singleShot(max(0, delay_ms), self._advance)

    def _advance(self) -> None:
        previous = self.machine.state
        self.machine.advance(self._now())
        self._apply_state(previous)

    def _apply_state(
        self,
        previous: IslandState,
        *,
        force: bool = False,
    ) -> None:
        current = self.machine.state
        if current is IslandState.HIDDEN:
            self.stop()
            self.window.hide()
            return
        if previous is IslandState.HIDDEN:
            self.window.show()
        if current is previous and not force:
            return
        target = self._target_rect(current)
        radius = self._target_radius(current, target)
        if (
            self.reduced_motion
            or not self.window.isVisible()
            or self.window.isMinimized()
        ):
            self.stop()
            self.window.view.finish_transition()
            self._view_state(current)
            self._set_geometry(target, radius)
            return
        current_rect = self.window.geometry()
        current_radius = self.window.surface.corner_radius
        grows = target.width() * target.height() >= (
            current_rect.width() * current_rect.height()
        )
        self.animation.stop()
        self._from_rect = QRect(current_rect)
        self._to_rect = target
        self._from_radius = current_radius
        self._to_radius = radius
        self.window.view.prepare_transition()
        self._view_state(current)
        self.animation.setEasingCurve(
            QEasingCurve.Type.OutCubic
            if grows
            else QEasingCurve.Type.InCubic
        )
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.start()

    def _target_rect(self, state: IslandState) -> QRect:
        spec = self._spec()
        peek_kind = (
            self.machine.peek_kind if state is IslandState.PEEK else None
        )
        size = island_size(
            state,
            scale=self.window.settings.get("island_scale"),
            module=self.machine.active_module,
            style_id=spec.id,
            peek_kind=peek_kind,
            module_count=len(self.machine.modules),
            tab_columns=self._tab_columns(),
            page_height=self._page_height(self.machine.active_module),
        )
        screen = QApplication.primaryScreen()
        if screen is None:
            current = self.window.geometry()
            return QRect(
                current.topLeft(),
                QSize(size.width, size.height),
            )
        bounds = screen.availableGeometry()
        offset_dp = self.window.settings.get("island_offset_dp")
        if isinstance(offset_dp, bool) or not isinstance(offset_dp, int):
            offset_dp = ISLAND_OFFSET_DP
        if spec.joined_edge:
            offset_dp = 0
        offset = round(
            max(0, offset_dp)
            * self.window.settings.get("island_scale")
            / ISLAND_PERCENT_SCALE
        )
        horizontal_offset_dp = self.window.settings.get("island_horizontal_offset_dp")
        if isinstance(horizontal_offset_dp, bool) or not isinstance(horizontal_offset_dp, int):
            horizontal_offset_dp = ISLAND_HORIZONTAL_OFFSET_DP
        horizontal = round(
            max(-400, min(400, horizontal_offset_dp))
            * self.window.settings.get("island_scale")
            / ISLAND_PERCENT_SCALE
        )
        x = bounds.center().x() - size.width // 2 + horizontal
        x = max(bounds.left(), min(x, bounds.right() - size.width + 1))
        y = max(
            bounds.top(),
            min(bounds.top() + offset, bounds.bottom() - size.height + 1),
        )
        return QRect(x, y, size.width, size.height)

    def _page_height(self, module: str) -> int | None:
        widget = self.window.view.modules.get(module)
        preferred = getattr(widget, "preferred_height", None)
        if not callable(preferred):
            return None
        try:
            value = preferred()
        except Exception:
            return None
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            return None
        return value

    def _tab_columns(self) -> int:
        width = round(
            ISLAND_EXPANDED_WIDTH
            * self.window.settings.get("island_scale")
            / ISLAND_PERCENT_SCALE
        )
        icons = self.window.settings.get("island_tab_icons") == "icons"
        count = len(self.machine.modules)
        if width <= ISLAND_TAB_NARROW_WIDTH:
            if icons:
                return 2 if count <= 4 else ISLAND_TAB_COLUMNS
            return 2
        return ISLAND_TAB_COLUMNS if icons else 3

    def _target_radius(self, state: IslandState, rect: QRect) -> float:
        spec = self._spec()
        theme = self.window.theme_manager.theme
        return style_radius(
            spec,
            state.value,
            rect.width(),
            rect.height(),
            scale=self.window.settings.get("island_scale"),
            theme_island_radius=theme.shape.island,
            theme_large_radius=theme.shape.large,
            shape_override=self.window.settings.get("island_shape") if isinstance(self.window.settings.get("island_shape"), str) else "auto",
        )

    def _apply_frame(self, value) -> None:
        progress = float(value)
        rect = QRect(
            round(self._from_rect.x() + (self._to_rect.x() - self._from_rect.x()) * progress),
            round(self._from_rect.y() + (self._to_rect.y() - self._from_rect.y()) * progress),
            round(self._from_rect.width() + (self._to_rect.width() - self._from_rect.width()) * progress),
            round(self._from_rect.height() + (self._to_rect.height() - self._from_rect.height()) * progress),
        )
        radius = self._from_radius + (
            self._to_radius - self._from_radius
        ) * progress
        self._set_geometry(rect, radius)
        fade_fraction = min(
            1.0,
            ISLAND_CONTENT_FADE_MS / ISLAND_ANIMATION_MS,
        )
        self.window.view.set_transition_opacity(
            max(0.0, 1.0 - progress / fade_fraction)
        )

    def _set_geometry(self, rect: QRect, radius: float) -> None:
        self.window.setFixedSize(rect.size())
        self.window.surface.setFixedSize(rect.size())
        self.window.view.setFixedSize(rect.size())
        self.window.view.stack.setFixedSize(rect.size())
        self.window.setGeometry(rect)
        self.window.surface.set_corner_radius(radius)
