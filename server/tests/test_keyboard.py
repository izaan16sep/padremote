"""M5 control channel: the `key` and `text` lines reach inject, and text is never logged."""

from __future__ import annotations

import asyncio
import json
import logging
import socket
import unittest
from unittest import mock

from padserver import config, control, udp_receiver
from tests.apps_fakes import FakeAppCatalog
from tests.media_fakes import FakeMediaProvider

PIN = "123456"
HOST = "127.0.0.1"


class KeyboardMessageTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.receiver = udp_receiver.UdpReceiver(port=0, host=HOST, dry_run=True)
        self.receiver.start()
        await asyncio.to_thread(self.receiver.ready.wait, 2.0)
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

    async def asyncTearDown(self) -> None:
        await self.server.close()
        self.receiver.stop()
        await asyncio.to_thread(self.receiver.join, 2.0)

    async def hello(self):
        reader, writer = await asyncio.open_connection(HOST, self.server.bound_port)
        writer.write(
            json.dumps(
                {"t": "hello", "proto": config.LEGACY_PROTO_VERSION, "pin": PIN, "device": "test"}
            ).encode()
            + b"\n"
        )
        await writer.drain()
        line = await asyncio.wait_for(reader.readline(), 3.0)
        self.assertTrue(line, "no welcome")
        return reader, writer

    async def send(self, writer, payload: dict) -> None:
        writer.write(json.dumps(payload).encode() + b"\n")
        await writer.drain()

    async def wait_for(self, predicate, timeout: float = 3.0) -> bool:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while loop.time() < deadline:
            if predicate():
                return True
            await asyncio.sleep(0.01)
        return predicate()

    async def test_tap_with_modifiers_reaches_key_tap(self):
        with mock.patch.object(control.inject, "key_tap", return_value=True) as tap:
            reader, writer = await self.hello()
            try:
                await self.send(writer, {"t": "key", "k": "c", "s": "tap", "mods": ["ctrl"]})
                self.assertTrue(await self.wait_for(lambda: tap.call_count == 1))
                self.assertEqual(mock.call("c", ["ctrl"]), tap.call_args)
            finally:
                writer.close()

    async def test_down_and_up_reach_key(self):
        with mock.patch.object(control.inject, "key", return_value=True) as key:
            reader, writer = await self.hello()
            try:
                await self.send(writer, {"t": "key", "k": "shift", "s": "down"})
                await self.send(writer, {"t": "key", "k": "shift", "s": "up"})
                self.assertTrue(await self.wait_for(lambda: key.call_count == 2))
                self.assertEqual(
                    [mock.call("shift", True), mock.call("shift", False)],
                    key.call_args_list,
                )
            finally:
                writer.close()

    async def test_text_reaches_inject_text(self):
        with mock.patch.object(control.inject, "text", return_value=True) as text:
            reader, writer = await self.hello()
            try:
                await self.send(writer, {"t": "text", "s": "\u0645\u0631\u062d\u0628\u0627"})
                self.assertTrue(await self.wait_for(lambda: text.call_count == 1))
                self.assertEqual(mock.call("\u0645\u0631\u062d\u0628\u0627"), text.call_args)
            finally:
                writer.close()

    async def test_typed_text_is_never_logged(self):
        secret = "correct-horse-battery"
        with mock.patch.object(control.inject, "text", return_value=True), \
                self.assertLogs(level=logging.DEBUG) as captured:
            reader, writer = await self.hello()
            try:
                await self.send(writer, {"t": "text", "s": secret})
                writer.write(b'{"t":"key","k":"enter","s":"tap","mods":[]}\n')
                await writer.drain()
                await asyncio.sleep(0.1)
            finally:
                writer.close()

        self.assertNotIn(secret, "\n".join(captured.output))

    async def test_a_bad_key_line_is_ignored(self):
        with mock.patch.object(control.inject, "key_tap") as tap, \
                mock.patch.object(control.inject, "key") as key:
            reader, writer = await self.hello()
            try:
                await self.send(writer, {"t": "key", "s": "tap"})
                await self.send(writer, {"t": "key", "k": 12, "s": "down"})
                await asyncio.sleep(0.1)
                tap.assert_not_called()
                key.assert_not_called()
            finally:
                writer.close()


class HandleKeyTests(unittest.TestCase):
    """The pure message handler, without a socket."""

    def test_invalid_states_do_nothing(self):
        with mock.patch.object(control.inject, "key") as key, \
                mock.patch.object(control.inject, "key_tap") as tap:
            control.handle_key({"k": "enter", "s": "hold"})
            control.handle_key({"k": "enter"})
            control.handle_key({"k": "", "s": "tap"})
        key.assert_not_called()
        tap.assert_not_called()

    def test_mods_must_be_a_list_of_strings(self):
        with mock.patch.object(control.inject, "key_tap") as tap:
            control.handle_key({"k": "v", "s": "tap", "mods": "ctrl"})
            control.handle_key({"k": "v", "s": "tap", "mods": ["ctrl", 7]})
        self.assertEqual(
            [mock.call("v", []), mock.call("v", ["ctrl"])],
            tap.call_args_list,
        )


if __name__ == "__main__":
    unittest.main()
