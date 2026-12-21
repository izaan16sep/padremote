"""Windows media-session access and change-filtered TCP payloads (M8)."""

from __future__ import annotations

import base64
import hashlib
import logging
from dataclasses import dataclass
from io import BytesIO

from . import config

log = logging.getLogger(__name__)

MEDIA_ACTIONS = {
    "playpause", "next", "prev", "mute", "volup", "voldown", "seek", "volume",
}


@dataclass(frozen=True)
class MediaSnapshot:
    title: str
    artist: str
    album: str
    status: str
    position_ms: int
    duration_ms: int
    volume: int | None
    track_id: str


def _time_ms(value: object) -> int:
    if hasattr(value, "total_seconds"):
        return max(0, int(value.total_seconds() * 1000))
    if isinstance(value, int):
        return max(0, value // 10_000)
    return 0


def compress_album_art(source: bytes, image_module=None) -> bytes | None:
    """Return a small JPEG, or None when the image cannot be safely converted."""
    if not source:
        return None
    if image_module is None:
        try:
            from PIL import Image as image_module
        except ImportError:
            return None
    try:
        image = image_module.open(BytesIO(source))
        image.thumbnail((config.MEDIA_ART_DIMENSION, config.MEDIA_ART_DIMENSION))
        if image.mode != "RGB":
            image = image.convert("RGB")
        while image.width > 0 and image.height > 0:
            for quality in config.MEDIA_ART_QUALITIES:
                output = BytesIO()
                image.save(output, format="JPEG", quality=quality, optimize=True)
                result = output.getvalue()
                if len(result) <= config.MEDIA_ART_MAX_BYTES:
                    return result
            size = (
                max(1, int(image.width * config.MEDIA_ART_SCALE)),
                max(1, int(image.height * config.MEDIA_ART_SCALE)),
            )
            if size == image.size:
                return None
            image = image.resize(
                size,
                image_module.Resampling.LANCZOS,
            )
        return None
    except (OSError, ValueError):
        log.warning("Could not convert the current player's album art to a small JPEG.")
        return None


class WindowsMediaBackend:
    """All WinRT and pycaw access is invoked by ControlServer's media worker."""

    def __init__(self, *, load_media_controls: bool = True) -> None:
        self._control = None
        self._audio_utilities = None
        self._comtypes = None
        self._image = None
        self._session = None
        self._missing: list[str] = []
        self._logged_errors: set[str] = set()
        self._poll_endpoint = None

        if load_media_controls:
            try:
                from winrt.windows.media import control

                self._control = control
            except ImportError:
                self._missing.append("Windows media controls are unavailable (install winrt-Windows.Media.Control).")
        try:
            from pycaw.pycaw import AudioUtilities
            import comtypes

            self._audio_utilities = AudioUtilities
            self._comtypes = comtypes
        except ImportError:
            self._missing.append("PC volume controls are unavailable (install pycaw and comtypes).")
        if load_media_controls:
            try:
                from PIL import Image

                self._image = Image
            except ImportError:
                self._missing.append("Album art is unavailable (install pillow).")

    def describe_support(self) -> list[str]:
        return list(self._missing)

    def snapshot(self) -> MediaSnapshot | None:
        if self._control is None:
            return self._nothing_playing()
        try:
            import asyncio

            return asyncio.run(self._read_snapshot())
        except Exception as exc:
            self._log_once("read", "Could not read the Windows media session: %s", exc)
            return None

    async def _read_snapshot(self) -> MediaSnapshot | None:
        manager = await self._control.GlobalSystemMediaTransportControlsSessionManager.request_async()
        session = manager.get_current_session()
        self._session = session
        if session is None:
            return self._nothing_playing()
        props = await session.try_get_media_properties_async()
        playback = session.get_playback_info()
        timeline = session.get_timeline_properties()
        raw_status = getattr(playback.playback_status, "name", str(playback.playback_status))
        status_name = raw_status.rsplit(".", 1)[-1].lower()
        status = "playing" if status_name.endswith("playing") else (
            "paused" if status_name.endswith("paused") else "stopped"
        )
        start_ms = _time_ms(timeline.start_time)
        end_ms = _time_ms(timeline.end_time)
        title = props.title or ""
        artist = props.artist or ""
        album = props.album_title or ""
        source_id = session.source_app_user_model_id or ""
        return MediaSnapshot(
            title=title,
            artist=artist,
            album=album,
            status=status,
            position_ms=max(0, _time_ms(timeline.position) - start_ms),
            duration_ms=max(0, end_ms - start_ms),
            volume=self._read_volume(),
            track_id="\0".join(
                (source_id, title, artist, album, str(props.track_number or ""))
            ),
        )

    async def _read_art(self) -> bytes | None:
        session = self._session
        if session is None or self._image is None:
            return None
        props = await session.try_get_media_properties_async()
        thumbnail = props.thumbnail
        if thumbnail is None:
            return None
        stream = await thumbnail.open_read_async()
        size = min(int(stream.size), config.MEDIA_SOURCE_ART_MAX_BYTES)
        if size <= 0:
            return None
        from winrt.windows.storage.streams import DataReader

        reader = DataReader(stream)
        await reader.load_async(size)
        raw = bytearray(size)
        reader.read_bytes(raw)
        reader.close()
        return compress_album_art(bytes(raw), self._image)

    def album_art(self) -> bytes | None:
        if self._control is None or self._image is None:
            return None
        try:
            import asyncio

            return asyncio.run(self._read_art())
        except Exception as exc:
            self._log_once("art", "Could not read the current player's album art: %s", exc)
            return None

    def perform(self, action: str, value: int | None = None) -> bool:
        if action not in MEDIA_ACTIONS:
            return False
        if action in {"mute", "volup", "voldown", "volume"}:
            return self._perform_volume(action, value)
        if self._control is None:
            return False
        try:
            import asyncio

            return asyncio.run(self._perform_session(action, value))
        except Exception as exc:
            self._log_once("control", "Could not control the current media player: %s", exc)
            return False

    async def _perform_session(self, action: str, value: int | None) -> bool:
        manager = await self._control.GlobalSystemMediaTransportControlsSessionManager.request_async()
        session = manager.get_current_session()
        if session is None:
            return False
        methods = {
            "playpause": session.try_toggle_play_pause_async,
            "next": session.try_skip_next_async,
            "prev": session.try_skip_previous_async,
        }
        if action == "seek":
            if value is None:
                return False
            result = await session.try_change_playback_position_async(value * 10_000)
        else:
            method = methods.get(action)
            if method is None:
                return False
            result = await method()
        return result is not False

    def _perform_volume(self, action: str, value: int | None) -> bool:
        if self._audio_utilities is None or self._comtypes is None:
            return False
        initialized = False
        try:
            self._comtypes.CoInitialize()
            initialized = True
            endpoint = self._audio_utilities.GetSpeakers().EndpointVolume
            if action == "mute":
                endpoint.SetMute(not bool(endpoint.GetMute()), None)
            elif action == "volup" or action == "voldown":
                current = float(endpoint.GetMasterVolumeLevelScalar())
                change = config.MEDIA_VOLUME_STEP
                level = current + change if action == "volup" else current - change
                endpoint.SetMasterVolumeLevelScalar(min(1.0, max(0.0, level)), None)
            elif value is not None:
                endpoint.SetMasterVolumeLevelScalar(min(100, max(0, value)) / 100.0, None)
            else:
                return False
            return True
        except Exception as exc:
            self._log_once("volume", "Could not change PC volume: %s", exc)
            return False
        finally:
            if initialized:
                self._comtypes.CoUninitialize()

    def is_muted(self) -> bool | None:
        if self._audio_utilities is None or self._comtypes is None:
            return None
        initialized = False
        try:
            self._comtypes.CoInitialize()
            initialized = True
            endpoint = self._audio_utilities.GetSpeakers().EndpointVolume
            return bool(endpoint.GetMute())
        except Exception as exc:
            self._log_once("mute", "Could not read the PC mute state: %s", exc)
            return None
        finally:
            if initialized:
                self._comtypes.CoUninitialize()

    def set_mute(self, muted: bool) -> bool:
        if self._audio_utilities is None or self._comtypes is None:
            return False
        initialized = False
        try:
            self._comtypes.CoInitialize()
            initialized = True
            endpoint = self._audio_utilities.GetSpeakers().EndpointVolume
            endpoint.SetMute(bool(muted), None)
            return True
        except Exception as exc:
            self._log_once("mute", "Could not change the PC mute state: %s", exc)
            return False
        finally:
            if initialized:
                self._comtypes.CoUninitialize()

    def set_volume(self, value: int) -> bool:
        """Set the master volume (M33.5 Controls module)."""
        if (
            self._audio_utilities is None
            or self._comtypes is None
            or isinstance(value, bool)
            or not isinstance(value, int)
            or not 0 <= value <= 100
        ):
            return False
        initialized = False
        try:
            self._comtypes.CoInitialize()
            initialized = True
            endpoint = self._audio_utilities.GetSpeakers().EndpointVolume
            endpoint.SetMasterVolumeLevelScalar(value / 100.0, None)
            return True
        except Exception as exc:
            self._log_once("volume", "Could not change PC volume: %s", exc)
            return False
        finally:
            if initialized:
                self._comtypes.CoUninitialize()

    def audio_apps(self) -> list[dict]:
        if self._audio_utilities is None or self._comtypes is None:
            return []
        initialized = False
        try:
            self._comtypes.CoInitialize()
            initialized = True
            apps: dict[str, dict] = {}
            for session in self._audio_utilities.GetAllSessions():
                process = session.Process
                if process is None:
                    continue
                process_id = str(process.pid)
                try:
                    name = process.name()
                    volume = round(
                        session.SimpleAudioVolume.GetMasterVolume() * 100
                    )
                except (OSError, AttributeError):
                    continue
                if name:
                    apps[process_id] = {
                        "id": process_id,
                        "name": name[:64],
                        "volume": min(100, max(0, volume)),
                    }
            return sorted(apps.values(), key=lambda item: item["name"].casefold())
        except Exception as exc:
            self._log_once("audio_apps", "Could not enumerate app audio sessions: %s", exc)
            return []
        finally:
            if initialized:
                self._comtypes.CoUninitialize()

    def set_audio_app_volume(self, process_id: str, volume: int) -> bool:
        if (
            self._audio_utilities is None
            or self._comtypes is None
            or not process_id.isdecimal()
            or not 0 <= volume <= 100
        ):
            return False
        initialized = False
        try:
            self._comtypes.CoInitialize()
            initialized = True
            target_pid = int(process_id)
            for session in self._audio_utilities.GetAllSessions():
                process = session.Process
                if process is not None and process.pid == target_pid:
                    session.SimpleAudioVolume.SetMasterVolume(volume / 100.0, None)
                    return True
            return False
        except Exception as exc:
            self._log_once("audio_app_volume", "Could not change app volume: %s", exc)
            return False
        finally:
            if initialized:
                self._comtypes.CoUninitialize()

    def audio_outputs(self) -> list[dict]:
        if self._audio_utilities is None or self._comtypes is None:
            return []
        initialized = False
        try:
            self._comtypes.CoInitialize()
            initialized = True
            from pycaw.constants import DEVICE_STATE, EDataFlow

            current = self._audio_utilities.GetSpeakers()
            current_id = getattr(current, "id", None)
            devices = []
            seen = set()
            for device in self._audio_utilities.GetAllDevices(
                data_flow=EDataFlow.eRender.value,
                device_state=DEVICE_STATE.ACTIVE.value,
            ):
                device_id = getattr(device, "id", None)
                name = getattr(device, "FriendlyName", None)
                if not isinstance(device_id, str) or not isinstance(name, str):
                    continue
                opaque_id = hashlib.sha256(device_id.encode("utf-8")).hexdigest()[:24]
                if opaque_id in seen:
                    continue
                seen.add(opaque_id)
                devices.append({
                    "id": opaque_id,
                    "name": name[:80],
                    "default": device_id == current_id,
                })
            return devices[:32]
        except Exception as exc:
            self._log_once("audio_outputs", "Could not enumerate audio outputs: %s", exc)
            return []
        finally:
            if initialized:
                self._comtypes.CoUninitialize()

    def set_audio_output(self, output_id: str) -> bool:
        if self._audio_utilities is None or self._comtypes is None:
            return False
        initialized = False
        try:
            self._comtypes.CoInitialize()
            initialized = True
            from pycaw.constants import DEVICE_STATE, EDataFlow, ERole

            for device in self._audio_utilities.GetAllDevices(
                data_flow=EDataFlow.eRender.value,
                device_state=DEVICE_STATE.ACTIVE.value,
            ):
                device_id = getattr(device, "id", None)
                if (
                    isinstance(device_id, str)
                    and hashlib.sha256(device_id.encode("utf-8")).hexdigest()[:24]
                    == output_id
                ):
                    self._audio_utilities.SetDefaultDevice(
                        device_id, [ERole.eConsole, ERole.eMultimedia]
                    )
                    return True
            return False
        except Exception as exc:
            self._log_once("audio_output", "Could not change the audio output: %s", exc)
            return False
        finally:
            if initialized:
                self._comtypes.CoUninitialize()

    def read_volume_sample(self) -> tuple[int, bool] | None:
        """Read endpoint volume and mute, reusing the endpoint for 1 Hz polls."""
        if self._audio_utilities is None or self._comtypes is None:
            return None
        initialized = False
        try:
            self._comtypes.CoInitialize()
            initialized = True
            endpoint = self._poll_endpoint
            if endpoint is None:
                endpoint = self._audio_utilities.GetSpeakers().EndpointVolume
                self._poll_endpoint = endpoint
            volume = min(
                100, max(0, round(endpoint.GetMasterVolumeLevelScalar() * 100)),
            )
            return volume, bool(endpoint.GetMute())
        except Exception as exc:
            self._poll_endpoint = None
            self._log_once("volume", "Could not read PC volume: %s", exc)
            return None
        finally:
            if initialized:
                self._comtypes.CoUninitialize()

    def _read_volume(self) -> int | None:
        if self._audio_utilities is None or self._comtypes is None:
            return None
        initialized = False
        try:
            self._comtypes.CoInitialize()
            initialized = True
            endpoint = self._audio_utilities.GetSpeakers().EndpointVolume
            return min(100, max(0, round(endpoint.GetMasterVolumeLevelScalar() * 100)))
        except Exception as exc:
            self._log_once("volume", "Could not read PC volume: %s", exc)
            return None
        finally:
            if initialized:
                self._comtypes.CoUninitialize()

    def _nothing_playing(self) -> MediaSnapshot:
        self._session = None
        return MediaSnapshot("", "", "", "stopped", 0, 0, self._read_volume(), "")

    def _log_once(self, key: str, message: str, error: Exception) -> None:
        if key not in self._logged_errors:
            log.warning(message, error)
            self._logged_errors.add(key)


class MediaPublisher:
    """Builds only meaningful `now` updates; art is sent only when the track changes."""

    def __init__(self, provider) -> None:
        self.provider = provider
        self._last: MediaSnapshot | None = None

    def poll(self, now_visible: bool) -> dict | None:
        current = self.provider.snapshot()
        if current is None:
            current = MediaSnapshot("", "", "", "stopped", 0, 0, None, "")
        track_changed = self._last is None or current.track_id != self._last.track_id
        state_changed = self._last is None or (
            current.title,
            current.artist,
            current.album,
            current.status,
            current.duration_ms,
            current.volume,
        ) != (
            self._last.title,
            self._last.artist,
            self._last.album,
            self._last.status,
            self._last.duration_ms,
            self._last.volume,
        )
        send_position = now_visible and current.status == "playing"
        self._last = current
        if not track_changed and not state_changed and not send_position:
            return None

        message = {
            "t": "now",
            "title": current.title or "Nothing playing",
            "artist": current.artist,
            "status": current.status,
            "pos": current.position_ms,
            "dur": current.duration_ms,
            "vol": current.volume,
        }
        if track_changed:
            artwork = self.provider.album_art() if current.track_id else None
            if artwork and len(artwork) <= config.MEDIA_ART_MAX_BYTES:
                message["art"] = base64.b64encode(artwork).decode("ascii")
            else:
                message["art"] = None
        return message
