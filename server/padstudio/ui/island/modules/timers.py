from __future__ import annotations

import math
import sys
import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ....core.productivity import PomodoroTimer, Stopwatch
from ...kit.segmented import SegmentedControl
from ...metrics import (
    ISLAND_HIT,
    ISLAND_PAGE_HEIGHTS,
    ISLAND_POMODORO_BREAK_S,
    ISLAND_POMODORO_CYCLES,
    ISLAND_POMODORO_FOCUS_S,
    ISLAND_POMODORO_LONG_BREAK_S,
    ISLAND_TIMER_CHIPS_MINUTES,
    ISLAND_TIMER_PEEK_PRIORITY,
    ISLAND_TIMER_MAX_SECONDS,
)
from ...services.models import Snapshot
from ...strings import text


def format_seconds(seconds: object) -> str:
    try:
        value = max(0, int(round(float(seconds))))
    except (TypeError, ValueError):
        value = 0
    hours, remainder = divmod(value, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def _system_beep() -> None:
    if sys.platform != "win32":
        return
    try:
        import winsound

        winsound.MessageBeep()
    except Exception:
        pass


class TimersModule(QWidget):
    """Stopwatch, countdown and Pomodoro with one shared 1 Hz ticker (M33.6)."""

    timer_finished = Signal(str)
    running_changed = Signal(bool)
    glance_changed = Signal()

    def __init__(
        self,
        parent=None,
        *,
        now=time.monotonic,
        settings=None,
        beep=None,
    ) -> None:
        super().__init__(parent)
        self._now = now
        self.settings = settings
        self._beep_callable = beep or _system_beep
        self.stopwatch = Stopwatch()
        self.pomodoro = PomodoroTimer(
            focus_s=ISLAND_POMODORO_FOCUS_S,
            break_s=ISLAND_POMODORO_BREAK_S,
            long_break_s=ISLAND_POMODORO_LONG_BREAK_S,
            cycles=ISLAND_POMODORO_CYCLES,
        )
        self.countdown_deadline: float | None = None
        self.countdown_remaining_s = 0.0
        self.countdown_running = False
        self._finished_text = ""
        self._was_running = False

        self.modes = SegmentedControl([
            text("island_timers_stopwatch"),
            text("island_timers_countdown"),
            text("island_timers_pomodoro"),
        ])
        self.modes.setAccessibleName(text("island_module_timers"))
        for index, button in enumerate(self.modes.buttons):
            button.setMinimumHeight(ISLAND_HIT)
            button.setAccessibleName(button.text())
            button.clicked.connect(
                lambda checked=False, selected=index:
                self.mode_stack.setCurrentIndex(selected)
            )

        # Stopwatch page
        self.stopwatch_label = QLabel("0:00")
        self.stopwatch_label.setAccessibleName(text("island_timers_stopwatch"))
        self.stopwatch_label.setProperty("role", "island-timer-value")
        self.stopwatch_start = QPushButton(text("island_timers_stopwatch_start"))
        self.stopwatch_start.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
        self.stopwatch_start.setAccessibleName(self.stopwatch_start.text())
        self.stopwatch_start.clicked.connect(self.toggle_stopwatch)
        self.stopwatch_reset = QPushButton(text("island_timers_stopwatch_reset"))
        self.stopwatch_reset.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
        self.stopwatch_reset.setAccessibleName(self.stopwatch_reset.text())
        self.stopwatch_reset.clicked.connect(self.reset_stopwatch)
        stopwatch_actions = QHBoxLayout()
        stopwatch_actions.setContentsMargins(0, 0, 0, 0)
        stopwatch_actions.addWidget(self.stopwatch_label, 1)
        stopwatch_actions.addWidget(self.stopwatch_start)
        stopwatch_actions.addWidget(self.stopwatch_reset)
        stopwatch_page = QWidget()
        stopwatch_layout = QVBoxLayout(stopwatch_page)
        stopwatch_layout.setContentsMargins(0, 0, 0, 0)
        stopwatch_layout.setSpacing(4)
        stopwatch_layout.addLayout(stopwatch_actions)

        # Countdown page
        self.countdown_chips: list[QPushButton] = []
        chips_row = QHBoxLayout()
        chips_row.setContentsMargins(0, 0, 0, 0)
        chips_row.setSpacing(4)
        for minutes in ISLAND_TIMER_CHIPS_MINUTES:
            chip = QPushButton(f"{minutes} min")
            chip.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
            chip.setAccessibleName(f"{minutes} minutes")
            chip.clicked.connect(
                lambda checked=False, value=minutes:
                self.set_countdown_minutes(value)
            )
            chips_row.addWidget(chip)
            self.countdown_chips.append(chip)
        self.minutes = QSpinBox()
        self.minutes.setRange(1, ISLAND_TIMER_MAX_SECONDS // 60)
        saved_minutes = 5
        if settings is not None:
            try:
                candidate = settings.get("island_timer_preset_minutes")
                if isinstance(candidate, int) and not isinstance(candidate, bool):
                    saved_minutes = max(1, min(ISLAND_TIMER_MAX_SECONDS // 60, candidate))
            except Exception:
                pass
        self.minutes.setValue(saved_minutes)
        self.minutes.setSuffix(" min")
        self.minutes.setMinimumHeight(ISLAND_HIT)
        self.minutes.setAccessibleName(text("island_timers_minutes"))
        self.countdown_start = QPushButton(text("island_timers_start_countdown"))
        self.countdown_start.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
        self.countdown_start.setAccessibleName(self.countdown_start.text())
        self.countdown_start.clicked.connect(self.toggle_countdown)
        self.countdown_reset = QPushButton(text("island_timers_reset"))
        self.countdown_reset.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
        self.countdown_reset.setAccessibleName(self.countdown_reset.text())
        self.countdown_reset.clicked.connect(self.reset_countdown)
        self.countdown_label = QLabel(format_seconds(saved_minutes * 60))
        self.countdown_label.setAccessibleName(text("island_timers_countdown"))
        self.countdown_label.setProperty("role", "island-timer-value")
        countdown_actions = QHBoxLayout()
        countdown_actions.setContentsMargins(0, 0, 0, 0)
        countdown_actions.addWidget(self.minutes)
        countdown_actions.addWidget(self.countdown_start)
        countdown_actions.addWidget(self.countdown_reset)
        countdown_actions.addWidget(self.countdown_label, 1)
        countdown_page = QWidget()
        countdown_layout = QVBoxLayout(countdown_page)
        countdown_layout.setContentsMargins(0, 0, 0, 0)
        countdown_layout.setSpacing(4)
        countdown_layout.addLayout(chips_row)
        countdown_layout.addLayout(countdown_actions)

        # Pomodoro page
        self.pomodoro_phase = QLabel(text("island_timers_focus"))
        self.pomodoro_phase.setAccessibleName(text("island_timers_phase"))
        self.pomodoro_phase.setProperty("role", "island-timer-phase")
        self.pomodoro_label = QLabel(format_seconds(ISLAND_POMODORO_FOCUS_S))
        self.pomodoro_label.setAccessibleName(text("island_timers_pomodoro"))
        self.pomodoro_label.setProperty("role", "island-timer-value")
        self.pomodoro_start = QPushButton(text("island_timers_start_pomodoro"))
        self.pomodoro_start.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
        self.pomodoro_start.setAccessibleName(self.pomodoro_start.text())
        self.pomodoro_start.clicked.connect(self.toggle_pomodoro)
        self.pomodoro_reset = QPushButton(text("island_timers_reset"))
        self.pomodoro_reset.setMinimumSize(ISLAND_HIT, ISLAND_HIT)
        self.pomodoro_reset.setAccessibleName(self.pomodoro_reset.text())
        self.pomodoro_reset.clicked.connect(self.reset_pomodoro)
        self.pomodoro_cycles = QLabel(
            text("island_timers_cycles").format(count=0)
        )
        self.pomodoro_cycles.setAccessibleName(self.pomodoro_cycles.text())
        self.pomodoro_cycles.setProperty("role", "muted")
        pomodoro_actions = QHBoxLayout()
        pomodoro_actions.setContentsMargins(0, 0, 0, 0)
        pomodoro_actions.addWidget(self.pomodoro_phase)
        pomodoro_actions.addWidget(self.pomodoro_label, 1)
        pomodoro_actions.addWidget(self.pomodoro_start)
        pomodoro_actions.addWidget(self.pomodoro_reset)
        pomodoro_page = QWidget()
        pomodoro_layout = QVBoxLayout(pomodoro_page)
        pomodoro_layout.setContentsMargins(0, 0, 0, 0)
        pomodoro_layout.setSpacing(4)
        pomodoro_layout.addLayout(pomodoro_actions)
        pomodoro_layout.addWidget(self.pomodoro_cycles)

        self.mode_stack = QStackedWidget()
        self.mode_stack.addWidget(stopwatch_page)
        self.mode_stack.addWidget(countdown_page)
        self.mode_stack.addWidget(pomodoro_page)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(self.modes)
        layout.addWidget(self.mode_stack, 1)

        self.ticker = QTimer(self)
        self.ticker.setInterval(1000)
        self.ticker.timeout.connect(self._tick)
        self._render()

    def preferred_height(self) -> int:
        return ISLAND_PAGE_HEIGHTS["timers"]

    def glance(self) -> tuple[str, int, str]:
        if self._is_running():
            return (
                self._running_text(),
                ISLAND_TIMER_PEEK_PRIORITY,
                text("island_timers_icon"),
            )
        return text("island_module_timers"), 0, text("island_timers_icon")

    def peek_text(self) -> str:
        if self._finished_text:
            return self._finished_text
        if self._is_running():
            return f"{text('island_module_timers')} {self._running_text()}"
        return text("island_timers_empty")

    def update_snapshot(self, _snapshot: Snapshot) -> None:
        return None

    def set_countdown_minutes(self, minutes: int) -> None:
        self.minutes.setValue(max(1, min(ISLAND_TIMER_MAX_SECONDS // 60, int(minutes))))
        if not self.countdown_running:
            self.countdown_remaining_s = float(self.minutes.value() * 60)
            self._render()

    def toggle_stopwatch(self) -> None:
        now = self._now()
        if self.stopwatch.is_running:
            self.stopwatch.pause(now)
        else:
            self.stopwatch.start(now)
        self._render()
        self._sync_ticker()

    def reset_stopwatch(self) -> None:
        self.stopwatch.reset()
        self._render()
        self._sync_ticker()

    def toggle_countdown(self) -> None:
        now = self._now()
        if self.countdown_running:
            if self.countdown_deadline is not None:
                self.countdown_remaining_s = max(
                    0.0, self.countdown_deadline - now,
                )
            self.countdown_running = False
        else:
            if self.countdown_remaining_s <= 0:
                self.countdown_remaining_s = float(self.minutes.value() * 60)
            if self.countdown_remaining_s <= 0:
                return
            self._save_preset()
            self.countdown_deadline = now + self.countdown_remaining_s
            self.countdown_running = True
            self._finished_text = ""
        self._render()
        self._sync_ticker()

    def reset_countdown(self) -> None:
        self.countdown_running = False
        self.countdown_deadline = None
        self.countdown_remaining_s = float(self.minutes.value() * 60)
        self._render()
        self._sync_ticker()

    def toggle_pomodoro(self) -> None:
        now = self._now()
        if self.pomodoro.is_running:
            self.pomodoro.pause(now)
        else:
            self.pomodoro.start(now)
        self._render()
        self._sync_ticker()

    def reset_pomodoro(self) -> None:
        self.pomodoro.reset()
        self._render()
        self._sync_ticker()

    def stop(self) -> None:
        self.ticker.stop()

    def _save_preset(self) -> None:
        if self.settings is None:
            return
        try:
            self.settings.set("island_timer_preset_minutes", self.minutes.value())
            save = getattr(self.settings, "save", None)
            if callable(save):
                save()
        except Exception:
            pass

    def _is_running(self) -> bool:
        return bool(
            self.stopwatch.is_running
            or self.countdown_running
            or self.pomodoro.is_running
        )

    def _running_text(self) -> str:
        now = self._now()
        if self.countdown_running and self.countdown_deadline is not None:
            return format_seconds(math.ceil(max(0.0, self.countdown_deadline - now)))
        if self.pomodoro.is_running:
            return format_seconds(self.pomodoro.remaining(now))
        if self.stopwatch.is_running:
            return format_seconds(self.stopwatch.elapsed(now))
        return "0:00"

    def _sync_ticker(self) -> None:
        running = self._is_running()
        if running and not self.ticker.isActive():
            self.ticker.start()
        elif not running and self.ticker.isActive():
            self.ticker.stop()
        if running != self._was_running:
            self._was_running = running
            self.running_changed.emit(running)
        self.glance_changed.emit()

    def _tick(self) -> None:
        now = self._now()
        if self.countdown_running and self.countdown_deadline is not None:
            if now >= self.countdown_deadline:
                self.countdown_running = False
                self.countdown_deadline = None
                self.countdown_remaining_s = 0.0
                self._finish(text("island_timers_countdown"))
        if self.pomodoro.is_running:
            events = self.pomodoro.advance(now)
            for event in events:
                if event == "focus_done":
                    self._finish(text("island_timers_focus"))
                elif event == "break_done":
                    self._finish(text("island_timers_break"))
                elif event == "long_break_done":
                    self._finish(text("island_timers_long_break"))
        self._render()
        self._sync_ticker()

    def _finish(self, label: str) -> None:
        self._finished_text = text("island_timers_finished_peek").format(
            label=label,
        )
        if self._beep_enabled():
            try:
                self._beep_callable()
            except Exception:
                pass
        self.timer_finished.emit(self._finished_text)

    def _beep_enabled(self) -> bool:
        if self.settings is None:
            return False
        try:
            return self.settings.get("island_timer_beep") is True
        except Exception:
            return False

    def _render(self) -> None:
        now = self._now()
        elapsed = self.stopwatch.elapsed(now)
        self.stopwatch_label.setText(format_seconds(elapsed))
        stopwatch_key = (
            "island_timers_pause"
            if self.stopwatch.is_running
            else "island_timers_stopwatch_start"
        )
        self.stopwatch_start.setText(text(stopwatch_key))
        self.stopwatch_start.setAccessibleName(self.stopwatch_start.text())

        if self.countdown_running and self.countdown_deadline is not None:
            remaining = max(0.0, self.countdown_deadline - now)
        else:
            remaining = self.countdown_remaining_s
        self.countdown_label.setText(format_seconds(math.ceil(remaining)))
        countdown_key = (
            "island_timers_pause"
            if self.countdown_running
            else "island_timers_start_countdown"
        )
        self.countdown_start.setText(text(countdown_key))
        self.countdown_start.setAccessibleName(self.countdown_start.text())

        phase = self.pomodoro.phase
        if phase == "focus":
            phase_key = "island_timers_focus"
        elif phase == "break":
            phase_key = "island_timers_break"
        elif phase == "long_break":
            phase_key = "island_timers_long_break"
        else:
            phase_key = "island_timers_focus"
        self.pomodoro_phase.setText(text(phase_key))
        remaining_pomodoro = self.pomodoro.remaining(now)
        if phase == "idle":
            remaining_pomodoro = ISLAND_POMODORO_FOCUS_S
        self.pomodoro_label.setText(format_seconds(remaining_pomodoro))
        pomodoro_key = (
            "island_timers_pause"
            if self.pomodoro.is_running
            else "island_timers_start_pomodoro"
        )
        self.pomodoro_start.setText(text(pomodoro_key))
        self.pomodoro_start.setAccessibleName(self.pomodoro_start.text())
        cycles = self.pomodoro.completed_focus
        self.pomodoro_cycles.setText(
            text("island_timers_cycles").format(count=cycles)
        )
        self.pomodoro_cycles.setAccessibleName(self.pomodoro_cycles.text())
