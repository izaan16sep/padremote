"""Reusable no-player provider for control-channel tests; never calls Windows APIs."""

from padserver.media import MediaSnapshot


class FakeMediaProvider:
    def snapshot(self) -> MediaSnapshot:
        return MediaSnapshot("", "", "", "stopped", 0, 0, None, "")

    def album_art(self) -> None:
        return None

    def perform(self, action: str, value: int | None = None) -> bool:
        return True
