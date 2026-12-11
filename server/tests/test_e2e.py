"""End-to-end M1 test: real TCP handshake, real UDP packets, injection stubbed out.

Nothing here touches the physical cursor: the receiver runs with dry_run=True.
"""

from __future__ import annotations

import asyncio
import json
import socket
import unittest

from padserver import config, control, protocol, udp_receiver
from tests.apps_fakes import FakeAppCatalog
from tests.media_fakes import FakeMediaProvider

PIN = "123456"
HOST = "127.0.0.1"


class ServerTestCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.receiver = udp_receiver.UdpReceiver(
            port=0, host=HOST, dry_run=True,
            protocol_version=config.LEGACY_PROTO_VERSION,
        )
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
    async def hello(self, pin: str = PIN, proto: int = config.LEGACY_PROTO_VERSION):
        reader, writer = await asyncio.open_connection(HOST, self.server.bound_port)
        writer.write(
            json.dumps({"t": "hello", "proto": proto, "pin": pin, "device": "test"}).encode()
            + b"\n"
        )
        await writer.drain()
        line = await asyncio.wait_for(reader.readline(), 3.0)
        return reader, writer, json.loads(line) if line else None

    async def wait_for(self, predicate, timeout: float = 3.0) -> bool:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while loop.time() < deadline:
            if predicate():
                return True
            await asyncio.sleep(0.01)
        return predicate()

    async def next_message(self, reader, kind: str) -> dict:
        while True:
            line = await asyncio.wait_for(reader.readline(), 3.0)
            message = json.loads(line)
            if message.get("t") == kind:
                return message


class HandshakeTests(ServerTestCase):
    async def test_welcome_carries_session_and_ports(self):
        reader, writer, reply = await self.hello()
        try:
            self.assertEqual(reply["t"], "welcome")
            self.assertTrue(1 <= reply["session"] <= config.SESSION_MAX)
            self.assertEqual(reply["pc"], config.PC_NAME)
            self.assertEqual(reply["udp_port"], self.receiver.bound_port)
            app_list = json.loads(await asyncio.wait_for(reader.readline(), 3.0))
            self.assertEqual(app_list, {"t": "apps", "apps": []})
        finally:
            writer.close()

    async def test_wrong_pin_is_denied(self):
        reader, writer, reply = await self.hello(pin="000000" if PIN != "000000" else "111111")
        try:
            self.assertEqual(reply["t"], "denied")
            self.assertEqual(self.receiver.filters.session, None)
        finally:
            writer.close()

    async def test_wrong_protocol_version_is_denied(self):
        reader, writer, reply = await self.hello(proto=config.PROTO_VERSION + 1)
        try:
            self.assertEqual(reply["t"], "denied")
        finally:
            writer.close()

    async def test_ping_gets_pong(self):
        reader, writer, reply = await self.hello()
        session = reply["session"]
        try:
            writer.write(b'{"t":"ping"}\n')
            await writer.drain()
            pong = await self.next_message(reader, "pong")
            self.assertEqual(pong["t"], "pong")
        finally:
            writer.close()

    async def test_silent_client_is_dropped(self):
        original = config.HELLO_TIMEOUT_S
        config.HELLO_TIMEOUT_S = 0.2
        writer = None
        try:
            reader, writer = await asyncio.open_connection(HOST, self.server.bound_port)
            self.assertEqual(await asyncio.wait_for(reader.read(), 3.0), b"")
        finally:
            config.HELLO_TIMEOUT_S = original
            if writer is not None:
                writer.close()


