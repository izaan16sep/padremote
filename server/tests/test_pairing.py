"""M7 pairing: token issue, hash storage, wrong/revoked tokens, restart, PIN fallback."""

from __future__ import annotations

import asyncio
import json
import socket
import tempfile
import unittest
import urllib.parse
from pathlib import Path

from padserver import config, control, pairing, udp_receiver
from tests.apps_fakes import FakeAppCatalog
from tests.media_fakes import FakeMediaProvider

PIN = "123456"
HOST = "127.0.0.1"


class TokenStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.path = Path(self._temp.name) / "tokens.json"

    def test_issue_returns_a_random_32_byte_hex_token(self):
        store = pairing.TokenStore(self.path)
        token = store.issue("Pixel")
        self.assertEqual(len(token), config.TOKEN_BYTES * 2)
        self.assertTrue(all(ch in "0123456789abcdef" for ch in token))
        self.assertNotEqual(token, store.issue("Pixel"))

    def test_only_a_salted_hash_is_written_to_disk(self):
        store = pairing.TokenStore(self.path)
        token = store.issue("Pixel")
        raw = self.path.read_text(encoding="utf-8")
        self.assertNotIn(token, raw)

        data = json.loads(raw)
        entry = data["tokens"][0]
        self.assertEqual(entry["name"], "Pixel")
        self.assertNotIn("token", entry)
        self.assertEqual(len(entry["salt"]), config.TOKEN_SALT_BYTES * 2)
        self.assertEqual(len(entry["hash"]), 64)
        self.assertEqual(store.verify(token), "Pixel")

    def test_unknown_or_empty_tokens_are_refused(self):
        store = pairing.TokenStore(self.path)
        store.issue("Pixel")
        self.assertIsNone(store.verify("nope"))
        self.assertIsNone(store.verify(""))
        self.assertIsNone(store.verify(None))
        self.assertIsNone(store.verify(1234))

    def test_a_token_still_works_after_a_restart(self):
        first = pairing.TokenStore(self.path)
        token = first.issue("Pixel")
        second = pairing.TokenStore(self.path)
        self.assertEqual(second.count(), 1)
        self.assertEqual(second.verify(token), "Pixel")

    def test_forget_all_revokes_every_token(self):
        store = pairing.TokenStore(self.path)
        token = store.issue("Pixel")
        self.assertEqual(store.forget_all(), 1)
        self.assertEqual(store.count(), 0)
        self.assertIsNone(store.verify(token))
        self.assertEqual(pairing.TokenStore(self.path).count(), 0)

    def test_pairing_again_after_forget_works(self):
        store = pairing.TokenStore(self.path)
        store.issue("Pixel")
        store.forget_all()
        fresh = store.issue("Pixel")
        self.assertEqual(store.verify(fresh), "Pixel")

    def test_a_corrupt_file_is_ignored_not_fatal(self):
        self.path.write_text("{not json", encoding="utf-8")
        store = pairing.TokenStore(self.path)
        self.assertEqual(store.count(), 0)
        self.assertEqual(len(store.issue("Pixel")), 64)

    def test_pin_fallback_still_issues_a_token(self):
        session = pairing.PairingSession(PIN, pairing.TokenStore(self.path))
        session.open_pair_window()
        self.assertTrue(session.check_pin(PIN))
        self.assertFalse(session.check_pin("000000"))
        token = session.issue_token("Pixel")
        self.assertEqual(session.verify_token(token), "Pixel")

    def test_pin_is_rejected_when_pair_window_is_closed(self):
        session = pairing.PairingSession(PIN, pairing.TokenStore(self.path))
        self.assertFalse(session.check_pin(PIN))
        session.open_pair_window()
        self.assertTrue(session.check_pin(PIN))
        session.close_pair_window()
        self.assertFalse(session.check_pin(PIN))

    def test_five_wrong_pins_lock_pairing(self):
        session = pairing.PairingSession(PIN, pairing.TokenStore(self.path))
        session.open_pair_window()
        for _ in range(config.PIN_MAX_TRIES):
            self.assertFalse(session.check_pin("000000"))
        self.assertFalse(session.check_pin(PIN))

    def test_pairing_uri_carries_host_port_pin_and_name(self):
        info = pairing.PairingInfo("192.168.43.5", 48650, PIN, "My PC")
        parsed = urllib.parse.urlparse(info.uri())
        self.assertEqual(parsed.scheme, config.PAIR_SCHEME)
        self.assertEqual(parsed.netloc, "pair")
        query = urllib.parse.parse_qs(parsed.query)
        self.assertEqual(query["host"], ["192.168.43.5"])
        self.assertEqual(query["port"], ["48650"])
        self.assertEqual(query["pin"], [PIN])
        self.assertEqual(query["name"], ["My PC"])


class PairingHandshakeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.path = Path(self._temp.name) / "tokens.json"
        self.tokens = pairing.TokenStore(self.path)
        self.session = pairing.PairingSession(PIN, self.tokens)
        self.session.open_pair_window()
        await self._start_server()

    async def _start_server(self) -> None:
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
            pairing_state=self.session,
            media_provider=FakeMediaProvider(),
            app_catalog=FakeAppCatalog(),
            legacy=True,
        )
        await self.server.start()

    async def _stop_server(self) -> None:
        await self.server.close()
        self.receiver.stop()
        await asyncio.to_thread(self.receiver.join, 2.0)

    async def asyncTearDown(self) -> None:
        await self._stop_server()

    async def hello(self, **extra):
        payload = {
            "t": "hello",
            "proto": config.LEGACY_PROTO_VERSION,
            "device": "test phone",
        }
        payload.update(extra)
        reader, writer = await asyncio.open_connection(HOST, self.server.bound_port)
        writer.write(json.dumps(payload).encode() + b"\n")
        await writer.drain()
        line = await asyncio.wait_for(reader.readline(), 3.0)
        return writer, (json.loads(line) if line else None)

    async def test_pin_pairing_welcome_carries_a_token(self):
        writer, reply = await self.hello(pin=PIN)
        try:
            self.assertEqual(reply["t"], "welcome")
            token = reply["token"]
            self.assertEqual(len(token), config.TOKEN_BYTES * 2)
            self.assertEqual(self.tokens.count(), 1)
            self.assertEqual(self.tokens.verify(token), "test phone")
        finally:
            writer.close()

    async def test_token_hello_does_not_issue_another_token(self):
        writer, first = await self.hello(pin=PIN)
        token = first["token"]
        writer.close()
        writer2, second = await self.hello(token=token)
        try:
            self.assertEqual(second["t"], "welcome")
            self.assertNotIn("token", second)
            self.assertEqual(self.tokens.count(), 1)
        finally:
            writer2.close()

    async def test_wrong_token_is_denied_with_a_clear_reason(self):
        writer, reply = await self.hello(token="0" * 64)
        try:
            self.assertEqual(reply["t"], "denied")
            self.assertIn("pair", reply["reason"].lower())
        finally:
            writer.close()

    async def test_revoked_token_is_denied_and_the_pin_still_pairs(self):
        writer, first = await self.hello(pin=PIN)
        token = first["token"]
        writer.close()
        self.tokens.forget_all()

        writer2, denied = await self.hello(token=token)
        try:
            self.assertEqual(denied["t"], "denied")
        finally:
            writer2.close()

        self.session.open_pair_window()
        writer3, again = await self.hello(pin=self.session.pin)
        try:
            self.assertEqual(again["t"], "welcome")
            self.assertEqual(len(again["token"]), config.TOKEN_BYTES * 2)
        finally:
            writer3.close()

    async def test_wrong_pin_issues_no_token(self):
        writer, reply = await self.hello(pin="000000" if PIN != "000000" else "111111")
        try:
            self.assertEqual(reply["t"], "denied")
            self.assertEqual(self.tokens.count(), 0)
        finally:
            writer.close()

    async def test_a_token_works_after_the_server_restarts(self):
        writer, first = await self.hello(pin=PIN)
        token = first["token"]
        writer.close()
        await self._stop_server()

        # A fresh server process: a new TokenStore reads the same tokens.json.
        self.tokens = pairing.TokenStore(self.path)
        self.session = pairing.PairingSession(pairing.new_pin(), self.tokens)
        await self._start_server()

        writer2, reply = await self.hello(token=token)
        try:
            self.assertEqual(reply["t"], "welcome")
        finally:
            writer2.close()

    async def test_forget_all_drops_the_live_session_too(self):
        reader, writer = await asyncio.open_connection(HOST, self.server.bound_port)
        writer.write(
            json.dumps(
                {"t": "hello", "proto": config.LEGACY_PROTO_VERSION, "pin": PIN, "device": "x"}
            ).encode()
            + b"\n"
        )
        await writer.drain()
        welcome = json.loads(await asyncio.wait_for(reader.readline(), 3.0))
        self.assertEqual(welcome["t"], "welcome")
        self.assertIsNotNone(self.server._current)

        # The tray's "Forget all phones" runs off the event loop thread.
        await asyncio.to_thread(self.server.drop_current_threadsafe)
        await asyncio.wait_for(reader.read(), 3.0)
        self.assertTrue(reader.at_eof())
        self.assertIsNone(self.server._current)
        writer.close()

    async def test_pin_hello_needs_a_hello_message(self):
        reader, writer = await asyncio.open_connection(HOST, self.server.bound_port)
        writer.write(b'{"t":"ping"}\n')
        await writer.drain()
        line = await asyncio.wait_for(reader.readline(), 3.0)
        try:
            self.assertEqual(json.loads(line)["t"], "denied")
        finally:
            writer.close()


class FakeHostPolicyTests(unittest.TestCase):
    def test_private_lan_policy_is_unchanged(self):
        self.assertTrue(control.is_lan_peer("192.168.1.2"))
        self.assertFalse(control.is_lan_peer("8.8.8.8"))


if __name__ == "__main__":
    unittest.main()
