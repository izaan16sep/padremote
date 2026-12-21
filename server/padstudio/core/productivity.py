from __future__ import annotations

import json
import time
from pathlib import Path
from uuid import uuid4


class ProductivityStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.notes: list[str] = []
        self.todos: list[dict[str, object]] = []
        self.load()

    def load(self) -> None:
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(value, dict):
            return
        notes = value.get("notes")
        todos = value.get("todos")
        if isinstance(notes, list):
            self.notes = [
                item[:2000] for item in notes
                if isinstance(item, str) and item.strip()
            ][:100]
        if isinstance(todos, list):
            self.todos = [
                {
                    "id": item["id"],
                    "text": item["text"][:256],
                    "done": item["done"] is True,
                }
                for item in todos[:100]
                if isinstance(item, dict)
                and isinstance(item.get("id"), str)
                and isinstance(item.get("text"), str)
                and isinstance(item.get("done"), bool)
            ]

    def add_note(self, text: str) -> bool:
        value = text.strip()[:2000] if isinstance(text, str) else ""
        if not value:
            return False
        self.notes.insert(0, value)
        del self.notes[100:]
        self.save()
        return True

    def add_todo(self, text: str) -> bool:
        value = text.strip()[:256] if isinstance(text, str) else ""
        if not value:
            return False
        self.todos.insert(0, {"id": uuid4().hex, "text": value, "done": False})
        del self.todos[100:]
        self.save()
        return True

    def set_todo_done(self, todo_id: str, done: bool) -> bool:
        for item in self.todos:
            if item["id"] == todo_id:
                item["done"] = bool(done)
                self.save()
                return True
        return False

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps({"notes": self.notes, "todos": self.todos}, indent=2),
            encoding="utf-8",
        )
        temporary.replace(self.path)


class TimerList:
    def __init__(self) -> None:
        self._timers: dict[str, tuple[str, float]] = {}

    def add(self, seconds: int, label: str = "Timer", now: float | None = None) -> str:
        if isinstance(seconds, bool) or not isinstance(seconds, int) or seconds <= 0:
            raise ValueError("timer duration must be a positive number of seconds")
        timer_id = uuid4().hex
        deadline = (time.monotonic() if now is None else now) + seconds
        self._timers[timer_id] = (str(label)[:64] or "Timer", deadline)
        return timer_id

    def remaining(self, now: float | None = None) -> list[tuple[str, int]]:
        current = time.monotonic() if now is None else now
        return [
            (label, max(0, round(deadline - current)))
            for label, deadline in self._timers.values()
        ]

    def pop_finished(self, now: float | None = None) -> list[str]:
        current = time.monotonic() if now is None else now
        finished = [
            timer_id for timer_id, (_, deadline) in self._timers.items()
            if deadline <= current
        ]
        labels = [self._timers.pop(timer_id)[0] for timer_id in finished]
        return labels


class Stopwatch:
    def __init__(self) -> None:
        self._started_at: float | None = None
        self._elapsed_before_pause = 0.0

    def start(self, now: float | None = None) -> None:
        if self._started_at is None:
            self._started_at = time.monotonic() if now is None else now

    def pause(self, now: float | None = None) -> None:
        if self._started_at is not None:
            current = time.monotonic() if now is None else now
            self._elapsed_before_pause += max(0.0, current - self._started_at)
            self._started_at = None

    def reset(self) -> None:
        self._started_at = None
        self._elapsed_before_pause = 0.0

    @property
    def is_running(self) -> bool:
        return self._started_at is not None

    def elapsed(self, now: float | None = None) -> float:
        if self._started_at is None:
            return self._elapsed_before_pause
        current = time.monotonic() if now is None else now
        return self._elapsed_before_pause + max(0.0, current - self._started_at)


class PomodoroTimer:
    """25/5 focus and break timer with a 15 minute long break every 4 cycles."""

    def __init__(
        self,
        *,
        focus_s: int = 25 * 60,
        break_s: int = 5 * 60,
        long_break_s: int = 15 * 60,
        cycles: int = 4,
    ) -> None:
        self.focus_s = max(1, int(focus_s))
        self.break_s = max(1, int(break_s))
        self.long_break_s = max(1, int(long_break_s))
        self.cycles = max(1, int(cycles))
        self.phase = "idle"
        self.completed_focus = 0
        self._elapsed = 0.0
        self._started_at: float | None = None

    @property
    def is_running(self) -> bool:
        return self._started_at is not None

    def duration_s(self, phase: str | None = None) -> int:
        name = self.phase if phase is None else phase
        if name == "focus":
            return self.focus_s
        if name == "break":
            return self.break_s
        if name == "long_break":
            return self.long_break_s
        return 0

    def start(self, now: float | None = None) -> None:
        current = time.monotonic() if now is None else now
        if self.phase == "idle":
            self.phase = "focus"
            self._elapsed = 0.0
        if self._started_at is None:
            self._started_at = current

    def pause(self, now: float | None = None) -> None:
        if self._started_at is not None:
            current = time.monotonic() if now is None else now
            self._elapsed += max(0.0, current - self._started_at)
            self._started_at = None

    def reset(self) -> None:
        self.phase = "idle"
        self.completed_focus = 0
        self._elapsed = 0.0
        self._started_at = None

    def elapsed(self, now: float | None = None) -> float:
        if self._started_at is None:
            return self._elapsed
        current = time.monotonic() if now is None else now
        return self._elapsed + max(0.0, current - self._started_at)

    def remaining(self, now: float | None = None) -> int:
        if self.phase == "idle":
            return 0
        return max(0, round(self.duration_s() - self.elapsed(now)))

    def advance(self, now: float) -> list[str]:
        """Advance to *now* and return phase transition event names."""
        if self.phase == "idle" or self._started_at is None:
            return []
        self._elapsed += max(0.0, float(now) - self._started_at)
        self._started_at = float(now)
        events: list[str] = []
        while self._elapsed >= self.duration_s():
            self._elapsed -= self.duration_s()
            if self.phase == "focus":
                self.completed_focus += 1
                events.append("focus_done")
                if self.completed_focus % self.cycles == 0:
                    self.phase = "long_break"
                    events.append("long_break")
                else:
                    self.phase = "break"
                    events.append("break")
            elif self.phase in {"break", "long_break"}:
                events.append(f"{self.phase}_done")
                self.phase = "focus"
                events.append("focus")
        return events
