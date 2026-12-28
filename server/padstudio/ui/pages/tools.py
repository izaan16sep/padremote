from __future__ import annotations

import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QMessageBox,
    QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from ...core.catalog import ToolCatalog
from ...core.runner import Runner
from ...core.slots import SlotModel
from ...core.tool_manager import ToolManager
from ...core.tool_rules import (
    ADAPTER_STOP_ARGV, SLOT_GROUPS, TOOL_DESCRIPTIONS, TOOL_ICONS,
    has_documented_stop, status_from_flags, supports_start,
)
from ...core.winget import WingetInstaller, resolve_catalogue_package
from ..focus import set_visual_tab_order
from ..kit.collapsible import Collapsible
from ..kit.focus_ring import install_composite_lineedit_ring
from ..kit.search_field import SearchField
from ..kit.tool_card import ToolCard
from ..metrics import (
    BUTTON_HEIGHT, PAGE_GAP, TOOL_SEARCH_THRESHOLD, TOOL_STATUS_POLL_MS,
    WINGET_INSTALL_BUTTON_MIN_WIDTH,
)
from ..services.install_worker import InstallConfirmDialog, WingetInstallBridge
from ..shell.pages import Page
from ..strings import text


class _ToolBridge(QObject):
    status_ready = Signal(object)
    action_done = Signal(str, str, bool, str)


class _StatusHandle:
    def __init__(self, card: ToolCard) -> None:
        self._card = card

    def setText(self, value: str) -> None:
        message = str(value)
        label = self._card.note_label
        label.setText(message)
        label.setAccessibleName(message)
        label.setAccessibleDescription(message)
        label.setVisible(bool(message))


class _ButtonHandle:
    def __init__(self, card: ToolCard, role: str = "") -> None:
        self._card = card
        self.role = role
        self.enabled = True

    def setEnabled(self, value: bool) -> None:
        self.enabled = bool(value)
        if self.role and self.role == self._card.action_id:
            self._card.action_button.setEnabled(self.enabled)