class PointerTests(ServerTestCase):
    async def test_move_packets_reach_the_injector(self):
        reader, writer, reply = await self.hello()
        session = reply["session"]
        try:
            for seq in range(1, 6):
                self.udp.send(protocol.pack_move(
                    seq, session, 4, -3, version=config.LEGACY_PROTO_VERSION
                ))
            self.assertTrue(await self.wait_for(lambda: self.receiver.stats.moves == 5))
            self.assertTrue(await self.wait_for(lambda: self.receiver.stats.send_calls >= 1))
            self.assertEqual(self.receiver.stats.rejected, 0)
        finally:
            writer.close()

    async def test_packets_with_the_wrong_session_are_dropped(self):
        reader, writer, reply = await self.hello()
        try:
            for seq in range(1, 4):
                self.udp.send(protocol.pack_move(
                    seq, reply["session"] ^ 0xFFFF, 10, 10,
                    version=config.LEGACY_PROTO_VERSION,
                ))
            self.assertTrue(await self.wait_for(lambda: self.receiver.stats.rejected == 3))
            self.assertEqual(self.receiver.stats.moves, 0)
            self.assertEqual(self.receiver.stats.send_calls, 0)
        finally:
            writer.close()

    async def test_stale_sequence_numbers_are_counted_not_injected(self):
        reader, writer, reply = await self.hello()
        session = reply["session"]
        try:
            self.udp.send(protocol.pack_move(
                50, session, 5, 5, version=config.LEGACY_PROTO_VERSION
            ))
            self.assertTrue(await self.wait_for(lambda: self.receiver.stats.moves == 1))
            self.udp.send(protocol.pack_move(
                49, session, 5, 5, version=config.LEGACY_PROTO_VERSION
            ))
            self.assertTrue(await self.wait_for(lambda: self.receiver.stats.stale == 1))
            self.assertEqual(self.receiver.stats.moves, 1)
        finally:
            writer.close()

    async def test_scroll_packets_are_separated_from_moves(self):
        reader, writer, reply = await self.hello()
        session = reply["session"]
        try:
            self.udp.send(protocol.pack_scroll(
                1, session, 120, -120, version=config.LEGACY_PROTO_VERSION
            ))
            self.assertTrue(await self.wait_for(lambda: self.receiver.stats.scrolls == 1))
            self.assertEqual(self.receiver.stats.moves, 0)
        finally:
            writer.close()

    async def test_disconnect_closes_udp_admission(self):
        reader, writer, reply = await self.hello()
        writer.close()
        self.assertTrue(await self.wait_for(lambda: self.receiver.filters.session is None))
        self.udp.send(protocol.pack_move(
            1, reply["session"], 5, 5, version=config.LEGACY_PROTO_VERSION
        ))
        self.assertTrue(await self.wait_for(lambda: self.receiver.stats.rejected == 1))

    async def test_second_phone_replaces_the_first(self):
        reader1, writer1, reply1 = await self.hello()
        self.server.pairing.open_pair_window()
        reader2, writer2, reply2 = await self.hello(pin=self.server.pairing.pin)
        try:
            self.assertNotEqual(reply1["session"], reply2["session"])
            await asyncio.wait_for(reader1.read(), 3.0)
            self.assertTrue(reader1.at_eof())
            self.assertEqual(self.receiver.filters.session, reply2["session"])
            self.udp.send(protocol.pack_move(
                1, reply1["session"], 5, 5, version=config.LEGACY_PROTO_VERSION
            ))
            self.assertTrue(await self.wait_for(lambda: self.receiver.stats.rejected == 1))
        finally:
            writer1.close()
            writer2.close()


class PingTests(ServerTestCase):
    """M2: the phone measures RTT with UDP PING/PONG after the TCP welcome."""

    async def test_udp_ping_echoes_the_phone_clock(self):
        reader, writer, reply = await self.hello()
        session = reply["session"]
        try:
            self.udp.settimeout(1.0)
            self.udp.send(protocol.pack_ping(
                1, session, 4242, version=config.LEGACY_PROTO_VERSION
            ))
            data = await asyncio.to_thread(self.udp.recv, protocol.LEGACY_PACKET_SIZE)

            vtype, seq, echo_session, t, _ = protocol.decode(
                data, version=config.LEGACY_PROTO_VERSION
            )
            self.assertEqual(vtype, protocol.TYPE_PONG)
            self.assertEqual(seq, 1)
            self.assertEqual(echo_session, session)
            self.assertEqual(t, 4242)
        finally:
            writer.close()

    async def test_udp_ping_round_trip_is_fast_on_localhost(self):
        reader, writer, reply = await self.hello()
        session = reply["session"]
        try:
            self.udp.settimeout(1.0)
            loop = asyncio.get_running_loop()
            start = loop.time()
            self.udp.send(protocol.pack_ping(
                1, session, 1, version=config.LEGACY_PROTO_VERSION
            ))
            await asyncio.to_thread(self.udp.recv, protocol.LEGACY_PACKET_SIZE)
            rtt_ms = (loop.time() - start) * 1000.0

            # Section 11 asks for a median under 8 ms on Wi-Fi; localhost must be far below.
            self.assertLess(rtt_ms, 100.0)
        finally:
            writer.close()

    async def test_pings_are_counted(self):
        reader, writer, reply = await self.hello()
        session = reply["session"]
        try:
            for seq in range(1, 4):
                self.udp.send(protocol.pack_ping(
                    seq, session, seq, version=config.LEGACY_PROTO_VERSION
                ))
            self.assertTrue(await self.wait_for(lambda: self.receiver.stats.pings == 3))
        finally:
            writer.close()

    async def test_udp_ping_with_the_wrong_session_gets_no_pong(self):
        reader, writer, reply = await self.hello()
        try:
            self.udp.settimeout(0.3)
            self.udp.send(protocol.pack_ping(
                1, reply["session"] ^ 0xFFFF, 7, version=config.LEGACY_PROTO_VERSION
            ))
            self.assertTrue(await self.wait_for(lambda: self.receiver.stats.rejected == 1))
            with self.assertRaises(OSError):
                await asyncio.to_thread(self.udp.recv, protocol.PACKET_SIZE)
            self.assertEqual(self.receiver.stats.pings, 0)
        finally:
            writer.close()

    async def test_udp_ping_needs_a_hello_first(self):
        self.udp.settimeout(0.3)
        self.udp.send(protocol.pack_ping(
            1, 1, 7, version=config.LEGACY_PROTO_VERSION
        ))
        self.assertTrue(await self.wait_for(lambda: self.receiver.stats.rejected == 1))
        with self.assertRaises(OSError):
            await asyncio.to_thread(self.udp.recv, protocol.PACKET_SIZE)


if __name__ == "__main__":
    unittest.main()
