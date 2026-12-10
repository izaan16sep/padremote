"""M8: the Windows media session is faked; no real player, speaker or WinRT call is made."""

from __future__ import annotations

import asyncio
import base64
import io
import unittest
from datetime import timedelta
from types import SimpleNamespace
from unittest import mock

from padserver import config, media, mediaart


class FakeStatus:
    def __init__(self, name: str) -> None:
        self.name = name


class FakeTimeline:
    def __init__(self, position_s: float, duration_s: float) -> None:
        self.position = timedelta(seconds=position_s)
        self.end_time = timedelta(seconds=duration_s)


class FakeProperties:
    def __init__(self, title="", artist="", album="", thumbnail=None) -> None:
        self.title = title
        self.artist = artist
        self.album_title = album
        self.thumbnail = thumbnail


class FakeSession:
    def __init__(self, props=None, status="PLAYING", position_s=12, duration_s=180) -> None:
        self.props = props or FakeProperties("Song", "Band", "Album")
        self.status = status
        self.position_s = position_s
        self.duration_s = duration_s
        self.calls: list[str] = []
        self.seeks: list[float] = []

    async def try_get_media_properties_async(self):
        return self.props

    def get_playback_info(self):
        return SimpleNamespace(playback_status=FakeStatus(self.status))

    def get_timeline_properties(self):
        return FakeTimeline(self.position_s, self.duration_s)

    async def try_toggle_play_pause_async(self):
        self.calls.append("playpause")

    async def try_skip_next_async(self):
        self.calls.append("next")

    async def try_skip_previous_async(self):
        self.calls.append("prev")

    async def try_change_playback_position_async(self, position):
        self.seeks.append(position.total_seconds())


class FakeManager:
    def __init__(self, session) -> None:
        self.session = session

    def get_current_session(self):
        return self.session


def fake_control(session):
    class Manager:
        @staticmethod
        async def request_async():
            return FakeManager(session)

    return SimpleNamespace(GlobalSystemMediaTransportControlsSessionManager=Manager)


class FakeStream:
    def __init__(self, data: bytes) -> None:
        self.size = len(data)
        self.data = data


class FakeReference:
    def __init__(self, data: bytes) -> None:
        self.data = data

    async def open_read_async(self):
        return FakeStream(self.data)


class FakeReader:
    def __init__(self, stream) -> None:
        self.stream = stream

    async def load_async(self, size):
        return size

    def read_buffer(self, size):
        return self.stream.data

    def close(self):
        pass


class FakeEndpoint:
    def __init__(self) -> None:
        self.scalar = 0.5
        self.muted = False
        self.writes: list[float] = []

    def GetMasterVolumeLevelScalar(self):
        return self.scalar

    def SetMasterVolumeLevelScalar(self, value, _context):
        self.scalar = value
        self.writes.append(value)

    def GetMute(self):
        return self.muted

    def SetMute(self, value, _context):
        self.muted = value


def fake_pycaw(endpoint):
    return SimpleNamespace(
        AudioUtilities=SimpleNamespace(
            GetSpeakers=lambda: SimpleNamespace(EndpointVolume=endpoint)
        )
    )


def png_bytes() -> bytes:
    from PIL import Image

    image = Image.new("RGB", (600, 600), (180, 20, 30))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


_UNSET = object()


def build(session=None, endpoint=None, image=_UNSET, dry_run=False):
    return media.MediaProvider(
        control=fake_control(session),
        streams=SimpleNamespace(DataReader=FakeReader),
        pycaw_module=fake_pycaw(endpoint or FakeEndpoint()),
        comtypes_module=None,
        image_module=mediaart.load_image() if image is _UNSET else image,
        dry_run=dry_run,
    )


