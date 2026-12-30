from __future__ import annotations

from enum import Enum
from dataclasses import dataclass
from typing import Mapping

from ..metrics import (
    ISLAND_BAR_PEEK_DURATION_MS,
    ISLAND_CLOSE_DELAY_MS,
    ISLAND_HOVER_DELAY_MS,
    ISLAND_MILLISECONDS_PER_SECOND,
    ISLAND_PHONE_PEEK_DURATION_MS,
    ISLAND_TRACK_PEEK_DURATION_MS,
)


MODULES = (
    "phone", "now", "system", "home", "controls", "apps", "settings",
    "timers", "clipboard", "shelf", "scenes",
)
DEFAULT_MODULES = ("phone", "now", "system")
BAR_KINDS = ("volume", "brightness")


@dataclass(frozen=True)
class PeekRequest:
    module: str
    priority: int
    duration_ms: int | None


class IslandState(str, Enum):
    MINIMAL = "minimal"
    COMPACT = "compact"
    PEEK = "peek"
    EXPANDED = "expanded"
    HIDDEN = "hidden"


def winning_glance(
    modules: tuple[str, ...],
    priorities: Mapping[str, int],
    mode: str = "auto",
) -> str | None:
    if mode == "order":
        for module in modules:
            if module in priorities:
                return module
        return None
    winner = None
    winning_priority = 0
    for module in modules:
        priority = priorities.get(module, 0)
        if priority > winning_priority:
            winner = module
            winning_priority = priority
    return winner


