"""Now playing and PC volume (Section 4.2 `now` / `media`, Section 7.3, M8).

Every Windows package is optional. Without the winrt media packages the Now tab says
"Nothing playing"; without pycaw the volume controls do nothing. A missing package is a
plain note in the console, never a failed start.

Nothing here touches the asyncio event loop in a blocking way: one worker thread owns the
Windows calls and publishes an immutable snapshot, and `poll()` returns it instantly.
The phone sends only fixed intent names or a volume/position number (rule 8); no path,
command or shell is ever involved.
"""

from __future__ import annotations

import asyncio
import datetime
import logging
import queue
import threading
import time
from dataclasses import dataclass
from typing import Any

from . import config, mediaart

log = logging.getLogger(__name__)

_MISSING = object()


def _import(name: str) -> Any:
    """Import an optional package, or return None. Never raises."""
    try:
        return __import__(name, fromlist=["*"])
    except ImportError:
        return None
    except Exception:  # a broken install must not stop the server either
        log.debug("could not import %s", name, exc_info=True)
        return None


def _ms(value: object) -> int:
    """A winrt TimeSpan (datetime.timedelta) as whole milliseconds."""
    try:
        return max(0, int(value.total_seconds() * 1000))  # type: ignore[union-attr]
    except Exception:
        return 0


def _percent(value: object) -> int:
    try:
        return max(0, min(100, int(round(float(value)))))  # type: ignore[arg-type]
    except Exception:
        return 0


@dataclass(frozen=True)
class NowSnapshot:
    """One immutable now-playing reading. `art` is base64 JPEG, not raw bytes."""

    track: str = ""
    title: str = ""
    artist: str = ""
    status: str = "none"       # none / playing / paused / stopped
    pos_ms: int = 0
    dur_ms: int = 0
    vol: int = 0
    mute: bool = False
    art: str | None = None
    art_token: int = 0


