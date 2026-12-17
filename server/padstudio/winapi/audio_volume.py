from __future__ import annotations

import sys
import threading
from typing import Callable

VolumeCallback = Callable[[int, bool], None]


def normalize_volume_notification(
    new_volume: object, new_mute: object,
) -> tuple[int, bool] | None:
    """Convert Core Audio's 0..1 notification scalar to percent and mute."""
    if isinstance(new_volume, bool) or not isinstance(new_volume, (int, float)):
        return None
    scalar = float(new_volume)
    if scalar != scalar:
        return None
    return max(0, min(100, round(scalar * 100))), bool(new_mute)


class AudioVolumeWatcher:
    """Event-driven Core Audio endpoint volume notifications (R42).

    ``IAudioEndpointVolumeCallback::OnNotify`` runs on a dedicated MTA thread
    and calls ``on_change(volume_percent, muted)`` without a polling timer.
    ``start`` is non-blocking and every failure is silent: the caller keeps
    its existing slow volume poll as the fallback (R48).
    """

    def __init__(
        self,
        on_change: VolumeCallback,
        *,
        endpoint_factory: Callable[[], object] | None = None,
        callback_factory: Callable[
            [Callable[[object, object], None]], object,
        ] | None = None,
        com_setup: Callable[[], Callable[[], None] | None] | None = None,
        platform: str | None = None,
    ) -> None:
        self._on_change = on_change
        self._endpoint_factory = endpoint_factory or _create_endpoint
        self._callback_factory = callback_factory or _create_callback
        self._com_setup = com_setup
        self._platform = sys.platform if platform is None else platform
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._registered = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> bool:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return True
            if self._platform == "win32" and self._com_setup is None:
                # comtypes initialises COM on whichever thread imports it.
                # Import it here so the watcher thread starts fresh and can
                # enter the MTA before registering the endpoint callback.
                try:
                    import comtypes  # noqa: F401
                except Exception:
                    pass
            self._stop.clear()
            self._ready.clear()
            self._registered.clear()
            self._thread = threading.Thread(
                target=self._run,
                name="padstudio-volume-watch",
                daemon=True,
            )
            self._thread.start()
        return True

    def wait_ready(self, timeout: float = 2.0) -> bool:
        """Block for tests/probes until registration succeeds or fails."""
        return self._ready.wait(timeout) and self._registered.is_set()

    def stop(self, timeout: float = 2.0) -> None:
        with self._lock:
            thread = self._thread
            self._thread = None
        self._stop.set()
        if (
            thread is not None
            and thread.is_alive()
            and thread is not threading.current_thread()
        ):
            thread.join(timeout)

    def _notify(self, new_volume, new_mute) -> None:
        sample = normalize_volume_notification(new_volume, new_mute)
        if sample is None:
            return
        try:
            self._on_change(*sample)
        except Exception:
            pass

    def _run(self) -> None:
        cleanup = None
        holder = None
        endpoint = None
        callback = None
        registered = False
        try:
            if self._platform != "win32":
                return
            if self._com_setup is None:
                import comtypes

                comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
                cleanup = comtypes.CoUninitialize
            else:
                cleanup = self._com_setup()
            holder = self._endpoint_factory()
            endpoint = getattr(holder, "EndpointVolume", holder)
            callback = self._callback_factory(self._notify)
            endpoint.RegisterControlChangeNotify(callback)
            registered = True
            self._registered.set()
        except Exception:
            self._registered.clear()
        finally:
            self._ready.set()
        try:
            if registered:
                self._stop.wait()
        finally:
            if registered:
                try:
                    endpoint.UnregisterControlChangeNotify(callback)
                except Exception:
                    pass
            if cleanup is not None:
                try:
                    cleanup()
                except Exception:
                    pass


def _create_endpoint():
    from pycaw.pycaw import AudioUtilities

    return AudioUtilities.GetSpeakers()


def _create_callback(handler):
    from pycaw.callbacks import AudioEndpointVolumeCallback

    class _EndpointCallback(AudioEndpointVolumeCallback):
        def on_notify(
            self, new_volume, new_mute, event_context, channels,
            channel_volumes,
        ):
            handler(new_volume, new_mute)

    return _EndpointCallback()