class IslandStateMachine:
    def __init__(
        self,
        idle_style: str = "compact",
        modules: tuple[str, ...] | list[str] = DEFAULT_MODULES,
        open_on: str = "click",
        hover_delay_ms: int = ISLAND_HOVER_DELAY_MS,
        close_delay_ms: int = ISLAND_CLOSE_DELAY_MS,
    ) -> None:
        ordered = tuple(module for module in modules if module in MODULES)
        self.modules = ordered or DEFAULT_MODULES
        self.idle_style = idle_style if idle_style in {"compact", "minimal"} else "compact"
        self.open_on = open_on if open_on in {"click", "hover"} else "click"
        self.hover_delay_ms = max(0, hover_delay_ms)
        self.close_delay_ms = max(0, close_delay_ms)
        self.active_module = self.modules[0]
        self.state = self._collapsed_state()
        self.pad_active = False
        self.fullscreen = False
        self.app_rule_hidden = False
        self.user_hidden = False
        self.mode_hidden = False
        self.peeks_suppressed = False
        self._state_before_hidden: IslandState | None = None
        self._peek_kind: str | None = None
        self._peek_module: str | None = None
        self._peek_priority = 0
        self._peek_deadline: float | None = None
        self._bar_kind: str | None = None
        self._bar_value = 0
        self._bar_muted = False
        self._bar_previous_state: IslandState | None = None
        self._hover_deadline: float | None = None
        self._close_deadline: float | None = None

    @property
    def visible(self) -> bool:
        return self.state is not IslandState.HIDDEN

    @property
    def peek_module(self) -> str | None:
        return self._peek_module

    @property
    def peek_kind(self) -> str | None:
        return self._peek_kind

    @property
    def bar_kind(self) -> str | None:
        return self._bar_kind

    @property
    def bar_value(self) -> int:
        return self._bar_value

    @property
    def bar_muted(self) -> bool:
        return self._bar_muted

    @property
    def bar_suppressed(self) -> bool:
        return bool(
            self.pad_active
            or self.fullscreen
            or self.app_rule_hidden
            or self.user_hidden
            or self.mode_hidden
            or self.peeks_suppressed
            or self.state is IslandState.HIDDEN
        )

    @property
    def bar_deadline(self) -> float | None:
        return self._peek_deadline

    @property
    def peek_priority(self) -> int:
        return self._peek_priority

    def _collapsed_state(self) -> IslandState:
        return (
            IslandState.MINIMAL
            if self.idle_style == "minimal"
            else IslandState.COMPACT
        )

    def configure(
        self,
        *,
        idle_style: str,
        modules: tuple[str, ...] | list[str],
        open_on: str,
        hover_delay_ms: int,
        close_delay_ms: int,
    ) -> None:
        ordered = tuple(module for module in modules if module in MODULES)
        self.modules = ordered or DEFAULT_MODULES
        self.idle_style = (
            idle_style if idle_style in {"compact", "minimal"} else "compact"
        )
        self.open_on = open_on if open_on in {"click", "hover"} else "click"
        self.hover_delay_ms = max(0, hover_delay_ms)
        self.close_delay_ms = max(0, close_delay_ms)
        if self.active_module not in self.modules:
            self.active_module = self.modules[0]
        if self._peek_module not in self.modules:
            if self._peek_kind == "bar":
                pass
            else:
                self._clear_peek()
        if self.state in {IslandState.MINIMAL, IslandState.COMPACT}:
            self.state = self._collapsed_state()

    def _clear_peek(self, *, restore_bar: bool = True) -> None:
        was_bar = self._peek_kind == "bar"
        previous_bar_state = self._bar_previous_state
        self._peek_kind = None
        self._peek_module = None
        self._peek_priority = 0
        self._peek_deadline = None
        self._bar_kind = None
        self._bar_value = 0
        self._bar_muted = False
        self._bar_previous_state = None
        if self.state is IslandState.PEEK:
            if (
                was_bar
                and restore_bar
                and previous_bar_state in {
                    IslandState.MINIMAL,
                    IslandState.COMPACT,
                    IslandState.EXPANDED,
                }
            ):
                self.state = previous_bar_state
            else:
                self.state = self._collapsed_state()
    def request_peek(
        self,
        module: str,
        priority: int,
        now: float,
        duration_ms: int | None,
    ) -> bool:
        self.advance(now)
        if (
            module not in self.modules
            or self.pad_active
            or self.fullscreen
            or self.app_rule_hidden
            or self.user_hidden
            or self.mode_hidden
            or self.peeks_suppressed
            or self.state is IslandState.EXPANDED
            or (self._peek_kind == "bar")
            or (self._peek_module is not None and priority < self._peek_priority)
        ):
            return False
        self.active_module = module
        self._peek_kind = "module"
        self._peek_module = module
        self._peek_priority = priority
        self._peek_deadline = (
            None
            if duration_ms is None
            else now + max(0, duration_ms) / ISLAND_MILLISECONDS_PER_SECOND
        )
        self.state = IslandState.PEEK
        self._hover_deadline = None
        return True

    def request_bar_peek(
        self,
        kind: str,
        value: int,
        *,
        muted: bool = False,
        now: float = 0.0,
        duration_ms: int | None = None,
    ) -> bool:
        """D29 notification bar Peek. Returns False while suppressed."""
        self.advance(now)
        if kind not in BAR_KINDS or self.bar_suppressed:
            return False
        clamped = max(0, min(100, int(value)))
        if self._peek_kind == "bar":
            self._bar_kind = kind
            self._bar_value = clamped
            self._bar_muted = bool(muted) if kind == "volume" else False
            self._peek_deadline = (
                now + (
                    ISLAND_BAR_PEEK_DURATION_MS
                    if duration_ms is None
                    else max(0, duration_ms)
                ) / ISLAND_MILLISECONDS_PER_SECOND
            )
            return True
        if self.state is IslandState.PEEK and self._peek_kind == "module":
            self._bar_previous_state = self._collapsed_state()
        else:
            self._bar_previous_state = self.state
        self._peek_kind = "bar"
        self._peek_module = None
        self._peek_priority = 0
        self._bar_kind = kind
        self._bar_value = clamped
        self._bar_muted = bool(muted) if kind == "volume" else False
        self._peek_deadline = (
            now + (
                ISLAND_BAR_PEEK_DURATION_MS
                if duration_ms is None
                else max(0, duration_ms)
            ) / ISLAND_MILLISECONDS_PER_SECOND
        )
        self.state = IslandState.PEEK
        self._hover_deadline = None
        return True

    def end_peek(self, module: str | None = None) -> bool:
        if self._peek_kind == "bar":
            if module not in {None, "bar"}:
                return False
            self._clear_peek()
            return True
        if self._peek_module is None:
            return False
        if module is not None and module != self._peek_module:
            return False
        self._clear_peek()
        return True

    def set_conditions(
        self,
        *,
        pad_active: bool,
        fullscreen: bool,
        now: float,
        hidden_by_rule: bool | None = None,
        hidden_by_user: bool | None = None,
        hidden_by_mode: bool | None = None,
        suppress_peeks: bool | None = None,
    ) -> None:
        self.advance(now)
        was_hidden = self._blocked()
        self.pad_active = bool(pad_active)
        if hidden_by_rule is not None:
            self.app_rule_hidden = bool(hidden_by_rule)
        if hidden_by_user is not None:
            self.user_hidden = bool(hidden_by_user)
        if hidden_by_mode is not None:
            self.mode_hidden = bool(hidden_by_mode)
        if suppress_peeks is not None:
            self.peeks_suppressed = bool(suppress_peeks)
        self.fullscreen = bool(fullscreen)
        if self._blocked():
            if not was_hidden:
                self._state_before_hidden = self.state
            self._clear_peek()
            self.state = IslandState.HIDDEN
            self._hover_deadline = None
            return
        if was_hidden:
            self.state = (
                self._state_before_hidden or self._collapsed_state()
            )
            self._state_before_hidden = None
        if self.pad_active:
            self._clear_peek()
            self._hover_deadline = None
        if self.peeks_suppressed:
            self._clear_peek()
            self._hover_deadline = None

    def _blocked(self) -> bool:
        return bool(
            self.fullscreen
            or self.app_rule_hidden
            or self.user_hidden
            or self.mode_hidden
            or self.peeks_suppressed
        )

    def open(self) -> bool:
        if self._blocked():
            return False
        if self._peek_kind == "bar":
            self._clear_peek(restore_bar=False)
        if self.state is IslandState.PEEK and self._peek_module is not None:
            self.active_module = self._peek_module
        else:
            self.active_module = self.modules[0]
        self._clear_peek()
        self.state = IslandState.EXPANDED
        self._close_deadline = None
        self._hover_deadline = None
        return True

    def close(self) -> bool:
        if self._blocked():
            self._state_before_hidden = self._collapsed_state()
            return False
        changed = self.state is not self._collapsed_state()
        self._clear_peek()
        self.state = self._collapsed_state()
        self._close_deadline = None
        self._hover_deadline = None
        return changed

    def click(self) -> bool:
        if self.state is IslandState.EXPANDED:
            return self.close()
        return self.open()

    def escape(self) -> bool:
        return self.close() if self.state is IslandState.EXPANDED else False

    def select_tab(self, module: str) -> bool:
        if self.state is not IslandState.EXPANDED or module not in self.modules:
            return False
        self.active_module = module
        return True

    def pointer_enter(self, now: float) -> None:
        self._close_deadline = None
        if (
            self.open_on == "hover"
            and self.state is not IslandState.EXPANDED
            and not self._blocked()
        ):
            self._hover_deadline = (
                now + self.hover_delay_ms / ISLAND_MILLISECONDS_PER_SECOND
            )

    def pointer_leave(self, now: float) -> None:
        self._hover_deadline = None
        if self.state is IslandState.EXPANDED:
            self._close_deadline = (
                now + self.close_delay_ms / ISLAND_MILLISECONDS_PER_SECOND
            )

    def advance(self, now: float) -> IslandState:
        if (
            self._peek_kind is not None
            and self._peek_deadline is not None
            and now >= self._peek_deadline
        ):
            self._clear_peek()
        if self._hover_deadline is not None and now >= self._hover_deadline:
            self._hover_deadline = None
            self.open()
        if self._close_deadline is not None and now >= self._close_deadline:
            self.close()
        return self.state


def peek_duration_ms(module: str, *, pairing: bool = False) -> int | None:
    if module == "bar":
        return ISLAND_BAR_PEEK_DURATION_MS
    if module == "phone":
        return None if pairing else ISLAND_PHONE_PEEK_DURATION_MS
    if module == "now":
        return ISLAND_TRACK_PEEK_DURATION_MS
    return None
