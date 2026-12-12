import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from padserver import control, localipc
from padstudio.ipc import IpcClient
from tests.media_fakes import FakeMediaProvider


class LocalIpcTests(unittest.TestCase):
    def test_token_is_created_and_reused(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "studio.token"
            first = localipc.ensure_token(path)
            second = localipc.ensure_token(path)
            self.assertEqual(first, second)
            self.assertGreaterEqual(len(first), 32)

    def test_loopback_server_requires_token_and_handles_status(self):
        async def exercise() -> None:
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "studio.token"
                ipc = localipc.LocalIpc(
                    lambda request: {"ok": True, "t": "pong"}
                    if request.get("t") == "ping"
                    else {"ok": False},
                    port=0,
                    token_path=path,
                )
                started = await ipc.start()
                self.assertTrue(started)
                try:
                    client = IpcClient(port=ipc.bound_port, token_path=path)
                    result = await asyncio.to_thread(client.request, {"t": "ping"})
                    self.assertEqual(result, {"ok": True, "t": "pong"})

                    reader, writer = await asyncio.open_connection("127.0.0.1", ipc.bound_port)
                    writer.write(json.dumps({"t": "ping", "token": "wrong"}).encode() + b"\n")
                    await writer.drain()
                    denied = json.loads(await reader.readline())
                    self.assertFalse(denied["ok"])
                    writer.close()
                    await writer.wait_closed()
                finally:
                    await ipc.close()

        asyncio.run(exercise())


class LocalControlTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.server = control.ControlServer(
            udp=object(),
            pin="123456",
            host="127.0.0.1",
            media_provider=FakeMediaProvider(),
            lan_ips=["192.168.1.20"],
        )

    async def asyncTearDown(self) -> None:
        await self.server.close()

    async def test_pin_is_returned_only_during_pair_window(self):
        closed = await self.server.handle_local_request({"t": "status"})
        self.assertFalse(closed["pairing_active"])
        self.assertNotIn("pin", closed)

        opened = await self.server.handle_local_request({"t": "pair_open"})
        self.assertEqual(opened["pin"], "123456")
        self.assertIn("host=192.168.1.20", opened["uri"])
        active = await self.server.handle_local_request({"t": "status"})
        self.assertEqual(active["pin"], "123456")

        await self.server.handle_local_request({"t": "pair_close"})
        closed_again = await self.server.handle_local_request({"t": "status"})
        self.assertNotIn("pin", closed_again)

    async def test_island_media_request_uses_existing_media_provider(self):
        result = await self.server.handle_local_request({"t": "now"})
        self.assertEqual(result["title"], "")
        self.assertEqual(result["status"], "stopped")
        self.assertIn("track_id", result)
        self.assertEqual(result["move_packets"], 0)
        self.assertNotIn("art", result)

    async def test_island_snapshot_combines_status_and_track_without_art(self):
        result = await self.server.handle_local_request({"t": "island_snapshot"})
        self.assertIn("phone_connected", result)
        self.assertIn("move_packets", result)
        self.assertIn("track_id", result)
        self.assertNotIn("art", result)

    async def test_local_island_scene_command_is_queued_for_studio(self):
        result = await self.server.handle_local_request({
            "t": "desk", "a": "scene", "id": "night",
        })
        self.assertTrue(result["ok"])
        polled = await self.server.handle_local_request({"t": "studio_poll"})
        self.assertEqual(polled["t"], "desk_command")
        self.assertEqual(polled["a"], "scene")
        self.assertEqual(polled["id"], "night")

    async def test_studio_can_set_explicit_mute_state(self):
        values = []

        def set_mute(value):
            values.append(value)
            return True

        self.server.media_provider.set_mute = set_mute

        result = await self.server.handle_local_request({
            "t": "media", "a": "mute", "v": True,
        })

        self.assertEqual(result, {"ok": True, "t": "media_result"})
        self.assertEqual(values, [True])

    async def test_widget_request_has_expected_shape(self):
        result = await self.server.handle_local_request({"t": "widgets"})
        self.assertEqual(result["t"], "widgets")
        self.assertIn("cpu", result)
        self.assertIn("battery", result)
        self.assertIn("network", result)

    async def test_studio_poll_and_result_complete_phone_command(self):
        class FakeConnection:
            def __init__(self) -> None:
                self.messages = []

            async def send(self, message):
                self.messages.append(message)

        conn = FakeConnection()
        self.server._current = conn
        self.server._studio_last_seen = control.time.monotonic()
        try:
            self.server._queue_desk_command(conn, {
                "a": "tool", "id": "lively", "v": True,
            })

            command = await self.server.handle_local_request({"t": "studio_poll"})
            self.assertEqual(command["t"], "desk_command")
            self.assertEqual(command["a"], "tool")
            self.assertEqual(command["id"], "lively")
            self.assertTrue(command["v"])

            result = await self.server.handle_local_request({
                "t": "studio_result",
                "request_id": command["request_id"],
                "ok": True,
                "msg": "Started Lively",
            })
            self.assertTrue(result["ok"])
            await asyncio.wait_for(
                asyncio.gather(*list(self.server._desk_tasks)),
                timeout=1.0,
            )
            self.assertEqual(conn.messages, [{
                "t": "desk_result",
                "a": "tool",
                "id": "lively",
                "v": True,
                "ok": True,
                "msg": "Started Lively",
            }])
            self.assertFalse(self.server._desk_pending)
        finally:
            self.server._current = None

    async def test_desktop_controls_are_explicitly_unavailable_in_legacy_mode(self):
        class FakeConnection:
            def __init__(self) -> None:
                self.messages = []

            async def send(self, message):
                self.messages.append(message)

        conn = FakeConnection()
        self.server.legacy = True
        await self.server._handle_desk_message(
            conn, {"a": "scene", "id": "night"}
        )
        self.assertEqual(conn.messages, [{
            "t": "desk_unavailable",
            "msg": "Desktop controls require the secure protocol-v2 connection",
        }])

    async def test_desktop_actions_return_plain_unavailable_when_studio_is_closed(self):
        class FakeConnection:
            def __init__(self) -> None:
                self.messages = []

            async def send(self, message):
                self.messages.append(message)

        conn = FakeConnection()
        await self.server._handle_desk_message(
            conn, {"a": "scene", "id": "night"}
        )
        self.assertEqual(conn.messages[0]["t"], "desk_unavailable")
        self.assertEqual(conn.messages[0]["msg"], "padstudio is not running")


if __name__ == "__main__":
    unittest.main()