class ToolsPage(Page):
    """M38 Tools page: grouped ToolCards, 5 s visible-only refresh, winget flow."""

    open_settings_requested = Signal(str)

    def __init__(
        self, settings, theme_manager, *, tool_manager=None, slot_model=None,
        winget=None, catalog_items=None, status_probe=None, parent=None,
        confirm_install=None, confirm_replace=None,
    ) -> None:
        super().__init__("tools", parent)
        self.settings = settings
        self.theme_manager = theme_manager
        self.tool_manager = tool_manager or ToolManager()
        self.slot_model = slot_model or SlotModel()
        self.winget = winget or WingetInstaller(Runner())
        self.catalog_items = (
            list(catalog_items) if catalog_items is not None
            else ToolCatalog(Path(__file__).resolve().parents[2] / "data" / "tools.json").load()
        )
        self.status_probe = status_probe
        self._confirm_install = confirm_install
        self._confirm_replace = confirm_replace
        self._cards: dict[str, ToolCard] = {}
        self._states: dict[str, str] = {}
        self._status_in_flight = False
        self._status_queued = False
        self._action_in_flight = False
        self.refresh_count = 0
        self.action_count = 0
        self._install_lines: list[str] = []
        self._install_label = ""

        self.layout().setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setAccessibleName(text("tools_title"))
        self.content = QWidget()
        self.content.setProperty("role", "background")
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(PAGE_GAP)

        self.search_field = SearchField(parent=self.content)
        self.search_field.setVisible(len(self.catalog_items) > TOOL_SEARCH_THRESHOLD)
        self.search_field.search_changed.connect(self._rebuild_groups)
        self.content_layout.addWidget(self.search_field)

        self.feedback_label = QLabel("", self.content)
        self.feedback_label.setWordWrap(True)
        self.feedback_label.setVisible(False)
        self.content_layout.addWidget(self.feedback_label)

        self.groups_container = QWidget(self.content)
        self.groups_container.setProperty("role", "background")
        self.groups_layout = QVBoxLayout(self.groups_container)
        self.groups_layout.setContentsMargins(0, 0, 0, 0)
        self.groups_layout.setSpacing(PAGE_GAP)
        self.content_layout.addWidget(self.groups_container, 1)

        self.available_collapsible = Collapsible(
            text("tools_available_to_install"), self.content,
            expanded=False, theme_manager=theme_manager,
        )

        # Legacy manual winget row preserved for R35 reachability.
        self.install_section = self._build_winget_section()
        self.content_layout.addWidget(self.install_section)
        self.tool_rows = {}
        scroll.setWidget(self.content)
        self.layout().addWidget(scroll)

        self.refresh_timer = QTimer(self)
        self._timer = self.refresh_timer
        self.refresh_timer.setInterval(TOOL_STATUS_POLL_MS)
        self.refresh_timer.timeout.connect(self.refresh_status)
        self._bridge = _ToolBridge(self)
        self._bridge.status_ready.connect(self._apply_status)
        self._bridge.action_done.connect(self._finish_tool_action)
        self.install_bridge = WingetInstallBridge(self)
        self.install_bridge.log_line.connect(self._on_install_log)
        self.install_bridge.finished.connect(self._on_install_finished)

        for item in self.catalog_items:
            self._make_card(item)
        self._rebuild_groups()

    def _item_for(self, tool_id: str) -> dict | None:
        return next(
            (item for item in self.catalog_items if item.get("id") == tool_id), None,
        )

    def _make_card(self, item: dict) -> ToolCard:
        tool_id = item["id"]
        name = item.get("name", tool_id)
        desc_key = TOOL_DESCRIPTIONS.get(tool_id)
        description = text(desc_key) if desc_key else name
        card = ToolCard(
            tool_id, name, description, self.theme_manager,
            status="not_installed",
            can_stop=has_documented_stop(tool_id, self.tool_manager),
            supports_start=supports_start(tool_id),
            icon_name=TOOL_ICONS.get(tool_id, "wrench"),
            parent=self.content,
        )
        card.actionTriggered.connect(self._on_card_action)
        self._cards[tool_id] = card
        self._states[tool_id] = "not_installed"
        self.tool_rows[tool_id] = (
            _StatusHandle(card),
            _ButtonHandle(card, "start"),
            _ButtonHandle(card, "stop"),
        )
        return card

    def _section_card(self, title_value: str, cards: list[ToolCard], parent) -> QFrame:
        box = QFrame(parent)
        box.setProperty("role", "section-card")
        layout = QVBoxLayout(box)
        header = QLabel(title_value, box)
        header.setAccessibleName(title_value)
        font = QFont(header.font())
        font.setWeight(QFont.Weight.DemiBold)
        header.setFont(font)
        layout.addWidget(header)
        grid_host = QWidget(box)
        grid = QGridLayout(grid_host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(PAGE_GAP)
        for column in range(2):
            grid.setColumnStretch(column, 1)
        for index, card in enumerate(cards):
            row, col = divmod(index, 2)
            grid.addWidget(card, row, col)
            card.show()
        layout.addWidget(grid_host)
        return box

    def _park_cards(self) -> None:
        """Detach cards before their old section containers are deleted."""
        for card in self._cards.values():
            card.hide()
            card.setParent(self.content)

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is None:
                continue
            if widget is self.available_collapsible:
                continue
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()

    def _rebuild_groups(self, *_args) -> None:
        query = self.search_field.text().strip().casefold()
        self._park_cards()
        self._clear_layout(self.groups_layout)
        self._clear_layout(self.available_collapsible.content_layout)
        available_sections: list[QFrame] = []
        for slot, title_key in SLOT_GROUPS:
            group_label = text(title_key)
            installed_cards, missing_cards = [], []
            for item in self.catalog_items:
                if item.get("slot") != slot:
                    continue
                card = self._cards[item["id"]]
                haystack = f"{item.get('name', '')} {card.description_label.text()} {group_label}".casefold()
                if query and query not in haystack:
                    continue
                if self._states.get(item["id"]) == "not_installed":
                    missing_cards.append(card)
                else:
                    installed_cards.append(card)
            if installed_cards:
                self.groups_layout.addWidget(
                    self._section_card(group_label, installed_cards, self.groups_container)
                )
            if missing_cards:
                available_sections.append(
                    self._section_card(group_label, missing_cards, self.available_collapsible.content)
                )
        for section in available_sections:
            self.available_collapsible.add_widget(section)
        self.groups_layout.addWidget(self.available_collapsible)
        self.available_collapsible.setVisible(bool(available_sections))
        QTimer.singleShot(0, self._sync_tab_order)

    def _sync_tab_order(self) -> None:
        if not self.isVisible():
            return
        self.content.layout().activate()
        set_visual_tab_order(self)

    def _build_winget_section(self) -> QFrame:
        box = QFrame(self.content)
        box.setProperty("role", "section-card")
        layout = QVBoxLayout(box)
        label = QLabel(text("tools_install_section"), box)
        label.setAccessibleName(text("tools_install_section"))
        layout.addWidget(label)
        row = QHBoxLayout()
        self.winget_package = QComboBox(box)
        self.winget_package.setEditable(True)
        self.winget_package.addItems([
            "Rainmeter.Rainmeter", "LivelyWallpaper.Lively", "Microsoft.PowerToys",
            "Flow-Launcher.Flow-Launcher", "Seelen.SeelenUI",
        ])
        self.winget_package.setAccessibleName(text("tools_install_section"))
        self.winget_package.setAccessibleDescription(text("tools_install_section"))
        line_edit = self.winget_package.lineEdit()
        line_edit.setObjectName("winget-package-input")
        line_edit.setAccessibleName(text("tools_install_section"))
        line_edit.setAccessibleDescription(text("tools_install_section"))
        install_composite_lineedit_ring(line_edit, self.theme_manager)
        self.winget_install = QPushButton(text("tools_install_button"), box)
        self.winget_install.setMinimumHeight(BUTTON_HEIGHT)
        self.winget_install.setMinimumWidth(WINGET_INSTALL_BUTTON_MIN_WIDTH)
        self.winget_install.setProperty("role", "primary")
        self.winget_install.setAccessibleDescription(text("tools_install_section"))
        self.winget_install.setAccessibleName(text("tools_install_button"))
        self.winget_install.clicked.connect(
            lambda _c=False: self.install_package(self.winget_package.currentText().strip())
        )
        row.addWidget(self.winget_package, 1)
        row.addWidget(self.winget_install)
        layout.addLayout(row)
        self.winget_log = QLabel("", box)
        self.winget_log.setWordWrap(True)
        self.winget_log.setAccessibleName(text("tools_install_section"))
        self.winget_log.setVisible(False)
        layout.addWidget(self.winget_log)
        return box

    def on_show(self) -> None:
        self._activate()

    def on_hide(self) -> None:
        self.refresh_timer.stop()
        self._status_queued = False

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._activate()

    def hideEvent(self, event) -> None:
        self.on_hide()
        super().hideEvent(event)

    def _activate(self) -> None:
        if self.refresh_timer.isActive():
            return
        self.refresh_timer.start(TOOL_STATUS_POLL_MS)
        self.refresh_status()

    def _probe_now(self) -> dict[str, dict]:
        if self.status_probe is not None:
            return self.status_probe(list(self._cards))
        from ...core.tool_rules import collect_tool_status
        return collect_tool_status(
            list(self._cards), self.tool_manager,
            island_enabled=self.settings.get("island_enabled") is True,
        )

    def refresh_status(self) -> None:
        if self._status_in_flight:
            self._status_queued = True
            return
        self._status_in_flight = True
        self.refresh_count += 1

        def work() -> None:
            try:
                results = self._probe_now()
            except Exception as exc:
                results = {
                    tool_id: {"installed": False, "running": False, "error": str(exc)}
                    for tool_id in self._cards
                }
            try:
                self._bridge.status_ready.emit(results)
            except RuntimeError:
                pass  # Page and bridge were deleted while probing.

        threading.Thread(target=work, name="padstudio-tool-status", daemon=True).start()

    def wait_for_refresh(self, app=None, timeout_s: float = 3.0) -> bool:
        from PySide6.QtWidgets import QApplication
        app = app or QApplication.instance()
        deadline = time.monotonic() + timeout_s
        while (self._status_in_flight or self._action_in_flight) and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        app.processEvents()
        return not (self._status_in_flight or self._action_in_flight)

    def _apply_status(self, results: dict) -> None:
        self._status_in_flight = False
        membership_changed = False
        for tool_id, info in results.items():
            card = self._cards.get(tool_id)
            if card is None or not isinstance(info, dict):
                continue
            state = status_from_flags(
                info.get("installed") is True, info.get("running") is True,
            )
            if info.get("error") and not info.get("installed"):
                state = "error"
            if state == "not_installed" and self._states.get(tool_id) != "not_installed":
                membership_changed = True
            elif state != "not_installed" and self._states.get(tool_id) == "not_installed":
                membership_changed = True
            self._states[tool_id] = state
            card.can_stop = has_documented_stop(tool_id, self.tool_manager)
            error_note = ""
            if info.get("error"):
                error_note = f"{card.name_label.text()}: {info['error']}"
            card.set_status(state, note=error_note)
        if membership_changed:
            self._rebuild_groups()
        if self._status_queued:
            self._status_queued = False
            if self.refresh_timer.isActive():
                self.refresh_status()

    def set_tool_status(self, tool_id: str, state: str) -> None:
        if tool_id not in self._cards:
            return
        previous = self._states.get(tool_id)
        self._states[tool_id] = state
        self._cards[tool_id].set_status(state)
        if (previous == "not_installed") != (state == "not_installed"):
            self._rebuild_groups()

    def _on_card_action(self, tool_id: str, action: str) -> None:
        item = self._item_for(tool_id)
        if item is None:
            return
        if action == "open_settings":
            self.open_settings_requested.emit(tool_id)
            return
        if action == "install":
            self.install_tool(tool_id)
            return
        self._start_tool_action(item, action)

    def _start_tool_action(self, item: dict, action: str) -> None:
        if self._action_in_flight:
            return
        tool_id = item["id"]
        name = item.get("name", tool_id)
        slot = item["slot"]
        previous = self.slot_model.active.get(slot) if action == "start" else None
        if previous and previous != tool_id and self.tool_manager.is_running(previous):
            if self._confirm_replace is not None:
                replace = self._confirm_replace(previous, tool_id)
            else:
                replace = QMessageBox.question(
                    self.window(), text("tools_replace_title"),
                    text("tools_replace_prompt").format(
                        previous=previous, tool=tool_id, slot=slot,
                    ),
                ) == QMessageBox.StandardButton.Yes
            if not replace:
                return
        else:
            previous = None
        self._action_in_flight = True
        card = self._cards[tool_id]
        card.set_busy(True)

        def work() -> None:
            try:
                if action == "start" and previous:
                    self.tool_manager.stop(previous)
                    self.slot_model.set(slot, None)
                if action == "start":
                    ok, message = self.tool_manager.start(tool_id)
                else:
                    ok, message = self._stop_tool(tool_id)
            except Exception as exc:
                ok, message = False, str(exc)
            try:
                self._bridge.action_done.emit(tool_id, action, bool(ok), str(message))
            except RuntimeError:
                pass  # Page and bridge were deleted while running the action.

        threading.Thread(target=work, name="padstudio-tool-action", daemon=True).start()

    def _stop_tool(self, tool_id: str) -> tuple[bool, str]:
        ok, message = self.tool_manager.stop(tool_id)
        if ok or not has_documented_stop(tool_id, self.tool_manager):
            return ok, message
        runner = getattr(self.tool_manager, "runner", None)
        if runner is None:
            return ok, message
        if tool_id == "wallpaper_engine":
            from ...adapters.wallpaper_engine import WallpaperEngineAdapter
            result = WallpaperEngineAdapter(runner).control("stop")
            return bool(result.ok), str(result.message or "")
        argv = ADAPTER_STOP_ARGV.get(tool_id)
        if not argv:
            return ok, message
        try:
            result = runner.run(argv, timeout=20.0)
        except (OSError, ValueError, RuntimeError) as exc:
            return False, str(exc)
        if result.returncode == 0:
            return True, "stop completed"
        detail = (result.stderr or "").strip() or f"stop failed (exit code {result.returncode})"
        return False, detail

    def _finish_tool_action(self, tool_id: str, action: str, ok: bool, message: str) -> None:
        self._action_in_flight = False
        item = self._item_for(tool_id)
        if item is None:
            return
        name, slot = item.get("name", tool_id), item["slot"]
        if ok:
            if action == "start":
                self.slot_model.set(slot, tool_id)
            else:
                self.slot_model.set(slot, None)
                if slot == "desktop_widgets":
                    self.slot_model.remove_widget(tool_id)
        else:
            self._show_feedback(text("tools_action_failed").format(tool=name, message=message))
        card = self._cards.get(tool_id)
        if card is not None:
            card.set_busy(False)
        self.action_count += 1
        self.refresh_status()

    def _show_feedback(self, message: str) -> None:
        self.feedback_label.setText(message)
        self.feedback_label.setAccessibleName(message)
        self.feedback_label.setVisible(bool(message))

    def install_tool(self, tool_id: str) -> bool:
        item = self._item_for(tool_id)
        if item is None:
            self._set_winget_log(text("install_refused").format(tool=tool_id))
            return False
        return self.install_package(tool_id, tool_name=item.get("name", tool_id))

    def install_package(self, package_input: str, tool_name: str = "") -> bool:
        resolved = resolve_catalogue_package(package_input, self.catalog_items)
        label = tool_name or package_input
        if resolved is None:
            self._set_winget_log(text("install_refused").format(tool=label))
            return False
        if self.install_bridge.running:
            self._set_winget_log(
                text("install_running").format(tool=self._install_label or label)
            )
            return False
        command = self.winget.command_text(resolved) if hasattr(self.winget, "command_text") else ""
        if not command:
            from ...core.winget import install_command_text
            command = install_command_text(resolved)
        if self._confirm_install is not None:
            confirmed = bool(self._confirm_install(command, label))
        else:
            dialog = InstallConfirmDialog(label, resolved, self.window(), theme_manager=self.theme_manager)
            confirmed = dialog.exec() == InstallConfirmDialog.DialogCode.Accepted
        if not confirmed:
            self._set_winget_log(text("install_cancelled"))
            return False
        self._install_lines = []
        self._install_label = label
        self._set_winget_log(text("install_running").format(tool=label))
        self.winget_install.setEnabled(False)
        started = self.install_bridge.start(
            self.winget, resolved, self.catalog_items, label,
        )
        if not started:
            self.winget_install.setEnabled(not self.install_bridge.running)
        return started

    def _set_winget_log(self, value: str) -> None:
        self.winget_log.setText(value)
        self.winget_log.setAccessibleDescription(value)
        self.winget_log.setVisible(True)

    def _on_install_log(self, line: str) -> None:
        if line:
            self._install_lines.append(line)
            self._set_winget_log("\n".join(self._install_lines[-20:]))

    def _on_install_finished(self, ok: bool, message: str) -> None:
        lines = list(self._install_lines)
        if message:
            lines.append(message)
        self._install_lines = lines
        self._set_winget_log("\n".join(lines[-20:]))
        self.winget_install.setEnabled(True)
        self.refresh_status()
