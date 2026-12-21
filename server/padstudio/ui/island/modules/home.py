from __future__ import annotations

import math

from PySide6.QtCore import QDateTime, QLocale, QTimer, Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from ...kit.pill import Pill
from ...metrics import (
    ISLAND_HOME_PRIORITY,
    ISLAND_MILLISECONDS_PER_SECOND,
    ISLAND_PAGE_HEIGHTS,
)
from ...services.models import Snapshot
from ...strings import text


ISLAND_MINUTE_MS = 60 * ISLAND_MILLISECONDS_PER_SECOND


def next_minute_delay_ms(now_ms: int) -> int:
    """Milliseconds until the next whole minute for a wall-clock value."""
    remainder = max(0, int(now_ms)) % ISLAND_MINUTE_MS
    return ISLAND_MINUTE_MS - remainder


class HomeModule(QWidget):
    """Large locale clock, phone chip and one system line (M33.5)."""

    glance_changed = Signal()

    def __init__(
        self,
        parent=None,
        *,
        clock=None,
        locale=None,
    ) -> None:
        super().__init__(parent)
        self.snapshot: Snapshot | None = None
        self._clock = clock or QDateTime.currentDateTime
        self._locale = locale or QLocale.system()
        self.clock = QLabel()
        self.clock.setAccessibleName(text("island_home_clock"))
        self.clock.setProperty("role", "island-clock")
        self.date = QLabel()
        self.date.setAccessibleName(text("island_home_date"))
        self.phone_chip = Pill()
        self.phone_chip.setAccessibleName(text("island_home_status"))
        # Kept as an alias for callers that used the first implementation.
        self.status = self.phone_chip
        self.battery = QLabel()
        self.battery.setAccessibleName(text("island_home_battery"))
        self.battery.setProperty("role", "muted")
        self.system = QLabel()
        self.system.setAccessibleName(text("island_home_system"))
        self.system.setProperty("role", "muted")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(self.clock)
        layout.addWidget(self.date)
        layout.addWidget(self.phone_chip)
        layout.addWidget(self.battery)
        layout.addWidget(self.system)
        self.minute_timer = QTimer(self)
        self.minute_timer.setSingleShot(True)
        self.minute_timer.timeout.connect(self._minute_tick)
        self.second_timer = QTimer(self)
        self.second_timer.setInterval(ISLAND_MILLISECONDS_PER_SECOND)
        self.second_timer.timeout.connect(self._update_clock)
        self.battery.setVisible(False)
        self._update_clock()
        self._schedule_minute()

    def preferred_height(self) -> int:
        return ISLAND_PAGE_HEIGHTS["home"]

    def glance(self) -> tuple[str, int, str]:
        return self.clock.text(), ISLAND_HOME_PRIORITY, text("island_home_icon")

    def update_snapshot(self, snapshot: Snapshot) -> None:
        self.snapshot = snapshot
        phone = snapshot.phone
        if not phone.available:
            status_key = "server_unavailable"
        elif phone.connected:
            status_key = "phone_connected"
        else:
            status_key = "phone_waiting"
        label = text(status_key)
        self.phone_chip.setText(label)
        self.phone_chip.setAccessibleName(label)
        self.phone_chip.set_status(
            "connected" if phone.connected and phone.available
            else "waiting" if phone.available else None
        )
        battery = snapshot.system.battery
        battery_available = (
            isinstance(battery, (int, float))
            and not isinstance(battery, bool)
            and math.isfinite(battery)
        )
        self.battery.setVisible(battery_available)
        if battery_available:
            self.battery.setText(
                f"{text('island_home_battery')} {round(battery)}%"
            )
        else:
            self.battery.setText("")
        self.system.setText(
            f"{text('system_cpu')} {self._percent(snapshot.system.cpu)}"
            f" · {text('system_ram')} {self._percent(snapshot.system.ram)}"
        )

    def next_delay_ms(self) -> int:
        return next_minute_delay_ms(self._now_ms())

    def _now_ms(self) -> int:
        current = self._clock()
        return current.time().msecsSinceStartOfDay()

    def _schedule_minute(self) -> None:
        self._minute_delay_ms = self.next_delay_ms()
        self.minute_timer.start(self._minute_delay_ms)

    def _minute_tick(self) -> None:
        self._update_clock()
        self._schedule_minute()

    def _update_clock(self) -> None:
        current = self._clock()
        self.clock.setText(
            self._locale.toString(
                current.time(), QLocale.FormatType.ShortFormat,
            )
        )
        self.date.setText(
            self._locale.toString(
                current.date(), QLocale.FormatType.LongFormat,
            )
        )
        self.glance_changed.emit()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.minute_timer.stop()
        if not self.second_timer.isActive():
            self.second_timer.start()
        self._update_clock()

    def hideEvent(self, event) -> None:
        self.second_timer.stop()
        self._schedule_minute()
        super().hideEvent(event)

    def stop(self) -> None:
        self.minute_timer.stop()
        self.second_timer.stop()

    @staticmethod
    def _percent(value: object) -> str:
        if (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
        ):
            return f"{round(value)}%"
        return text("not_available")
