from __future__ import annotations

import time

from PySide6.QtCore import QObject, QTimer, Signal

from ...core.island_state import PointerActivity
from .models import (
    MediaSnapshot, PhoneSnapshot, PrivacySnapshot, Snapshot, SystemSnapshot,
)


def parse_brightness(value) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return max(0, min(100, round(value)))


def parse_volume(value) -> tuple[int, bool] | None:
    if isinstance(value, dict):
        volume = value.get("volume")
        muted = value.get("muted") is True
    elif isinstance(value, (tuple, list)) and len(value) == 2:
        volume, muted = value
        muted = muted is True
    else:
        return None
    if isinstance(volume, bool) or not isinstance(volume, (int, float)):
        return None
    return (max(0, min(100, round(volume))), muted)


class Hub(QObject):
    snapshot_changed = Signal(object)
    brightness_changed = Signal(object)
    volume_changed = Signal(int, bool)

    def __init__(self, worker, *, initial_volume=None) -> None:
        super().__init__()
        self.worker = worker
        self.visible = False
        self.brightness = None
        self.volume = parse_volume(initial_volume)
        self._last_volume = self.volume
        self.snapshot = Snapshot(
            PhoneSnapshot(), MediaSnapshot(), SystemSnapshot()
        )
        self.pointer_activity = PointerActivity()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)
        self.worker.result.connect(self._handle)
        self._pending: list[str] = []
        self._poll_ticks = 0
        self.dynamic_source = "fixed"
        self._accent_payload = ""
        self._accent_inflight_art: str | None = None
        self._accent_decoded_art = ""

    def show(self) -> None:
        if self.visible:
            return
        self.visible = True
        self.timer.start(2000)
        self._poll()

    def hide(self) -> None:
        self.visible = False
        self.timer.stop()

    def _poll(self) -> None:
        if not self.visible or self._pending:
            return
        self._poll_ticks += 1
        kinds = ["status", "now", "widgets"]
        has_job = getattr(self.worker, "has_job", lambda _kind: False)
        # Brightness needs a WMI query per sample; sample it every 6 s.
        if (
            has_job("brightness")
            and self._poll_ticks > 1
            and (self._poll_ticks - 1) % 3 == 0
        ):
            kinds.append("brightness")
        if has_job("volume"):
            kinds.append("volume")
        if has_job("privacy"):
            kinds.append("privacy")
        for kind in kinds:
            if kind not in ("brightness", "volume", "privacy"):
                self._pending.append(kind)
            self.worker.request({"t": kind})

    def set_dynamic_source(self, source: object) -> None:
        if source not in {"fixed", "album", "wallpaper"}:
            source = "fixed"
        if source == self.dynamic_source:
            return
        self.dynamic_source = source
        self._maybe_request_accent()

    def _maybe_request_accent(self) -> None:
        if self.dynamic_source != "album":
            return
        has_job = getattr(self.worker, "has_job", lambda _kind: False)
        if not has_job("accent"):
            return
        art = self.snapshot.media.art
        if not art or art == self._accent_decoded_art:
            return
        if self._accent_inflight_art is not None:
            return
        self._accent_payload = art
        self._accent_inflight_art = art
        self.worker.request({"t": "accent"})

    def accept_volume_event(self, volume: int, muted: bool) -> None:
        """Apply an event-driven Core Audio sample on the UI thread."""
        sample = parse_volume({"volume": volume, "muted": bool(muted)})
        self._apply_volume(sample)

    def _apply_volume(self, sample: tuple[int, bool] | None) -> None:
        self.volume = sample
        if sample is None:
            self._last_volume = None
            return
        previous = self._last_volume
        self._last_volume = sample
        if previous is not None and sample != previous:
            self.volume_changed.emit(sample[0], sample[1])

    def _handle(self, response: object) -> None:
        if not isinstance(response, dict):
            return
        response_kind = response.get("t")
        if response_kind == "backdrop":
            return
        if response_kind in ("brightness", "volume", "privacy"):
            kind = response_kind
        elif response_kind == "accent":
            self._handle_accent(response)
            return
        elif response_kind == "wallpaper":
            return
        else:
            kind = self._pending.pop(0) if self._pending else ""
        phone = self.snapshot.phone
        media = self.snapshot.media
        system = self.snapshot.system
        privacy = self.snapshot.privacy
        pad_active = self.snapshot.pad_active
        if kind == "brightness":
            value = response.get("value") if response.get("ok") else None
            value = parse_brightness(value)
            self.brightness = value
            self.brightness_changed.emit(value)
            return
        if kind == "volume":
            value = response.get("value") if response.get("ok") else None
            self._apply_volume(parse_volume(value))
            return
        if kind == "privacy":
            value = response.get("value") if response.get("ok") else None
            privacy = PrivacySnapshot(
                available=isinstance(value, dict)
                and value.get("available") is True,
                camera=isinstance(value, dict) and value.get("camera") is True,
                microphone=(
                    isinstance(value, dict)
                    and value.get("microphone") is True
                ),
            )
            self.snapshot = Snapshot(
                phone, media, system,
                pairing_open=phone.pairing,
                pad_active=pad_active,
                fullscreen=self.snapshot.fullscreen,
                privacy=privacy,
            )
            self.snapshot_changed.emit(self.snapshot)
            return
        if kind == "status":
            now = time.monotonic()
            self.pointer_activity.observe(response.get("move_packets"), now)
            pad_active = self.pointer_activity.is_active(now)
            phone = PhoneSnapshot(
                connected=response.get("phone_connected") is True,
                name=str(response.get("phone_name") or ""),
                pairing=response.get("pairing_active") is True,
                available=response.get("ok") is True,
            )
        elif kind == "now":
            art = str(response.get("art", ""))
            if art != media.art:
                self._accent_decoded_art = ""
            media = MediaSnapshot(
                title=str(response.get("title", "")),
                artist=str(response.get("artist", "")),
                track_id=str(response.get("track_id", "")),
                status=str(response.get("status", "stopped")),
                position_ms=int(response.get("pos", 0)),
                duration_ms=int(response.get("dur", 0)),
                volume=int(response.get("vol", 50)),
                art=art,
                available=response.get("ok") is True,
                accent=(
                    media.accent
                    if art and art == media.art
                    else ""
                ),
            )
        elif kind == "widgets":
            system = SystemSnapshot(
                cpu=response.get("cpu"),
                ram=response.get("ram"),
                gpu=response.get("gpu"),
                battery=response.get("battery"),
                network=response.get("network"),
            )
        self.snapshot = Snapshot(
            phone, media, system,
            pairing_open=phone.pairing,
            pad_active=pad_active,
            fullscreen=self.snapshot.fullscreen,
            privacy=privacy,
        )
        self.snapshot_changed.emit(self.snapshot)
        if kind == "now":
            self._maybe_request_accent()

    def _handle_accent(self, response: dict) -> None:
        self._accent_inflight_art = None
        if self.dynamic_source == "album":
            value = response.get("value") if response.get("ok") else None
            if isinstance(value, dict):
                art = value.get("art")
                accent = value.get("accent")
                if isinstance(art, str) and art == self.snapshot.media.art:
                    self._accent_decoded_art = art
                    accent_text = accent if isinstance(accent, str) else ""
                    media = self.snapshot.media
                    if media.accent != accent_text:
                        self.snapshot = Snapshot(
                            self.snapshot.phone,
                            MediaSnapshot(
                                title=media.title,
                                artist=media.artist,
                                status=media.status,
                                position_ms=media.position_ms,
                                duration_ms=media.duration_ms,
                                volume=media.volume,
                                art=media.art,
                                track_id=media.track_id,
                                available=media.available,
                                accent=accent_text,
                            ),
                            self.snapshot.system,
                            pairing_open=self.snapshot.pairing_open,
                            pad_active=self.snapshot.pad_active,
                            fullscreen=self.snapshot.fullscreen,
                            privacy=self.snapshot.privacy,
                        )
                        self.snapshot_changed.emit(self.snapshot)
            else:
                # Do not loop on a failed decode for the same payload.
                self._accent_decoded_art = self._accent_payload
        self._maybe_request_accent()
