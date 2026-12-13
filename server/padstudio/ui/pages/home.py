from __future__ import annotations

from math import isfinite

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget,
)

from ..kit.card import Card
from ..metrics import PAGE_GAP
from ..services.models import Snapshot
from ..strings import text
from ..shell.pages import Page


class HomePage(Page):
    def __init__(self, settings, navigate, parent=None) -> None:
        super().__init__("home", parent)
        self.settings = settings
        self.navigate = navigate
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
