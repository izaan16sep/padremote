from __future__ import annotations

from io import BytesIO

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from ..kit.card import Card
from ..metrics import COMPACT_GAP, PAIR_QR_SIZE
from ..services.models import Snapshot
from ..services.ipc_worker import IpcWorker
from ..strings import text
from ..shell.pages import Page


class PhonePage(Page):
    def __init__(self, worker: IpcWorker, parent=None) -> None:
        super().__init__("phone", parent)
        self.worker = worker
        self.worker.result.connect(self._handle_response)
        self._pending_action = ""
        self._pairing = False

        self.connection_label = QLabel(text("server_unavailable"))
        self.connection_label.setAccessibleName(text("phone_title"))
        self.qr = QLabel()
        self.qr.setFixedSize(PAIR_QR_SIZE, PAIR_QR_SIZE)
        self.qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr.setAccessibleName(text("phone_qr_name"))
        self.qr.setAccessibleDescription(text("phone_pair_help"))
        self.qr.setText(text("phone_qr_unavailable"))
        self.details = QLabel(text("phone_pair_help"))
        self.details.setWordWrap(True)
        self.address = self._read_only_field("phone_ip")
        self.port = self._read_only_field("phone_port")
        self.pin = self._read_only_field("phone_pin")
        self.pair_button = QPushButton(text("phone_pair_start"))
        self.pair_button.setAccessibleDescription(text("phone_pair_button_description"))
        self.pair_button.clicked.connect(self._toggle_pairing)
        self.error_label = QLabel()
        self.error_label.setWordWrap(True)
        self.devices_label = QLabel(text("phone_no_devices"))
        self.devices_label.setWordWrap(True)
        self.firewall_toggle = QPushButton(text("phone_firewall"))
        self.firewall_toggle.setCheckable(True)
        self.firewall_toggle.setAccessibleDescription(text("phone_firewall_description"))
        self.firewall_help = QLabel(text("phone_firewall_help"))
        self.firewall_help.setWordWrap(True)
        self.firewall_help.setVisible(False)
        self.firewall_toggle.toggled.connect(self.firewall_help.setVisible)

        pairing_card = Card()
        pairing_card.setProperty("role", "card")
        pairing_layout = QHBoxLayout(pairing_card)
        pairing_layout.setSpacing(COMPACT_GAP)
        pairing_layout.addWidget(self.qr, alignment=Qt.AlignmentFlag.AlignHCenter)
        pairing_controls = QWidget()
        controls_layout = QVBoxLayout(pairing_controls)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        controls_layout.setSpacing(COMPACT_GAP)
        controls_layout.addWidget(self.details)
        fields = QFormLayout()
        for label_key, field in (
            ("phone_ip", self.address),
            ("phone_port", self.port),
            ("phone_pin", self.pin),
        ):
            fields.addRow(text(label_key), self._copy_row(field))
        controls_layout.addLayout(fields)
        controls_layout.addWidget(self.pair_button)
        controls_layout.addWidget(self.error_label)
        controls_layout.addWidget(self.firewall_toggle)
        controls_layout.addWidget(self.firewall_help)
        pairing_layout.addWidget(pairing_controls, 1)

        device_card = Card()
        device_card.setProperty("role", "card")
        device_layout = QVBoxLayout(device_card)
        device_layout.addWidget(QLabel(text("paired_devices_title")))
        device_layout.addWidget(self.devices_label)

        body = QWidget()
        body.setProperty("role", "background")
        body_layout = QVBoxLayout(body)
        body_layout.setSpacing(COMPACT_GAP)
        body_layout.addWidget(self.connection_label)
        cards = QHBoxLayout()
        cards.setSpacing(COMPACT_GAP)
        cards.addWidget(pairing_card, 3)
        cards.addWidget(device_card, 1)
        body_layout.addLayout(cards)
        body_layout.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        scroll.setAccessibleName(text("phone_title"))
        self.layout().addWidget(scroll)

    def update_snapshot(self, snapshot: Snapshot) -> None:
        self._pairing = snapshot.phone.pairing
        self.pair_button.setText(text(
            "phone_pair_stop" if self._pairing else "phone_pair_start"
        ))
        if not self._pending_action:
            self.pair_button.setEnabled(snapshot.phone.available)
        if not snapshot.phone.available:
            status_key = "server_unavailable"
        elif snapshot.phone.connected:
            status_key = "phone_connected"
        else:
            status_key = "phone_waiting"
        self.connection_label.setText(text(status_key))

    def _toggle_pairing(self) -> None:
        self._pending_action = "pair_close" if self._pairing else "pair_open"
        self.pair_button.setEnabled(False)
        self.worker.request({"t": self._pending_action})

    def _handle_response(self, response: object) -> None:
        action = self._pending_action
        if not action:
            return
        self._pending_action = ""
        self.pair_button.setEnabled(True)
        if not isinstance(response, dict) or response.get("ok") is not True:
            message = response.get("error") if isinstance(response, dict) else None
            self.error_label.setText(
                str(message) if message else text("phone_pairing_unavailable")
            )
            return
        self.error_label.clear()
        self._pairing = response.get("pairing_active") is (
            action == "pair_open"
        )
        self.pair_button.setText(text(
            "phone_pair_stop" if self._pairing else "phone_pair_start"
        ))
        if action == "pair_open":
            self.address.setText(str(response.get("host", "")))
            self.port.setText(str(response.get("port", "")))
            self.pin.setText(str(response.get("pin", "")))
            self._show_qr(str(response.get("uri", "")))

    def _show_qr(self, uri: str) -> None:
        if not uri:
            self.qr.setText(text("phone_qr_unavailable"))
            return
        try:
            import qrcode
        except ImportError:
            self.qr.setText(text("phone_qr_unavailable"))
            return
        image = qrcode.make(uri)
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        pixmap = QPixmap()
        if not pixmap.loadFromData(buffer.getvalue()):
            self.qr.setText(text("phone_qr_unavailable"))
            return
        self.qr.setPixmap(pixmap.scaled(
            PAIR_QR_SIZE, PAIR_QR_SIZE,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ))

    @staticmethod
    def _read_only_field(label_key: str) -> QLineEdit:
        field = QLineEdit()
        field.setReadOnly(True)
        field.setAccessibleName(text(label_key))
        return field

    @staticmethod
    def _copy_row(field: QLineEdit) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        button = QPushButton(text("phone_copy"))
        button.setAccessibleName(f'{text("phone_copy")} {field.accessibleName()}')
        button.setAccessibleDescription(text("phone_copy_description"))
        button.clicked.connect(
            lambda checked=False, source=field:
            QApplication.clipboard().setText(source.text())
        )
        layout.addWidget(field)
        layout.addWidget(button)
        return row
