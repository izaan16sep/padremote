from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QVBoxLayout, QPushButton,
)

from ...core.winget import install_command_text, verify_command_text
from ..metrics import BUTTON_HEIGHT, SPACING
from ..strings import text


class InstallConfirmDialog(QDialog):
    """Confirmation dialog showing the exact winget command before installing."""

    def __init__(
        self, tool_name: str, package_id: str, parent=None, *,
        theme_manager=None,
    ) -> None:
        super().__init__(parent)
        self.package_id = package_id
        self.tool_name = tool_name
        self.theme_manager = theme_manager
        self.setWindowTitle(text("install_dialog_title"))
        self.setAccessibleName(text("install_dialog_title"))
        self.setAccessibleDescription(
            text("install_dialog_message").format(tool=tool_name)
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACING[3], SPACING[3], SPACING[3], SPACING[3])
        layout.setSpacing(SPACING[2])

        prompt = QLabel(text("install_dialog_message").format(tool=tool_name), self)
        prompt.setWordWrap(True)
        layout.addWidget(prompt)

        command_label_caption = QLabel(text("install_dialog_label"), self)
        command_label_caption.setProperty("role", "muted")
        layout.addWidget(command_label_caption)

        self.command_text = install_command_text(package_id)
        self.command_label = QLabel(self.command_text, self)
        self.command_label.setObjectName("exact-winget-command")
        self.command_label.setWordWrap(True)
        self.command_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.command_label.setAccessibleName(text("install_dialog_label"))
        self.command_label.setAccessibleDescription(self.command_text)
        layout.addWidget(self.command_label)

        verify_note = QLabel(
            text("install_dialog_verify_note").format(
                command=verify_command_text(package_id)
            ),
            self,
        )
        verify_note.setWordWrap(True)
        verify_note.setProperty("role", "muted")
        layout.addWidget(verify_note)

        buttons = QDialogButtonBox(self)
        self.ok_button = QPushButton(text("install_ok"), buttons)
        self.ok_button.setProperty("role", "primary")
        self.ok_button.setMinimumHeight(BUTTON_HEIGHT)
        self.ok_button.setAccessibleName(text("install_ok"))
        self.ok_button.clicked.connect(self.accept)
        self.cancel_button = QPushButton(text("install_cancel"), buttons)
        self.cancel_button.setMinimumHeight(BUTTON_HEIGHT)
        self.cancel_button.setAccessibleName(text("install_cancel"))
        self.cancel_button.clicked.connect(self.reject)
        buttons.addButton(self.ok_button, QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(self.cancel_button, QDialogButtonBox.ButtonRole.RejectRole)
        layout.addWidget(buttons)
        self.cancel_button.setFocus()


class WingetInstallBridge(QObject):
    """Runs WingetInstaller.run_install_flow on a daemon worker thread."""

    log_line = Signal(str)
    finished = Signal(bool, str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.running = False
        self.last_thread: int | None = None

    def start(
        self,
        installer,
        package_id: str,
        catalog_items: list[dict],
        tool_name: str,
        *,
        verify_timeout: float | None = None,
        install_timeout: float | None = None,
    ) -> bool:
        if self.running:
            return False
        self.running = True
        kwargs = {"catalog_items": catalog_items, "tool_name": tool_name}
        if verify_timeout is not None:
            kwargs["verify_timeout"] = verify_timeout
        if install_timeout is not None:
            kwargs["install_timeout"] = install_timeout

        def work() -> None:
            self.last_thread = threading.get_ident()

            def on_line(line: str) -> None:
                try:
                    self.log_line.emit(str(line))
                except RuntimeError:
                    pass  # Bridge was deleted while winget was streaming.

            try:
                ok, message = installer.run_install_flow(
                    package_id, on_line, **kwargs,
                )
            except Exception as exc:  # surface plain failure, never crash UI
                ok, message = False, str(exc)
            self.running = False
            try:
                self.finished.emit(bool(ok), str(message))
            except RuntimeError:
                pass  # Bridge was deleted before winget finished.

        threading.Thread(
            target=work, name="padstudio-winget-install", daemon=True,
        ).start()
        return True
