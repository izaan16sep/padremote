from __future__ import annotations

from dataclasses import dataclass
from threading import Lock

from ...winapi.audio_volume import AudioVolumeWatcher


@dataclass(frozen=True)
class VolumeSample:
    volume: int
    muted: bool


class NativeVolumeSource:
    """Read-only adapter around the existing native Windows audio backend.

    ``padserver.media`` still has no change callback in the backend API, so
    this adapter polls it once a second as the fallback and can additionally
    subscribe to Core Audio endpoint notifications through
    :class:`AudioVolumeWatcher` for an immediate volume bar.
    """

    def __init__(self, backend=None, *, watcher_factory=None) -> None:
        self._backend = backend
        self._watcher_factory = watcher_factory
        self._listener = None
        self._listener_lock = Lock()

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

    def start_listener(self, on_change) -> bool:
        """Start event-driven notifications; idempotent across construction/show."""
        with self._listener_lock:
            if self._listener is not None:
                return True
            factory = self._watcher_factory or AudioVolumeWatcher
            try:
                watcher = factory(on_change)
                started = bool(watcher.start())
            except Exception:
                return False
            if started:
                wait_ready = getattr(watcher, "wait_ready", None)
                if callable(wait_ready):
                    try:
                        wait_ready(2.0)
                    except Exception:
                        pass
                self._listener = watcher
            return started

    def stop_listener(self) -> None:
        with self._listener_lock:
            watcher = self._listener
            self._listener = None
        if watcher is not None:
            try:
                watcher.stop()
            except Exception:
                pass
