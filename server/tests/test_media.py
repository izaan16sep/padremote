"""M8 media payloads and controls; every Windows, WinRT and audio call is faked."""

from __future__ import annotations

import asyncio
import base64
import threading
import unittest
from io import BytesIO
from types import SimpleNamespace
from unittest import mock

from padserver import config, control, media
from tests.apps_fakes import FakeAppCatalog

try:
    from PIL import Image
except ImportError:
    Image = None


def snapshot(
    title="Song",
    artist="Artist",
    album="Album",
    status="playing",
    position_ms=1000,
    duration_ms=180000,
    volume=35,
    track_id="track-1",
):
    return media.MediaSnapshot(
        title, artist, album, status, position_ms, duration_ms, volume, track_id
    )


class FakeProvider:
    def __init__(self, values, art=None):
        self.values = iter(values)
        self.art = art
        self.art_calls = 0
        self.calls = []

    def snapshot(self):
        return next(self.values)

    def album_art(self):
        self.art_calls += 1
        return self.art

    def perform(self, action, value):
        self.calls.append((action, value))
        return True


class MediaPublisherTests(unittest.TestCase):
    def test_initial_message_contains_track_fields_and_art_under_size_limit(self):
        art = b"\xff\xd8" + b"x" * 100
        publisher = media.MediaPublisher(FakeProvider([snapshot()], art))
        message = publisher.poll(now_visible=False)
        self.assertEqual(
            {key: message[key] for key in ("t", "title", "artist", "status", "pos", "dur", "vol")},
            {
                "t": "now", "title": "Song", "artist": "Artist",
                "status": "playing", "pos": 1000, "dur": 180000, "vol": 35,
            },
        )
        self.assertEqual(base64.b64decode(message["art"]), art)

    def test_art_is_sent_only_on_track_change_and_only_when_within_limit(self):
        too_large = b"x" * (config.MEDIA_ART_MAX_BYTES + 1)
        provider = FakeProvider([snapshot(), snapshot(position_ms=2000), snapshot(track_id="track-2")], too_large)
        publisher = media.MediaPublisher(provider)
        first = publisher.poll(now_visible=False)
        hidden_position = publisher.poll(now_visible=False)
        changed_track = publisher.poll(now_visible=False)
        self.assertIsNone(hidden_position)
        self.assertIsNone(first["art"])
        self.assertIn("art", changed_track)
        self.assertIsNone(changed_track["art"])
        self.assertEqual(provider.art_calls, 2)

    def test_position_updates_only_while_visible_and_playing(self):
        provider = FakeProvider([
            snapshot(),
            snapshot(position_ms=2000),
            snapshot(position_ms=3000, status="paused"),
        ])
        publisher = media.MediaPublisher(provider)
        publisher.poll(now_visible=False)
        self.assertIsNone(publisher.poll(now_visible=False))
        playing_update = publisher.poll(now_visible=True)
        self.assertEqual((playing_update["pos"], playing_update["status"]), (3000, "paused"))

    def test_playing_position_is_sent_once_per_poll_when_visible(self):
        provider = FakeProvider([snapshot(), snapshot(position_ms=2000)])
        publisher = media.MediaPublisher(provider)
        publisher.poll(now_visible=True)
        update = publisher.poll(now_visible=True)
        self.assertEqual(update["pos"], 2000)
        self.assertNotIn("art", update)

    def test_no_player_has_plain_nothing_playing_title(self):
        publisher = media.MediaPublisher(FakeProvider([None]))
        message = publisher.poll(now_visible=False)
        self.assertEqual(message["title"], "Nothing playing")
        self.assertEqual(message["status"], "stopped")

    @unittest.skipIf(Image is None, "Pillow is an optional server package.")
    def test_art_is_encoded_as_a_small_jpeg(self):
        output = BytesIO()
        Image.new("RGB", (1600, 1200), "blue").save(output, format="PNG")
        jpeg = media.compress_album_art(output.getvalue())
        self.assertIsNotNone(jpeg)
        self.assertLessEqual(len(jpeg), config.MEDIA_ART_MAX_BYTES)
        self.assertTrue(jpeg.startswith(b"\xff\xd8"))


