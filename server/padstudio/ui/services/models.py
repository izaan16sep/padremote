from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PhoneSnapshot:
    connected: bool = False
    name: str = ""
    pairing: bool = False
    available: bool = False


@dataclass(frozen=True)
class MediaSnapshot:
    title: str = ""
    artist: str = ""
    status: str = "stopped"
    position_ms: int = 0
    duration_ms: int = 0
    volume: int = 50
    art: str = ""
    track_id: str = ""
    available: bool = False
    accent: str = ""


@dataclass(frozen=True)
class SystemSnapshot:
    cpu: float | None = None
    ram: float | None = None
    gpu: float | None = None
    battery: float | None = None
    network: bool | None = None


@dataclass(frozen=True)
class PrivacySnapshot:
    available: bool = False
    camera: bool = False
    microphone: bool = False


@dataclass(frozen=True)
class Snapshot:
    phone: PhoneSnapshot
    media: MediaSnapshot
    system: SystemSnapshot
    pairing_open: bool = False
    pad_active: bool = False
    fullscreen: bool = False
    privacy: PrivacySnapshot = PrivacySnapshot()
