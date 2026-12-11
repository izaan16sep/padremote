from __future__ import annotations

import asyncio
import json
import socket
import ssl
import tempfile
import unittest
from pathlib import Path

from padserver import config, control, protocol, udp_receiver
from padserver.pairing import PairingSession
from padstudio.core.security import generate_self_signed_certificate
from tests.apps_fakes import FakeAppCatalog
from tests.media_fakes import FakeMediaProvider

HOST = "127.0.0.1"
PIN = "123456"
UDP_KEY = bytes(range(config.UDP_KEY_BYTES))


class SecureTransportTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        key_path, cert_path, self.fingerprint = generate_self_signed_certificate(
            Path(self.temp.name)
        )
        self.ssl_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.ssl_context.minimum_version = ssl.TLSVersion.TLSv1_2
        self.ssl_context.load_cert_chain(str(cert_path), str(key_path))

        self.receiver = udp_receiver.UdpReceiver(
            port=0, host=HOST, dry_run=True, protocol_version=config.PROTO_VERSION,
        )
        self.receiver.start()
        await asyncio.to_thread(self.receiver.ready.wait, 2.0)
        self.server = control.ControlServer(
            self.receiver,
            PIN,
            host=HOST,
            tcp_port=0,
            udp_port=self.receiver.bound_port,
            pairing_state=PairingSession(PIN, certificate_fingerprint=self.fingerprint),
            media_provider=FakeMediaProvider(),
            app_catalog=FakeAppCatalog(),
            ssl_context=self.ssl_context,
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

    async def connect_and_pair(self, protocol_version=config.PROTO_VERSION):
        client_context = ssl._create_unverified_context()
        reader, writer = await asyncio.open_connection(
            HOST,
            self.server.bound_port,
            ssl=client_context,
            server_hostname="localhost",
        )
        self.assertIsNotNone(writer.get_extra_info("ssl_object"))
        writer.write(json.dumps({
            "t": "hello",
            "proto": protocol_version,
            "pin": PIN,
            "device": "secure-test",
        }).encode() + b"\n")
        await writer.drain()
        welcome = json.loads(await asyncio.wait_for(reader.readline(), 3.0))
        return reader, writer, welcome

    async def test_welcome_protects_session_udp_key_and_udp_authenticates(self):
        _, writer, welcome = await self.connect_and_pair()
        try:
            self.assertEqual(welcome["t"], "welcome")
            self.assertEqual(welcome["proto"], config.PROTO_VERSION)
            self.assertEqual(len(bytes.fromhex(welcome["udp_key"])), config.UDP_KEY_BYTES)
            session = welcome["session"]
            key = bytes.fromhex(welcome["udp_key"])

            self.udp.send(protocol.pack_move(1, session, 7, -3, key=key))
            self.assertTrue(await self.wait_for(lambda: self.receiver.stats.moves == 1))

            self.udp.send(protocol.pack_move(2, session, 7, -3, key=UDP_KEY))
            self.assertTrue(await self.wait_for(lambda: self.receiver.stats.invalid == 1))
            self.assertEqual(self.receiver.stats.moves, 1)

            self.udp.send(protocol.pack_ping(3, session, 4242, key=key))
            response = await asyncio.to_thread(self.udp.recv, protocol.PACKET_SIZE)
            decoded = protocol.decode(response, key=key, version=config.PROTO_VERSION)
            self.assertEqual(decoded, (protocol.TYPE_PONG, 3, session, 4242, 0))
        finally:
            writer.close()

    async def test_pairing_uri_includes_der_certificate_fingerprint(self):
        response = await self.server.handle_local_request({"t": "pair_open"})
        self.assertIn(f"fp={self.fingerprint}", response["uri"])

    async def test_v1_is_rejected_by_default_secure_server(self):
        _, writer, reply = await self.connect_and_pair(config.LEGACY_PROTO_VERSION)
        try:
            self.assertEqual(reply["t"], "denied")
            self.assertIn("not supported", reply["reason"])
        finally:
            writer.close()

    async def test_default_server_requires_tls_context(self):
        server = control.ControlServer(
            udp=None, host=HOST, tcp_port=0,
        )
        with self.assertRaisesRegex(RuntimeError, "TLS is required"):
            await server.start()
        await server.close()

    async def wait_for(self, predicate, timeout: float = 2.0) -> bool:
        deadline = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < deadline:
            if predicate():
                return True
            await asyncio.sleep(0.01)
        return predicate()


if __name__ == "__main__":
    unittest.main()
