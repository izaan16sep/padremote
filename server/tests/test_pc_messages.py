"""M6 control channel: `sub` starts and stops stats, `power` reaches power.perform."""

from __future__ import annotations

import asyncio
import json
import unittest
from unittest import mock

from padserver import config, control, udp_receiver
from tests.apps_fakes import FakeAppCatalog
from tests.media_fakes import FakeMediaProvider

PIN = "123456"
HOST = "127.0.0.1"


class FakeStats:
    def __init__(self) -> None:
        self.calls = 0
        self.closed = False

    def sample(self) -> dict:
        self.calls += 1
        return {"t": "stats", "cpu": 10 + self.calls, "gpu": None, "ram": 40}

    def close(self) -> None:
        self.closed = True


class PcMessageTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.stats = FakeStats()
        patcher = mock.patch.object(config, "STATS_INTERVAL_S", 0.05)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.receiver = udp_receiver.UdpReceiver(port=0, host=HOST, dry_run=True)
        self.receiver.start()
        await asyncio.to_thread(self.receiver.ready.wait, 2.0)
        self.server = control.ControlServer(
            self.receiver, PIN, host=HOST, tcp_port=0,
            udp_port=self.receiver.bound_port, stats=self.stats,
            media_provider=FakeMediaProvider(),
            app_catalog=FakeAppCatalog(),
            legacy=True,
        )
        self.server.pairing.open_pair_window()
        await self.server.start()

    async def asyncTearDown(self) -> None:
        await self.server.close()
        self.receiver.stop()
        await asyncio.to_thread(self.receiver.join, 2.0)

    async def hello(self):
        reader, writer = await asyncio.open_connection(HOST, self.server.bound_port)
        await self.send(writer, {"t": "hello", "proto": config.LEGACY_PROTO_VERSION, "pin": PIN, "device": "t"})
        self.assertTrue(await asyncio.wait_for(reader.readline(), 3.0))
        return reader, writer

    async def send(self, writer, payload: dict) -> None:
        writer.write(json.dumps(payload).encode() + b"\n")
        await writer.drain()

    async def next_stats(self, reader):
        while True:
            line = await asyncio.wait_for(reader.readline(), 3.0)
            message = json.loads(line)
            if message.get("t") == "stats":
                return message

    async def next_message(self, reader, kind):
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

    async def test_no_stats_until_the_phone_subscribes(self):
        reader, writer = await self.hello()
        await asyncio.sleep(0.3)
        self.assertEqual(self.stats.calls, 0)
        writer.close()

    async def test_subscribe_streams_stats_and_unsubscribe_stops_them(self):
        reader, writer = await self.hello()
        await self.send(writer, {"t": "sub", "stats": True})
        first = await self.next_stats(reader)
        second = await self.next_stats(reader)
        self.assertEqual(set(first), {"t", "cpu", "gpu", "ram"})
        self.assertGreater(second["cpu"], first["cpu"])

        await self.send(writer, {"t": "sub", "stats": False})
        await asyncio.sleep(0.2)
        settled = self.stats.calls
        await asyncio.sleep(0.3)
        self.assertEqual(self.stats.calls, settled)
        writer.close()

    async def test_a_second_subscribe_does_not_start_a_second_stream(self):
        reader, writer = await self.hello()
        await self.send(writer, {"t": "sub", "stats": True})
        await self.send(writer, {"t": "sub", "stats": True})
        await asyncio.sleep(0.5)
        # One stream at 0.05 s: about 10 samples, far fewer than two streams would give.
        self.assertLess(self.stats.calls, 16)
        writer.close()

    async def test_stats_stop_when_the_phone_disconnects(self):
        reader, writer = await self.hello()
        await self.send(writer, {"t": "sub", "stats": True})
        await self.next_stats(reader)
        writer.close()
        await asyncio.sleep(0.3)
        settled = self.stats.calls
        await asyncio.sleep(0.3)
        self.assertEqual(self.stats.calls, settled)

    async def test_power_message_reaches_perform_with_dry_run_flag(self):
        reader, writer = await self.hello()
        with mock.patch.object(control.power, "perform") as perform:
            await self.send(writer, {"t": "power", "a": "lock"})
            self.assertTrue(await self.wait_for(lambda: perform.called))
        perform.assert_called_once_with("lock", False)
        writer.close()

    async def test_a_bad_power_line_never_crashes_the_session(self):
        reader, writer = await self.hello()
        with mock.patch.object(control.power, "_run") as run, \
                mock.patch.object(control.power, "_lock_workstation") as lock:
            for bad in ({"t": "power"}, {"t": "power", "a": 7}, {"t": "power", "a": "rm -rf"}):
                await self.send(writer, bad)
            await asyncio.sleep(0.2)
        run.assert_not_called()
        lock.assert_not_called()
        await self.send(writer, {"t": "ping"})
        self.assertEqual((await self.next_message(reader, "pong"))["t"], "pong")
        writer.close()


class DryRunPowerTests(unittest.IsolatedAsyncioTestCase):
    async def test_dry_run_server_passes_the_flag_on(self):
        receiver = udp_receiver.UdpReceiver(port=0, host=HOST, dry_run=True)
        server = control.ControlServer(
            receiver,
            PIN,
            dry_run=True,
            stats=FakeStats(),
            media_provider=FakeMediaProvider(),
            app_catalog=FakeAppCatalog(),
        )
        with mock.patch.object(control.power, "perform") as perform:
            server._start_power("shutdown")
            await asyncio.sleep(0.1)
        perform.assert_called_once_with("shutdown", True)


if __name__ == "__main__":
    unittest.main()