class MediaCommandTests(unittest.TestCase):
    def test_protocol_accepts_only_fixed_actions_and_bounded_values(self):
        for action in ("playpause", "next", "prev", "mute", "volup", "voldown"):
            self.assertEqual(control.parse_media_command({"a": action}), (action, None))
        self.assertEqual(control.parse_media_command({"a": "seek", "pos": 45000}), ("seek", 45000))
        self.assertEqual(control.parse_media_command({"vol": 75}), ("volume", 75))
        for message in (
            {"a": "run"},
            {"a": "seek", "pos": -1},
            {"a": "seek", "pos": True},
            {"vol": 101},
            {"vol": False},
        ):
            with self.subTest(message=message):
                self.assertIsNone(control.parse_media_command(message))

    def test_all_validated_commands_are_delegated_to_the_fake_provider(self):
        provider = FakeProvider([])
        commands = [
            {"a": "playpause"},
            {"a": "next"},
            {"a": "prev"},
            {"a": "mute"},
            {"a": "volup"},
            {"a": "voldown"},
            {"a": "seek", "pos": 5000},
            {"vol": 60},
        ]
        for command in commands:
            action, value = control.parse_media_command(command)
            provider.perform(action, value)
        self.assertEqual(provider.calls, [
            ("playpause", None), ("next", None), ("prev", None), ("mute", None),
            ("volup", None), ("voldown", None), ("seek", 5000), ("volume", 60),
        ])

    def test_explicit_mute_read_and_set_use_the_master_endpoint(self):
        endpoint = mock.Mock()
        endpoint.GetMute.return_value = True
        backend = media.WindowsMediaBackend()
        backend._audio_utilities = SimpleNamespace(
            GetSpeakers=lambda: SimpleNamespace(EndpointVolume=endpoint)
        )
        backend._comtypes = SimpleNamespace(
            CoInitialize=mock.Mock(), CoUninitialize=mock.Mock()
        )

        self.assertTrue(backend.is_muted())
        self.assertTrue(backend.set_mute(False))

        endpoint.SetMute.assert_called_once_with(False, None)
        self.assertEqual(backend._comtypes.CoInitialize.call_count, 2)
        self.assertEqual(backend._comtypes.CoUninitialize.call_count, 2)

    def test_winrt_controls_and_volume_calls_use_fakes(self):
        calls = []

        class FakeSession:
            async def try_toggle_play_pause_async(self):
                calls.append(("playpause", None))
                return True

            async def try_skip_next_async(self):
                calls.append(("next", None))
                return True

            async def try_skip_previous_async(self):
                calls.append(("prev", None))
                return True

            async def try_change_playback_position_async(self, ticks):
                calls.append(("seek", ticks))
                return True

        session = FakeSession()

        class FakeManager:
            @staticmethod
            async def request_async():
                return SimpleNamespace(get_current_session=lambda: session)

        endpoint = mock.Mock()
        endpoint.GetMasterVolumeLevelScalar.return_value = 0.5
        endpoint.GetMute.return_value = False
        backend = media.WindowsMediaBackend()
        backend._control = SimpleNamespace(
            GlobalSystemMediaTransportControlsSessionManager=FakeManager
        )
        backend._audio_utilities = SimpleNamespace(
            GetSpeakers=lambda: SimpleNamespace(EndpointVolume=endpoint)
        )
        backend._comtypes = SimpleNamespace(
            CoInitialize=mock.Mock(), CoUninitialize=mock.Mock()
        )

        for action, value in (
            ("playpause", None), ("next", None), ("prev", None), ("seek", 1234)
        ):
            self.assertTrue(backend.perform(action, value))
        self.assertTrue(backend.perform("volume", 75))
        self.assertTrue(backend.perform("mute"))
        self.assertTrue(backend.perform("volup"))
        self.assertTrue(backend.perform("voldown"))

        self.assertEqual(calls, [
            ("playpause", None), ("next", None), ("prev", None), ("seek", 12_340_000),
        ])
        endpoint.SetMasterVolumeLevelScalar.assert_any_call(0.75, None)
        endpoint.SetMasterVolumeLevelScalar.assert_any_call(0.55, None)
        endpoint.SetMasterVolumeLevelScalar.assert_any_call(0.45, None)
        endpoint.SetMute.assert_called_once_with(True, None)
        self.assertEqual(backend._comtypes.CoInitialize.call_count, 4)
        self.assertEqual(backend._comtypes.CoUninitialize.call_count, 4)

    def test_missing_optional_packages_leave_media_unavailable_with_plain_notes(self):
        with mock.patch.dict(
            "sys.modules",
            {"winrt.windows.media": None, "pycaw.pycaw": None, "comtypes": None, "PIL": None},
        ):
            backend = media.WindowsMediaBackend()
        self.assertEqual(backend.snapshot().title, "")
        self.assertFalse(backend.perform("playpause"))
        self.assertTrue(any("winrt-Windows.Media.Control" in note for note in backend.describe_support()))
        self.assertTrue(any("pycaw and comtypes" in note for note in backend.describe_support()))


class MediaDispatchTests(unittest.IsolatedAsyncioTestCase):
    async def test_now_subscription_does_not_change_stats_subscription(self):
        server = control.ControlServer(
            udp=None,
            media_provider=FakeProvider([]),
            app_catalog=FakeAppCatalog(),
        )
        reader = asyncio.StreamReader()
        reader.feed_data(b'{"t":"sub","now":true}\n')
        reader.feed_eof()
        writer = SimpleNamespace(
            write=mock.Mock(),
            drain=mock.AsyncMock(),
            close=mock.Mock(),
        )
        conn = control._Conn(writer, "127.0.0.1")
        conn.stats_task = asyncio.create_task(asyncio.sleep(10))
        try:
            await server._pump(reader, conn)
            self.assertTrue(conn.now_subscribed)
            self.assertFalse(conn.stats_task.cancelled())
        finally:
            conn.stats_task.cancel()
            await server.close()

    async def test_control_server_dispatches_only_validated_commands_off_loop(self):
        complete = threading.Event()

        class DispatchProvider(FakeProvider):
            def perform(self, action, value):
                super().perform(action, value)
                if len(self.calls) == 8:
                    complete.set()
                return True

        provider = DispatchProvider([])
        server = control.ControlServer(
            udp=None,
            media_provider=provider,
            app_catalog=FakeAppCatalog(),
        )
        try:
            commands = [
                {"a": "playpause"}, {"a": "next"}, {"a": "prev"}, {"a": "mute"},
                {"a": "volup"}, {"a": "voldown"}, {"a": "seek", "pos": 5000},
                {"vol": 60},
            ]
            for command in commands:
                server._start_media_control(command)
            self.assertTrue(await asyncio.to_thread(complete.wait, 2))
            self.assertEqual(len(provider.calls), 8)
            server.dry_run = True
            server._start_media_control({"a": "next"})
            self.assertEqual(len(provider.calls), 8)
        finally:
            await server.close()


if __name__ == "__main__":
    unittest.main()