class NowPlayingTests(unittest.TestCase):
    def test_nothing_playing_is_graceful(self):
        provider = build(session=None)

        snapshot = provider.read_once()

        self.assertEqual(snapshot.status, "none")
        self.assertEqual(snapshot.title, "")
        self.assertEqual(snapshot.vol, 50)

    def test_playing_track_fields(self):
        provider = build(FakeSession())

        snapshot = provider.read_once()

        self.assertEqual(snapshot.title, "Song")
        self.assertEqual(snapshot.artist, "Band")
        self.assertEqual(snapshot.status, "playing")
        self.assertEqual(snapshot.pos_ms, 12_000)
        self.assertEqual(snapshot.dur_ms, 180_000)

    def test_paused_and_stopped_map_to_plain_states(self):
        self.assertEqual(build(FakeSession(status="PAUSED")).read_once().status, "paused")
        self.assertEqual(build(FakeSession(status="STOPPED")).read_once().status, "stopped")
        self.assertEqual(build(FakeSession(status="CLOSED")).read_once().status, "none")

    def test_album_art_is_a_small_jpeg(self):
        session = FakeSession(props=FakeProperties("Song", "Band", "Album", FakeReference(png_bytes())))
        provider = build(session)

        snapshot = provider.read_once()

        self.assertIsNotNone(snapshot.art)
        raw = base64.b64decode(snapshot.art)
        self.assertTrue(raw.startswith(b"\xff\xd8"))          # JPEG start-of-image
        self.assertLessEqual(len(raw), config.MEDIA_ART_MAX_BYTES)
        self.assertEqual(snapshot.art_token, 1)

    def test_art_token_only_changes_when_the_track_changes(self):
        session = FakeSession(props=FakeProperties("Song", "Band", "Album", FakeReference(png_bytes())))
        provider = build(session)
        first = provider.read_once()
        second = provider.read_once()
        session.props.title = "Other song"
        third = provider.read_once()

        self.assertEqual(first.art_token, second.art_token)
        self.assertGreater(third.art_token, second.art_token)

    def test_art_is_left_out_without_pillow(self):
        session = FakeSession(props=FakeProperties("Song", "Band", "Album", FakeReference(b"not an image")))
        provider = build(session, image=None)

        self.assertIsNone(provider.read_once().art)


class MediaActionTests(unittest.TestCase):
    def test_playpause_next_and_previous(self):
        session = FakeSession()
        provider = build(session)

        provider.read_once()
        for action in ("playpause", "next", "prev"):
            self.assertTrue(provider.submit("action", action))
            provider.read_once()

        self.assertEqual(session.calls, ["playpause", "next", "prev"])

    def test_volume_and_mute(self):
        endpoint = FakeEndpoint()
        provider = build(FakeSession(), endpoint=endpoint)
        provider.read_once()

        provider.submit("vol", 42)
        provider.read_once()
        self.assertAlmostEqual(endpoint.writes[-1], 0.42)

        provider.submit("action", "mute")
        provider.read_once()
        self.assertTrue(endpoint.muted)

        provider.submit("action", "volup")
        provider.read_once()
        self.assertAlmostEqual(endpoint.scalar, 0.47)

    def test_seek_is_clamped_to_the_track(self):
        session = FakeSession(duration_s=10)
        provider = build(session)
        provider.read_once()

        provider.submit("seek", 50_000)
        provider.read_once()

        self.assertEqual(session.seeks, [10.0])

    def test_dry_run_never_performs_an_intent(self):
        provider = build(FakeSession(), dry_run=True)

        self.assertFalse(provider.submit("action", "playpause"))
        self.assertFalse(provider.submit("vol", 10))

    def test_bad_command_lines_are_refused(self):
        provider = build(FakeSession())
        self.assertFalse(media.handle_command(provider, {"t": "media"}))
        self.assertFalse(media.handle_command(provider, {"t": "media", "a": "rm -rf"}))
        self.assertFalse(media.handle_command(provider, {"t": "media", "vol": 101}))
        self.assertFalse(media.handle_command(provider, {"t": "media", "seek": -3}))
        self.assertFalse(media.handle_command(None, {"t": "media", "a": "next"}))


class MissingPackageTests(unittest.TestCase):
    def test_missing_windows_packages_are_described_not_fatal(self):
        provider = media.MediaProvider(
            control=None, streams=None, pycaw_module=None,
            comtypes_module=None, image_module=None,
        )

        lines = provider.describe_support()
        self.assertTrue(any("Now playing needs" in line for line in lines))
        self.assertTrue(any("volume slider" in line for line in lines))
        self.assertEqual(provider.poll().status, "none")
        provider.start()
        self.assertIsNone(provider._thread)


class FakeProvider:
    def __init__(self, snapshot) -> None:
        self.snapshot = snapshot

    def poll(self):
        return self.snapshot


class StreamerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        patcher = mock.patch.object(config, "MEDIA_PUSH_S", 0.01)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def test_first_now_line_carries_the_track_and_art(self):
        snapshot = media.NowSnapshot(
            track="Song\x00Band\x00Album", title="Song", artist="Band",
            status="playing", pos_ms=1000, dur_ms=180_000, vol=30, art="QUJD",
            art_token=1,
        )
        sent: list[dict] = []

        async def send(message):
            sent.append(message)

        task = asyncio.create_task(media.MediaStreamer(FakeProvider(snapshot), send).run())
        await asyncio.sleep(0.05)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task

        self.assertTrue(sent)
        first = sent[0]
        self.assertEqual(first["t"], "now")
        self.assertEqual(first["title"], "Song")
        self.assertEqual(first["status"], "playing")
        self.assertEqual(first["art"], "QUJD")


if __name__ == "__main__":
    unittest.main()
