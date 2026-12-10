"""M8 control wiring: `sub media` and the `media` intents."""

from __future__ import annotations

import asyncio
import json
import unittest
from unittest import mock

from padserver import config, control, media, udp_receiver

PIN = "123456"
HOST = "127.0.0.1"


class FakeStats:
    def sample(self) -> dict:
        return {"t": "stats", "cpu": 1, "gpu": None, "ram": 2}

    def close(self) -> None:
        pass


class FakeMediaProvider:
    def __init__(self) -> None:
        self.submitted: list[tuple[str, object]] = []
        self.snapshot = media.NowSnapshot(
            track="Song\x00Band", title="Song", artist="Band", status="playing",
            pos_ms=1000, dur_ms=200_000, vol=40, mute=False, art="QUJD", art_token=1,
        )

    def poll(self):
        return self.snapshot

    def submit(self, kind: str, value: object = None) -> bool:
        self.submitted.append((kind, value))
        return True


class MediaControlTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        patcher = mock.patch.object(config, "MEDIA_PUSH_S", 0.02)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.media = FakeMediaProvider()
        self.receiver = udp_receiver.UdpReceiver(port=0, host=HOST, dry_run=True)
        self.receiver.start()
        await asyncio.to_thread(self.receiver.ready.wait, 2.0)
        self.server = control.ControlServer(
            self.receiver, PIN, host=HOST, tcp_port=0,
            udp_port=self.receiver.bound_port, stats=FakeStats(),
            media=self.media,
        )
        await self.server.start()

    async def asyncTearDown(self) -> None:
        await self.server.close()
        self.receiver.stop()
        await asyncio.to_thread(self.receiver.join, 2.0)

    async def connect(self):
        reader, writer = await asyncio.open_connection(HOST, self.server.bound_port)
        await self.send(writer, {"t": "hello", "proto": config.PROTO_VERSION, "pin": PIN, "device": "t"})
        await self.next_of_type(reader, "welcome")
        return reader, writer

    async def send(self, writer, payload: dict) -> None:
        writer.write(json.dumps(payload).encode() + b"\n")
        await writer.drain()

    async def next_of_type(self, reader, kind: str):
        while True:
            line = await asyncio.wait_for(reader.readline(), 3.0)
            message = json.loads(line)
            if message.get("t") == kind:
                return message

    async def wait_for(self, predicate, timeout: float = 3.0) -> bool:
        end = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < end:
            if predicate():
                return True
            await asyncio.sleep(0.01)
        return predicate()

    async def test_no_now_lines_until_the_phone_subscribes(self):
        reader, writer = await self.connect()

        with self.assertRaises(asyncio.TimeoutError):
            await asyncio.wait_for(
                self.next_of_type(reader, "now"), 0.2
            )
        writer.close()

    async def test_subscribe_pushes_now_with_art_and_volume(self):
        reader, writer = await self.connect()

        await self.send(writer, {"t": "sub", "media": True})
        now = await self.next_of_type(reader, "now")

        self.assertEqual(now["title"], "Song")
        self.assertEqual(now["artist"], "Band")
        self.assertEqual(now["status"], "playing")
        self.assertEqual(now["pos"], 1000)
        self.assertEqual(now["dur"], 200_000)
        self.assertEqual(now["vol"], 40)
        self.assertEqual(now["art"], "QUJD")
        writer.close()

    async def test_media_intents_reach_the_provider(self):
        reader, writer = await self.connect()

        await self.send(writer, {"t": "media", "a": "next"})
        await self.send(writer, {"t": "media", "vol": 55})
        await self.send(writer, {"t": "media", "seek": 2500})
        await self.send(writer, {"t": "media", "a": "rm -rf"})

        self.assertTrue(await self.wait_for(lambda: len(self.media.submitted) == 3))
        self.assertEqual(
            self.media.submitted,
            [("action", "next"), ("vol", 55), ("seek", 2500)],
        )
        writer.close()


if __name__ == "__main__":
    unittest.main()
