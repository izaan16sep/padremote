from __future__ import annotations

import os
from math import isfinite

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QGridLayout, QLabel, QProgressBar, QPushButton,
    QVBoxLayout, QWidget,
)

from ..kit.card import Card
from ..kit.banner import Banner
from ..metrics import (
    ISLAND_COEXIST_POLL_MS,
    ISLAND_PERCENT_SCALE,
    PAGE_GAP,
)
from ..island.geometry import island_size
from ..island.placement import Placement, compute_rect
from ..island.state import IslandState
from ..island.styles import style_for
from ..services.ipc_worker import IpcWorker
from ..services.models import Snapshot
from ..strings import text
from ..shell.pages import Page
from ...winapi.monitors import screen_descriptors
from ...winapi.windows_scan import overlapping_islands


class HomePage(Page):
    def __init__(
        self, settings, navigate, parent=None, *, theme_manager=None,
    ) -> None:
        super().__init__("home", parent)
        self.settings = settings
        self.navigate = navigate
        self.theme_manager = theme_manager
        self._conflict_scan_input = None
        self.conflict_host = QWidget(self)
        self.conflict_host_layout = QVBoxLayout(self.conflict_host)
        self.conflict_host_layout.setContentsMargins(0, 0, 0, 0)
        self.conflict_banner: Banner | None = None
        self.conflict_timer = QTimer(self)
        self.conflict_timer.setInterval(ISLAND_COEXIST_POLL_MS)
        self.conflict_timer.timeout.connect(self._request_conflict_scan)
        self._conflict_worker = IpcWorker(
            None,
            jobs={"conflicts": self._scan_conflicts},
        )
        self._conflict_worker.result.connect(self._conflict_result)
        self.track_label = QLabel(text("nothing_playing"))
        self.track_label.setAccessibleName(text("home_now_card"))
        self.phone_label = QLabel(text("server_unavailable"))
        self.phone_label.setAccessibleName(text("home_phone_card"))
        self.island_label = QLabel()
        self.island_label.setAccessibleName(text("home_island_card"))
        self._island_button = QPushButton()
        self._island_button.clicked.connect(self._toggle_island)
        self._phone_button = QPushButton(text("home_open_phone"))
        self._phone_button.setAccessibleName(text("home_open_phone"))
        self._phone_button.setAccessibleDescription(text("open_phone_description"))
        self._phone_button.clicked.connect(lambda: navigate("phone"))
        self._looks_button = QPushButton(text("home_open_looks"))
        self._looks_button.setAccessibleName(text("home_open_looks"))
        self._looks_button.setAccessibleDescription(text("open_looks_description"))
        self._looks_button.clicked.connect(lambda: navigate("looks"))
        self._island_button.setAccessibleDescription(
            text("toggle_island_description")
        )
        self._stats: dict[str, QProgressBar] = {}
        self._stat_labels: dict[str, QLabel] = {}

        grid = QGridLayout()
        grid.setSpacing(PAGE_GAP)
        grid.addWidget(self._make_card(
            "home_now_card", (self.track_label,),
        ), 0, 0)
        grid.addWidget(self._make_card(
            "home_phone_card", (self.phone_label, self._phone_button),
        ), 0, 1)
        grid.addWidget(self._make_card(
            "home_island_card", (self.island_label, self._island_button),
        ), 1, 0)
        grid.addWidget(self._system_card(), 1, 1)
        self.layout().addWidget(self.conflict_host)
        self.conflict_host.hide()
        self.layout().addLayout(grid)
        self.layout().addWidget(self._looks_button, alignment=Qt.AlignmentFlag.AlignLeft)
        self.layout().addStretch(1)
        self._update_island()

    def update_snapshot(self, snapshot: Snapshot) -> None:
        if snapshot.media.status in {"playing", "paused"} and snapshot.media.title:
            self.track_label.setText(
                f"{snapshot.media.title} - {snapshot.media.artist}"
                if snapshot.media.artist else snapshot.media.title
            )
        else:
            self.track_label.setText(text("nothing_playing"))
        if not snapshot.phone.available:
            self.phone_label.setText(text("server_unavailable"))
        elif snapshot.phone.connected:
            self.phone_label.setText(text("phone_connected"))
        else:
            self.phone_label.setText(text("phone_waiting"))
        self._update_stat("cpu", snapshot.system.cpu)
        self._update_stat("memory", snapshot.system.ram)
        self._update_stat("gpu", snapshot.system.gpu)

    def _make_card(self, title_key: str, widgets: tuple[QWidget, ...]) -> Card:
        card = Card()
        card.setProperty("role", "card")
        layout = QVBoxLayout(card)
        title = QLabel(text(title_key))
        title.setAccessibleName(text(title_key))
        layout.addWidget(title)
        for widget in widgets:
            layout.addWidget(widget)
        return card

    def _system_card(self) -> Card:
        card = self._make_card("home_system_card", ())
        layout = card.layout()
        for key, label_key in (
            ("cpu", "home_cpu"),
            ("memory", "home_memory"),
            ("gpu", "home_gpu"),
        ):
            line = QWidget(card)
            row = QGridLayout(line)
            label = QLabel(text(label_key), line)
            value = QLabel(text("not_available"), line)
            bar = QProgressBar(line)
            bar.setRange(0, 100)
            bar.setTextVisible(False)
            bar.setAccessibleName(text(label_key))
            bar.setAccessibleDescription(text("system_stat_description"))
            row.addWidget(label, 0, 0)
            row.addWidget(value, 0, 1)
            row.addWidget(bar, 1, 0, 1, 2)
            layout.addWidget(line)
            self._stat_labels[key] = value
            self._stats[key] = bar
        return card

    def _update_stat(self, key: str, value: float | None) -> None:
        if (
            value is None or isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not isfinite(value)
        ):
            self._stat_labels[key].setText(text("not_available"))
            self._stats[key].setValue(0)
            self._stats[key].setVisible(False)
            return
        percentage = max(0, min(100, round(float(value))))
        self._stat_labels[key].setText(f"{percentage}%")
        self._stats[key].setValue(percentage)
        self._stats[key].setVisible(True)

    def _update_island(self) -> None:
        enabled = self.settings.get("island_enabled") is True
        self.island_label.setText(text(
            "island_visible" if enabled else "island_hidden"
        ))
        self._island_button.setText(text(
            "home_hide_island" if enabled else "home_show_island"
        ))
        self._island_button.setAccessibleName(self._island_button.text())

    def _toggle_island(self) -> None:
        enabled = self.settings.get("island_enabled") is not True
        self.settings.set("island_enabled", enabled)
        self.settings.save()
        self._update_island()

    def _request_conflict_scan(self) -> None:
        if self.settings.get("island_enabled") is not True:
            self._show_conflict(None)
            return
        application = self._qt_application()
        screens = screen_descriptors(application) if application else []
        if not screens:
            return
        scale = self.settings.get("island_scale")
        if isinstance(scale, bool) or not isinstance(scale, int):
            scale = ISLAND_PERCENT_SCALE
        size = island_size(
            IslandState.COMPACT,
            scale=scale,
            style_id=style_for(self.settings.get("island_style")).id,
        )
        placement = Placement(
            monitor=self.settings.get("island_monitor"),
            edge=self.settings.get("island_edge"),
            align=self.settings.get("island_align"),
            offset_dp=self.settings.get("island_offset_dp"),
            along_dp=self.settings.get("island_offset_along_dp"),
            shape=self.settings.get("island_shape"),
            size_preset=self.settings.get("island_size_preset"),
        )
        try:
            rect = compute_rect(
                placement, screens, (size.width, size.height),
            )
        except (TypeError, ValueError):
            return
        ignored = self.settings.get("island_conflict_ignored")
        self._conflict_scan_input = (
            rect,
            tuple(ignored) if isinstance(ignored, list) else (),
            scale / ISLAND_PERCENT_SCALE,
            os.getpid(),
        )
        self._conflict_worker.request({"t": "conflicts"})

    def _scan_conflicts(self):
        scan_input = self._conflict_scan_input
        if scan_input is None:
            return []
        rect, ignored, scale, current_pid = scan_input
        return overlapping_islands(
            rect,
            ignored,
            scale=scale,
            current_pid=current_pid,
        )

    def _conflict_result(self, response: object) -> None:
        if not isinstance(response, dict) or response.get("ok") is not True:
            return
        value = response.get("value")
        name = (
            value[0]
            if isinstance(value, list)
            and value
            and isinstance(value[0], str)
            else None
        )
        self._show_conflict(name)

    def _show_conflict(self, name: str | None) -> None:
        if not name:
            if self.conflict_banner is not None:
                self.conflict_host_layout.removeWidget(self.conflict_banner)
                self.conflict_banner.deleteLater()
                self.conflict_banner = None
            self.conflict_host.hide()
            return
        if self.conflict_banner is not None:
            if self.conflict_banner.message.text().endswith(f"({name}) overlaps this spot."):
                return
            self.conflict_host_layout.removeWidget(self.conflict_banner)
            self.conflict_banner.deleteLater()
        if self.theme_manager is None:
            from ..theme_manager import ThemeManager
            self.theme_manager = ThemeManager.instance()
        if self.theme_manager is None:
            return
        actions = (
            (text("island_conflict_left"), lambda: self._move_to_top("start")),
            (text("island_conflict_right"), lambda: self._move_to_top("end")),
            (text("island_conflict_hide"), self._hide_island),
            (text("island_conflict_ignore"), lambda: self._ignore_conflict(name)),
        )
        self.conflict_banner = Banner(
            f"Another island-style app ({name}) overlaps this spot.",
            self.theme_manager,
            actions,
            self.conflict_host,
            variant="warning",
        )
        self.conflict_host_layout.addWidget(self.conflict_banner)
        self.conflict_host.show()

    def _move_to_top(self, alignment: str) -> None:
        self.settings.data = self.settings.update_atomically({
            "island_edge": "top",
            "island_align": alignment,
        })
        self._request_conflict_scan()

    def _hide_island(self) -> None:
        self.settings.set("island_enabled", False)
        self.settings.save()
        self._update_island()

    def _ignore_conflict(self, name: str) -> None:
        ignored = self.settings.get("island_conflict_ignored")
        names = list(ignored) if isinstance(ignored, list) else []
        names.append(name)
        self.settings.set("island_conflict_ignored", names)
        self.settings.save()
        self._show_conflict(None)

    def _qt_application(self):
        return QApplication.instance()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._request_conflict_scan()
        self.conflict_timer.start()

    def hideEvent(self, event) -> None:
        self.conflict_timer.stop()
        super().hideEvent(event)

    def closeEvent(self, event) -> None:
        self.conflict_timer.stop()
        self._conflict_worker.stop()
        super().closeEvent(event)
