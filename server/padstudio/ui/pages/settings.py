from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QLabel, QPushButton, QTabWidget,
    QVBoxLayout, QWidget,
)

from padserver import __version__ as PADREMOTE_VERSION

from ..metrics import STUDIO_HIT
from ..shell.pages import Page


class _UpdateCheckBridge(QObject):
    finished = Signal(str)


_SECTIONS = (
    "General", "Behaviour", "Shortcuts", "Taskbar",
    "Privacy", "Performance", "Diagnostics", "About",
)


class SettingsPage(Page):
    def __init__(
        self, settings, check_for_update, export_diagnostics,
        set_autostart, parent=None,
    ) -> None:
        super().__init__("settings", parent)
        self.settings = settings
        self._check_for_update = check_for_update
        self._update_check_in_flight = False
        self._update_bridge = _UpdateCheckBridge(self)
        self._update_bridge.finished.connect(self._finish_update_check)
        self.tabs = QTabWidget(self)
        self.tabs.setProperty("role", "background")
        self.tabs.setAccessibleName("Settings sections")
        self.layout().addWidget(self.tabs)
        self.controls: dict[str, QWidget] = {}
        self._add_section("General", self._general())
        self._add_section("Behaviour", self._behaviour())
        self._add_section("Shortcuts", self._disabled_section(
            "Keyboard shortcuts will be configurable in milestone M41."
        ), enabled=False, reason="Keyboard shortcut editing is scheduled for M41.")
        self._add_section("Taskbar", self._disabled_section(
            "Taskbar controls will be available in milestone M49."
        ), enabled=False, reason="Taskbar controls are scheduled for M49.")
        self._add_section("Privacy", self._privacy())
        self._add_section("Performance", self._performance())
        self._add_section(
            "Diagnostics",
            self._diagnostics(check_for_update, export_diagnostics),
        )
        self._add_section("About", self._about())
        self.set_autostart = set_autostart
        control = self.controls["island_autostart"]
        if isinstance(control, QCheckBox):
            control.toggled.connect(self.set_autostart)

    def _add_section(
        self, title: str, content: QWidget, *, enabled: bool = True,
        reason: str = "",
    ) -> None:
        content.setProperty("role", "background")
        index = self.tabs.addTab(content, title)
        self.tabs.setTabEnabled(index, enabled)
        if reason:
            self.tabs.setTabToolTip(index, reason)

    def _form(self, parent: QWidget) -> QFormLayout:
        form = QFormLayout(parent)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        return form

    def _check(self, key: str, label: str, description: str = "") -> QCheckBox:
        control = QCheckBox(label)
        control.setChecked(self.settings.get(key) is True)
        control.setMinimumHeight(STUDIO_HIT)
        control.toggled.connect(lambda value, setting=key: self._save(setting, value))
        control.setAccessibleName(label)
        if description:
            control.setToolTip(description)
        self.controls[key] = control
        return control

    def _combo(self, key: str, label: str, choices: tuple[tuple[str, str], ...]):
        control = QComboBox()
        for value, display in choices:
            control.addItem(display, value)
        current = control.findData(self.settings.get(key))
        if current >= 0:
            control.setCurrentIndex(current)
        control.currentIndexChanged.connect(
            lambda _index, setting=key, widget=control:
            self._save(setting, widget.currentData())
        )
        control.setAccessibleName(label)
        self.controls[key] = control
        return control

    def _general(self) -> QWidget:
        page = QWidget()
        form = self._form(page)
        form.addRow(
            "Start PadRemote Island with Windows",
            self._check(
                "island_autostart", "Start Island automatically",
                "Changes the current-user Windows startup entry.",
            ),
        )
        form.addRow(
            "Studio after closing its window",
            self._combo("studio_background", "Studio background mode", (
                ("ask", "Ask each time"),
                ("yes", "Keep running in background"),
                ("no", "Quit Studio"),
            )),
        )
        return page

    def _behaviour(self) -> QWidget:
        page = QWidget()
        form = self._form(page)
        form.addRow("Island enabled", self._check(
            "island_enabled", "Show the PadRemote Island",
        ))
        form.addRow("Position edge", self._combo(
            "island_edge", "Island position edge", (
                ("top", "Top"),
                ("right", "Right"),
                ("bottom", "Bottom"),
                ("left", "Left"),
            ),
        ))
        form.addRow("Alignment", self._combo(
            "island_align", "Island alignment", (
                ("start", "Start"),
                ("center", "Center"),
                ("end", "End"),
            ),
        ))
        form.addRow("Open on", self._combo("island_open_on", "Open behavior", (
            ("click", "Click"),
            ("hover", "Hover"),
        )))
        form.addRow("Hide in full screen", self._check(
            "island_hide_fullscreen", "Hide Island in full-screen apps",
        ))
        return page

    @staticmethod
    def _disabled_section(message: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        label = QLabel(message)
        label.setWordWrap(True)
        label.setProperty("role", "muted")
        layout.addWidget(label)
        layout.addStretch(1)
        return page

    def _privacy(self) -> QWidget:
        page = QWidget()
        form = self._form(page)
        form.addRow(
            "PadRemote update check",
            self._check(
                "update_check_enabled", "Allow update checks",
                "When enabled, PadRemote queries GitHub Releases for the current "
                "version. No personal settings or files are sent.",
            ),
        )
        form.addRow(
            "Clipboard sync",
            self._check(
                "clipboard_sync_enabled", "Allow clipboard text sync to phone",
                "Clipboard text is sent only to your paired phone over the "
                "local PadRemote connection.",
            ),
        )
        form.addRow(
            "Clipboard history",
            self._check(
                "clipboard_history_enabled",
                "Enable clipboard history (memory only)",
                "Recent text stays in memory on this PC and is not saved to disk.",
            ),
        )
        form.addRow(
            "Privacy indicators",
            self._check(
                "island_privacy_dots",
                "Show camera and microphone activity dots",
                "Reads Windows camera and microphone privacy status locally.",
            ),
        )
        return page

    def _performance(self) -> QWidget:
        page = QWidget()
        form = self._form(page)
        form.addRow(
            "Performance mode",
            self._check(
                "performance_mode", "Enable performance mode",
                "Applies the existing PC performance profile when the PadRemote "
                "server next starts.",
            ),
        )
        form.addRow(
            "Smooth Guard",
            self._check(
                "smooth_guard_enabled",
                "Enable Smooth Guard",
                "Use the existing jitter readout and guard behavior.",
            ),
        )
        return page

    def _diagnostics(self, check_for_update, export_diagnostics) -> QWidget:
        page = QWidget()
        form = self._form(page)
        self.log_level = self._combo("log_level", "Log level", tuple(
            (level, level.title())
            for level in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
        ))
        form.addRow(
            "Logging (applied when the server starts)",
            self.log_level,
        )
        self.update_status = QLabel("Update check is opt-in in Privacy.")
        self.update_status.setWordWrap(True)
        self.check_update_button = QPushButton("Check for an update")
        self.check_update_button.clicked.connect(self._start_update_check)
        form.addRow("", self.check_update_button)
        form.addRow("", self.update_status)
        self.diagnostics_status = QLabel()
        self.diagnostics_status.setWordWrap(True)
        export_button = QPushButton("Export diagnostics")
        export_button.clicked.connect(
            lambda: export_diagnostics(self.diagnostics_status)
        )
        form.addRow("", export_button)
        form.addRow("", self.diagnostics_status)
        return page

    def _start_update_check(self) -> None:
        if self._update_check_in_flight:
            return
        self._update_check_in_flight = True
        self.check_update_button.setEnabled(False)
        self.update_status.setText("Checking for updates…")

        def check() -> None:
            try:
                status = self._check_for_update(self.settings)
            except (OSError, RuntimeError, ValueError) as exc:
                status = f"Update check unavailable: {exc}"
            try:
                self._update_bridge.finished.emit(status)
            except RuntimeError:
                return

        threading.Thread(
            target=check,
            name="padstudio-update-check",
            daemon=True,
        ).start()

    def _finish_update_check(self, status: str) -> None:
        self._update_check_in_flight = False
        self.check_update_button.setEnabled(True)
        self.update_status.setText(status)

    @staticmethod
    def _about() -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        version_text = f"PadRemote Studio version {PADREMOTE_VERSION}"
        version = QLabel(version_text)
        version.setAccessibleName(version_text)
        license_note = QLabel(
            "Icons: Lucide, ISC License. License text is included with the "
            "PadRemote icon assets."
        )
        license_note.setWordWrap(True)
        layout.addWidget(version)
        layout.addWidget(license_note)
        layout.addStretch(1)
        return page

    def _save(self, key: str, value: object) -> None:
        self.settings.set(key, value)
        self.settings.save()
