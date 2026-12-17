from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class VolumeSample:
    volume: int
    muted: bool


class NativeVolumeSource:
    """Read-only adapter around the existing native Windows audio backend.

    ``padserver.media.WindowsMediaBackend`` exposes the endpoint volume and
    mute state but no change callback, so the hub polls this adapter once a
    second (R48). The hub executes it on its worker thread, never the UI
    thread, and nothing here changes media or endpoint state.
    """

    def __init__(self, backend=None) -> None:
        self._backend = backend

    def _get_backend(self):
        if self._backend is None:
            from padserver.media import WindowsMediaBackend

            self._backend = WindowsMediaBackend(load_media_controls=False)
        return self._backend

    def read(self) -> VolumeSample | None:
        try:
            backend = self._get_backend()
            sample_reader = getattr(backend, "read_volume_sample", None)
            if callable(sample_reader):
                sample = sample_reader()
                if sample is None:
                    return None
                volume, muted = sample
                return VolumeSample(
                    volume=max(0, min(100, int(round(volume)))),
                    muted=bool(muted),
                )
            volume = backend._read_volume()
        except Exception:
            return None
        if volume is None:
            return None
        try:
            muted = bool(backend.is_muted())
        except Exception:
            muted = False
        return VolumeSample(
            volume=max(0, min(100, int(round(volume)))),
            muted=muted,
        )