class MediaProvider:
    def __init__(
        self,
        control: Any = _MISSING,
        streams: Any = _MISSING,
        pycaw_module: Any = _MISSING,
        comtypes_module: Any = _MISSING,
        image_module: Any = _MISSING,
        dry_run: bool = False,
    ) -> None:
        # `_MISSING` means "go and look for the real package"; tests pass fakes or None.
        self._control = (
            _import("winrt.windows.media.control") if control is _MISSING else control
        )
        self._streams = (
            _import("winrt.windows.storage.streams") if streams is _MISSING else streams
        )
        self._pycaw = (
            _import("pycaw.pycaw") if pycaw_module is _MISSING else pycaw_module
        )
        self._comtypes = (
            _import("comtypes") if comtypes_module is _MISSING else comtypes_module
        )
        self._image = mediaart.load_image() if image_module is _MISSING else image_module
        self.dry_run = dry_run

        self._endpoint: Any = None
        self._com_ready = False
        self._session: Any = None
        self._art_track = ""
        self._art_b64: str | None = None
        self._art_token = 0

        self._lock = threading.Lock()
        self._snapshot = NowSnapshot()
        self._queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._manager_failed = False

    # --- what is available ---
    def describe_support(self) -> list[str]:
        lines: list[str] = []
        if self._control is None:
            lines.append(
                "Now playing needs the winrt-Windows.Media.Control packages "
                "(pip install -r requirements.txt); the Now tab will say Nothing playing"
            )
        if self._control is not None and self._streams is None:
            lines.append("Album art needs winrt-Windows.Storage.Streams; it will be left out")
        if self._image is None:
            lines.append(
                "Album art needs the 'pillow' package (pip install pillow); it will be left out"
            )
        if self._pycaw is None:
            lines.append(
                "The volume slider needs the 'pycaw' package (pip install pycaw); "
                "it will do nothing"
            )
        return lines

    # --- lifecycle ---
    def start(self) -> None:
        if self._thread is not None or (self._control is None and self._pycaw is None):
            return
        self._thread = threading.Thread(target=self._run, name="media", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(timeout=1.0)

    def poll(self) -> NowSnapshot:
        """The latest reading, instantly. Never performs a Windows call."""
        with self._lock:
            return self._snapshot

    def submit(self, kind: str, value: object = None) -> bool:
        """Queue one intent for the worker thread. False when it cannot be performed."""
        if self.dry_run or kind not in ("action", "vol", "seek"):
            return False
        self._queue.put((kind, value))
        return True

    def read_once(self) -> NowSnapshot:
        """One synchronous sample (tests and the first banner). Safe before `start()`."""
        loop = asyncio.new_event_loop()
        try:
            manager = self._request_manager(loop)
            self._drain_actions(loop)
            snapshot = self._read(loop, manager)
            self._publish(snapshot)
            return snapshot
        finally:
            loop.close()

    # --- worker thread ---
    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        manager = None
        retry_at = 0.0
        try:
            while not self._stop.is_set():
                if self._control is not None and manager is None:
                    if time.monotonic() >= retry_at:
                        manager = self._request_manager(loop)
                        retry_at = time.monotonic() + config.MEDIA_RETRY_S
                self._drain_actions(loop)
                self._publish(self._read(loop, manager))
                self._stop.wait(config.MEDIA_SAMPLE_S)
        finally:
            self._session = None
            try:
                loop.close()
            except Exception:
                log.debug("media loop close failed", exc_info=True)

    def _publish(self, snapshot: NowSnapshot) -> None:
        with self._lock:
            self._snapshot = snapshot

    def _request_manager(self, loop: asyncio.AbstractEventLoop) -> Any:
        if self._control is None:
            return None
        try:
            manager = loop.run_until_complete(
                self._control.GlobalSystemMediaTransportControlsSessionManager.request_async()
            )
            if self._manager_failed:
                log.info("media session is available again")
                self._manager_failed = False
            return manager
        except Exception as exc:
            if not self._manager_failed:
                log.info("the Windows media session is unavailable (%s)", exc)
                self._manager_failed = True
            return None

    # --- reading ---
    def _read(self, loop: asyncio.AbstractEventLoop, manager: Any) -> NowSnapshot:
        vol, mute = self._volume_state()
        if manager is None:
            return NowSnapshot(vol=vol, mute=mute)

        try:
            session = manager.get_current_session()
        except Exception:
            log.debug("could not read the current media session", exc_info=True)
            session = None
        self._session = session

        if session is None:
            self._art_track, self._art_b64 = "", None
            return NowSnapshot(vol=vol, mute=mute)

        try:
            snapshot = loop.run_until_complete(self._gather(session))
        except Exception:
            log.debug("could not read now playing", exc_info=True)
            snapshot = NowSnapshot(status="none")
        return NowSnapshot(
            track=snapshot.track,
            title=snapshot.title,
            artist=snapshot.artist,
            status=snapshot.status,
            pos_ms=snapshot.pos_ms,
            dur_ms=snapshot.dur_ms,
            vol=vol,
            mute=mute,
            art=snapshot.art,
            art_token=snapshot.art_token,
        )

    async def _gather(self, session: Any) -> NowSnapshot:
        props = await session.try_get_media_properties_async()
        title = str(getattr(props, "title", "") or "")
        artist = str(getattr(props, "artist", "") or "")
        album = str(getattr(props, "album_title", "") or "")
        track = f"{title}\x00{artist}\x00{album}"

        status = _status_name(session.get_playback_info().playback_status)
        if status == "none":
            return NowSnapshot(status="none")

        timeline = session.get_timeline_properties()
        pos_ms = _ms(getattr(timeline, "position", None))
        dur_ms = _ms(getattr(timeline, "end_time", None))

        if track != self._art_track or self._art_b64 is None:
            if track != self._art_track:
                self._art_b64 = None
            raw = await self._thumbnail(getattr(props, "thumbnail", None))
            if raw:
                encoded = mediaart.encode_jpeg(
                    raw,
                    config.MEDIA_ART_MAX_BYTES,
                    config.MEDIA_ART_MAX_PX,
                    self._image,
                )
                if encoded:
                    self._art_b64 = encoded
                    self._art_token += 1
            self._art_track = track

        return NowSnapshot(
            track=track,
            title=title,
            artist=artist,
            status=status,
            pos_ms=pos_ms,
            dur_ms=dur_ms,
            art=self._art_b64,
            art_token=self._art_token,
        )

    async def _thumbnail(self, reference: Any) -> bytes | None:
        if reference is None or self._streams is None:
            return None
        try:
            stream = await reference.open_read_async()
            size = int(stream.size)
            if size <= 0 or size > config.MEDIA_ART_SOURCE_MAX_BYTES:
                return None
            reader = self._streams.DataReader(stream)
            await reader.load_async(size)
            data = bytes(reader.read_buffer(size))
            try:
                reader.close()
            except Exception:
                pass
            return data
        except Exception:
            log.debug("album art could not be read", exc_info=True)
            return None

    # --- volume (pycaw) ---
    def _volume_state(self) -> tuple[int, bool]:
        endpoint = self._volume_endpoint()
        if endpoint is None:
            return 0, False
        try:
            value = _percent(endpoint.GetMasterVolumeLevelScalar() * 100)
            return value, bool(endpoint.GetMute())
        except Exception:
            self._endpoint = None
            return 0, False

    def _volume_endpoint(self) -> Any:
        if self._endpoint is not None:
            return self._endpoint
        if self._pycaw is None:
            return None
        if self._comtypes is not None and not self._com_ready:
            try:
                self._comtypes.CoInitialize()
            except Exception:
                log.debug("CoInitialize failed", exc_info=True)
            self._com_ready = True
        try:
            device = self._pycaw.AudioUtilities.GetSpeakers()
            self._endpoint = device.EndpointVolume
        except Exception:
            log.info("the PC volume is not available (%s)", "pycaw could not open the speakers")
            self._endpoint = None
        return self._endpoint

    # --- actions ---
    def _drain_actions(self, loop: asyncio.AbstractEventLoop) -> None:
        while True:
            try:
                kind, value = self._queue.get_nowait()
            except queue.Empty:
                return
            try:
                self._apply(loop, kind, value)
            except Exception:
                log.warning("media action %s failed", kind, exc_info=True)

    def _apply(self, loop: asyncio.AbstractEventLoop, kind: str, value: object) -> None:
        if kind == "vol":
            self._set_volume(int(value))  # type: ignore[arg-type]
            return
        if kind == "seek":
            self._seek(loop, int(value))  # type: ignore[arg-type]
            return

        action = str(value)
        if action == "mute":
            self._toggle_mute()
            return
        if action in ("volup", "voldown"):
            current, _ = self._volume_state()
            step = config.MEDIA_VOLUME_STEP
            self._set_volume(current + step if action == "volup" else current - step)
            return

        session = self._session
        if session is None:
            return
        if action == "playpause":
            loop.run_until_complete(session.try_toggle_play_pause_async())
        elif action == "next":
            loop.run_until_complete(session.try_skip_next_async())
        elif action == "prev":
            loop.run_until_complete(session.try_skip_previous_async())

    def _set_volume(self, value: int) -> None:
        endpoint = self._volume_endpoint()
        if endpoint is None:
            return
        endpoint.SetMasterVolumeLevelScalar(_percent(value) / 100.0, None)

    def _toggle_mute(self) -> None:
        endpoint = self._volume_endpoint()
        if endpoint is None:
            return
        endpoint.SetMute(not bool(endpoint.GetMute()), None)

    def _seek(self, loop: asyncio.AbstractEventLoop, target_ms: int) -> None:
        session = self._session
        if session is None:
            return
        duration = self.poll().dur_ms
        target = max(0, min(target_ms, duration)) if duration > 0 else max(0, target_ms)
        loop.run_until_complete(
            session.try_change_playback_position_async(
                datetime.timedelta(milliseconds=target)
            )
        )


def _status_name(value: object) -> str:
    name = getattr(value, "name", "")
    name = str(name).upper()
    if name == "PLAYING":
        return "playing"
    if name in ("PAUSED", "OPENED", "CHANGING"):
        return "paused"
    if name == "STOPPED":
        return "stopped"
    return "none"


def handle_command(provider: MediaProvider | None, message: dict) -> bool:
    """Validate one `media` line and queue its intent. Never raises."""
    if provider is None:
        return False
    if "seek" in message:
        value = message.get("seek")
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            return False
        return provider.submit("seek", value)
    if "vol" in message:
        value = message.get("vol")
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100:
            return False
        return provider.submit("vol", value)
    action = message.get("a")
    if isinstance(action, str) and action in config.MEDIA_ACTIONS:
        return provider.submit("action", action)
    return False


class MediaStreamer:
    """One `now` push loop per control connection (Section 4.2, M8)."""

    def __init__(self, provider: MediaProvider, send: Any) -> None:
        self.provider = provider
        self.send = send

    async def run(self) -> None:
        last_track: str | None = None
        last_art = 0
        last_state: tuple[str, int, bool] | None = None
        last_pos = 0.0
        while True:
            snap = self.provider.poll()
            now = time.monotonic()
            track_changed = snap.track != last_track
            state = (snap.status, snap.vol, snap.mute)
            changed = track_changed or state != last_state or snap.art_token != last_art
            pos_due = snap.status == "playing" and now - last_pos >= config.MEDIA_POSITION_S

            if changed or pos_due:
                message = {
                    "t": "now",
                    "title": snap.title,
                    "artist": snap.artist,
                    "status": snap.status,
                    "pos": snap.pos_ms,
                    "dur": snap.dur_ms,
                    "vol": snap.vol,
                    "mute": snap.mute,
                }
                if snap.art is not None and (track_changed or snap.art_token != last_art):
                    message["art"] = snap.art
                await self.send(message)
                last_track = snap.track
                last_state = state
                last_art = snap.art_token
                last_pos = now

            await asyncio.sleep(config.MEDIA_PUSH_S)
