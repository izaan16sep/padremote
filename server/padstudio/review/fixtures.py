from __future__ import annotations

import io
from base64 import b64encode
from dataclasses import dataclass

from PIL import Image, ImageDraw

@dataclass(frozen=True)
class ReviewFixture:
    phone_state: str = "connected"
    media_state: str = "playing"
    cpu: int = 27
    ram: int = 48
    gpu: int | None = 12


def _album_art() -> str:
    image = Image.new("RGB", (64, 64))
    pixels = image.load()
    for y in range(64):
        for x in range(64):
            pixels[x, y] = (20 + 3 * x, 30 + 2 * y, 80 + x + y)
    draw = ImageDraw.Draw(image)
    draw.ellipse((18, 18, 46, 46), fill=(242, 190, 96))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=82)
    return b64encode(buffer.getvalue()).decode("ascii")


_FIXTURE_ART = _album_art()


class FixtureIpcClient:
    def __init__(self, fixture: ReviewFixture | None = None) -> None:
        self.fixture = fixture or ReviewFixture()

    def request(self, message: dict, timeout: float = 2.0) -> dict:
        kind = message.get("t")
        if kind in {"status", "island_snapshot"}:
            return {
                "ok": True,
                "t": "status",
                "pc": "Review PC",
                "phone_connected": self.fixture.phone_state == "connected",
                "move_packets": 0,
                "jitter_p99_ms": 2.0,
                "pairing_active": self.fixture.phone_state == "waiting",
                "track_id": (
                    "review\0example"
                    if self.fixture.media_state != "none" else ""
                ),
                "title": (
                    "Example track"
                    if self.fixture.media_state != "none" else ""
                ),
                "artist": (
                    "Review fixture"
                    if self.fixture.media_state != "none" else ""
                ),
                "source": "review" if self.fixture.media_state != "none" else "",
                "status": self.fixture.media_state,
            }
        if kind == "now":
            return {
                "ok": True,
                "t": "now",
                "title": (
                    "Example track"
                    if self.fixture.media_state != "none" else ""
                ),
                "artist": (
                    "Review fixture"
                    if self.fixture.media_state != "none" else ""
                ),
                "status": self.fixture.media_state,
                "pos": 30_000,
                "dur": 180_000,
                "vol": 50,
                "track_id": (
                    "review\0example"
                    if self.fixture.media_state != "none" else ""
                ),
                "art": (
                    _FIXTURE_ART if self.fixture.media_state != "none" else ""
                ),
            }
        if kind == "widgets":
            return {
                "ok": True,
                "t": "widgets",
                "cpu": self.fixture.cpu,
                "ram": self.fixture.ram,
                "gpu": self.fixture.gpu,
                "battery": 75,
                "network": True,
            }
        if kind == "ping":
            return {"ok": True, "t": "pong"}
        if kind in {"pair_open", "pair_close"}:
            return {
                "ok": True, "t": "pair_state", "pairing_active": True,
                "host": "192.0.2.10", "port": 48650, "pin": "123456",
                "uri": "padremote://review/192.0.2.10:48650?pin=123456",
            }
        if kind == "studio_poll":
            return {"ok": True, "t": "idle"}
        return {"ok": False, "error": "fixture has no response"}
