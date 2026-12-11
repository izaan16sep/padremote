"""C-13 server side: bg / fg messages, the long background timeout, release_all safety."""

from __future__ import annotations

import asyncio
import json
import socket
import unittest
from unittest import mock

from padserver import config, control, udp_receiver
from tests.apps_fakes import FakeAppCatalog
from tests.media_fakes import FakeMediaProvider

PIN = "123456"
HOST = "127.0.0.1"


class BackgroundTestCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.receiver = udp_receiver.UdpReceiver(port=0, host=HOST, dry_run=True)
        self.receiver.start()
        await asyncio.to_thread(self.receiver.ready.wait, 2.0)
        self.assertTrue(self.receiver.bound_port, "UDP receiver did not bind")

        self.server = control.ControlServer(
            self.receiver,
            PIN,
            host=HOST,
            tcp_port=0,
            udp_port=self.receiver.bound_port,
            media_provider=FakeMediaProvider(),
            app_catalog=FakeAppCatalog(),
            legacy=True,
        )
        self.server.pairing.open_pair_window()
        await self.server.start()
        self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udp.connect((HOST, self.receiver.bound_port))

    async def asyncTearDown(self) -> None:
        self.udp.close()
        await self.server.close()
        self.receiver.stop()
        await asyncio.to_thread(self.receiver.join, 2.0)

    # --- helpers ---
    async def hello(self):
        reader, writer = await asyncio.open_connection(HOST, self.server.bound_port)
        writer.write(
            json.dumps({"t": "hello", "proto": config.LEGACY_PROTO_VERSION, "pin": PIN, "device": "test"}).encode()
            + b"\n"
        )
        await writer.drain()
        line = await asyncio.wait_for(reader.readline(), 3.0)
        self.assertTrue(line, "no welcome")
        return reader, writer, json.loads(line)

    async def wait_for(self, predicate, timeout: float = 3.0) -> bool:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while loop.time() < deadline:
            if predicate():
                return True
            await asyncio.sleep(0.01)
        return predicate()

    async def read_until(self, reader, kind: str, timeout: float = 2.0) -> bool:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while loop.time() < deadline:
            left = max(0.05, deadline - loop.time())
            try:
                line = await asyncio.wait_for(reader.readline(), left)
            except asyncio.TimeoutError:
                return False
            if not line:
                return False
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if message.get("t") == kind:
                return True
        return False

    def fast_timeouts(self) -> None:
        original = (config.HEARTBEAT_S, config.TIMEOUT_S, config.BG_TIMEOUT_S)
        config.HEARTBEAT_S = 0.05
        config.TIMEOUT_S = 0.15
        config.BG_TIMEOUT_S = 5.0
        self.addCleanup(self._restore_timeouts, original)

    @staticmethod
    def _restore_timeouts(original) -> None:
        config.HEARTBEAT_S, config.TIMEOUT_S, config.BG_TIMEOUT_S = original


class ModeTests(BackgroundTestCase):
    async def test_bg_and_fg_change_the_timeout_mode(self):
        reader, writer, _ = await self.hello()
        try:
            writer.write(b'{"t":"bg"}\n')
            await writer.drain()
            self.assertTrue(
                await self.wait_for(
                    lambda: self.server._current is not None and self.server._current.background
                )
            )

            writer.write(b'{"t":"fg"}\n')
            await writer.drain()
            self.assertTrue(
                await self.wait_for(
                    lambda: self.server._current is not None
                    and not self.server._current.background
                )
            )
        finally:
            writer.close()

    async def test_bg_connection_survives_the_foreground_timeout(self):
        self.fast_timeouts()
        reader, writer, _ = await self.hello()
        try:
            writer.write(b'{"t":"bg"}\n')
            await writer.drain()
            self.assertTrue(
                await self.wait_for(
                    lambda: self.server._current is not None and self.server._current.background
                )
            )

            # 0.4 s is far beyond TIMEOUT_S (0.15 s) but well inside BG_TIMEOUT_S (5 s).
            await asyncio.sleep(0.4)
            writer.write(b'{"t":"ping"}\n')
            await writer.drain()
            self.assertTrue(await self.read_until(reader, "pong"))
            self.assertIsNotNone(self.server._current)
        finally:
            writer.close()

    async def test_fg_still_uses_the_foreground_timeout(self):
        self.fast_timeouts()
        reader, writer, _ = await self.hello()
        try:
            writer.write(b'{"t":"fg"}\n')
            await writer.drain()
            # The server closes the silent connection; any pings it sent first are read.
            await asyncio.wait_for(reader.read(), 3.0)
            self.assertTrue(await self.wait_for(lambda: self.server._current is None))
        finally:
            writer.close()


class ReleaseAllTests(BackgroundTestCase):
    async def test_real_disconnect_releases_buttons(self):
        with mock.patch.object(control.inject, "release_all") as release:
            reader, writer, _ = await self.hello()
            writer.close()
            self.assertTrue(await self.wait_for(lambda: self.server._current is None))
            release.assert_called()

    async def test_timeout_releases_buttons(self):
        self.fast_timeouts()
        with mock.patch.object(control.inject, "release_all") as release:
            reader, writer, _ = await self.hello()
            try:
                await asyncio.wait_for(reader.read(), 3.0)
                self.assertTrue(await self.wait_for(lambda: self.server._current is None))
                release.assert_called()
            finally:
                writer.close()


class ButtonMessageTests(BackgroundTestCase):
    """M4: the phone's `btn` line reaches inject.button with the right state."""

    async def test_btn_down_and_up_are_injected_in_order(self):
        with mock.patch.object(control.inject, "button", return_value=True) as button:
            reader, writer, _ = await self.hello()
            try:
                writer.write(b'{"t":"btn","b":"l","s":"down"}\n')
                await writer.drain()
                writer.write(b'{"t":"btn","b":"l","s":"up"}\n')
                await writer.drain()
                self.assertTrue(
                    await self.wait_for(lambda: button.call_count == 2)
                )
                self.assertEqual(
                    [mock.call("l", True), mock.call("l", False)],
                    button.call_args_list,
                )
            finally:
                writer.close()

    async def test_unknown_button_is_passed_through_and_ignored_by_inject(self):
        with mock.patch.object(control.inject, "button", return_value=False) as button:
            reader, writer, _ = await self.hello()
            try:
                writer.write(b'{"t":"btn","b":"x","s":"down"}\n')
                await writer.drain()
                self.assertTrue(await self.wait_for(lambda: button.call_count == 1))
                self.assertEqual(mock.call("x", True), button.call_args)
            finally:
                writer.close()


if __name__ == "__main__":
    unittest.main()
