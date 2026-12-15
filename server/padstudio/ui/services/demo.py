from __future__ import annotations

from .models import MediaSnapshot, PhoneSnapshot, Snapshot, SystemSnapshot


def demo_snapshot() -> Snapshot:
    return Snapshot(
        phone=PhoneSnapshot(connected=True, name="Demo Phone", pairing=False),
        media=MediaSnapshot(
            title="Midnight Drive", artist="PadRemote Review",
            status="playing", position_ms=47_000, duration_ms=180_000, volume=50,
        ),
        system=SystemSnapshot(
            cpu=27.0, ram=48.0, gpu=12.0, battery=75.0, network=True
        ),
        pairing_open=False,
        pad_active=False,
        fullscreen=False,
    )
