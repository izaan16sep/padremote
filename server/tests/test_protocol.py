"""Packet encode/decode against the shared vectors (Rule 11)."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from padserver import protocol

VECTORS = json.loads((Path(__file__).with_name("vectors.json")).read_text(encoding="utf-8"))

MOVE, SCROLL, PING, PONG = 1, 2, 3, 4
LEGACY = 1
UDP_KEY = bytes(range(32))


def _pack(case: dict) -> bytes:
    if case["type"] == MOVE:
        return protocol.pack_move(
            case["seq"], case["session"], case["dx"], case["dy"], version=LEGACY
        )
    if case["type"] == SCROLL:
        return protocol.pack_scroll(
            case["seq"], case["session"], case["dx"], case["dy"], version=LEGACY
        )
    if case["type"] == PING:
        return protocol.pack_ping(case["seq"], case["session"], case["t"], version=LEGACY)
    return protocol.pack_pong(case["seq"], case["session"], case["t"], version=LEGACY)


class VectorTests(unittest.TestCase):
    def test_every_case_is_a_full_packet(self):
        for case in VECTORS["cases"]:
            with self.subTest(case=case["name"]):
                self.assertEqual(
                    len(bytes.fromhex(case["hex"])), protocol.LEGACY_PACKET_SIZE
                )

    def test_decodes_shared_vectors(self):
        for case in VECTORS["cases"]:
            with self.subTest(case=case["name"]):
                decoded = protocol.decode(bytes.fromhex(case["hex"]), version=LEGACY)
                self.assertIsNotNone(decoded)
                vtype, seq, session, a, b = decoded
                self.assertEqual(vtype, case["type"])
                self.assertEqual(seq, case["seq"])
                self.assertEqual(session, case["session"])
                if case["type"] in (MOVE, SCROLL):
                    self.assertEqual((a, b), (case["dx"], case["dy"]))
                else:
                    self.assertEqual(a, case["t"])

    def test_encodes_shared_vectors(self):
        for case in VECTORS["cases"]:
            with self.subTest(case=case["name"]):
                self.assertEqual(_pack(case).hex(), case["hex"])

    def test_encode_into_reused_buffer(self):
        case = next(c for c in VECTORS["cases"] if c["name"] == "move")
        buffer = bytearray(protocol.LEGACY_PACKET_SIZE)
        protocol.encode_move_into(
            buffer, case["seq"], case["session"], case["dx"], case["dy"], version=LEGACY
        )
        self.assertEqual(bytes(buffer).hex(), case["hex"])

        scroll = next(c for c in VECTORS["cases"] if c["name"] == "scroll")
        protocol.encode_scroll_into(
            buffer, scroll["seq"], scroll["session"], scroll["dx"], scroll["dy"],
            version=LEGACY,
        )
        self.assertEqual(bytes(buffer).hex(), scroll["hex"])

    def test_header_is_little_endian(self):
        packet = protocol.pack_move(0x0201, 0x04030201, 1, 2, version=LEGACY)
        self.assertEqual(packet[:8], bytes([1, 1, 0x01, 0x02, 0x01, 0x02, 0x03, 0x04]))


class DecodeRejectsTests(unittest.TestCase):
    def test_wrong_lengths(self):
        self.assertIsNone(protocol.decode(b"", version=LEGACY))
        self.assertIsNone(protocol.decode(b"\x01", version=LEGACY))
        self.assertIsNone(protocol.decode(bytes(11), version=LEGACY))
        self.assertIsNone(protocol.decode(bytes(13), version=LEGACY))

    def test_wrong_version(self):
        packet = bytearray(protocol.pack_move(1, 1, 5, 5, version=LEGACY))
        packet[0] = 2
        self.assertIsNone(protocol.decode(bytes(packet), version=LEGACY))

    def test_legacy_decode_requires_explicit_version(self):
        packet = protocol.pack_move(1, 1, 5, 5, version=LEGACY)
        self.assertIsNone(protocol.decode(packet))
        self.assertIsNotNone(protocol.decode(packet, version=LEGACY))

    def test_unknown_type(self):
        packet = bytearray(protocol.pack_move(1, 1, 5, 5, version=LEGACY))
        packet[1] = 0x7F
        self.assertIsNone(protocol.decode(bytes(packet), version=LEGACY))

    def test_clamps_out_of_range_deltas(self):
        packet = protocol.pack_move(1, 1, 40000, -40000, version=LEGACY)
        self.assertEqual(protocol.decode(packet, version=LEGACY)[3:], (32767, -32768))

    def test_v2_requires_a_valid_session_hmac(self):
        packet = protocol.pack_move(1, 7, 5, -5, key=UDP_KEY)
        self.assertEqual(len(packet), protocol.PACKET_SIZE)
        self.assertEqual(packet.hex(), "02010100070000000500fbfff1a8af1c")
        self.assertEqual(protocol.decode(packet, key=UDP_KEY), (MOVE, 1, 7, 5, -5))
        self.assertIsNone(protocol.decode(packet))
        self.assertIsNone(protocol.decode(packet, key=b"x" * 32))

    def test_v2_rejects_modified_payload_or_authenticator(self):
        packet = bytearray(protocol.pack_move(1, 7, 5, -5, key=UDP_KEY))
        packet[8] ^= 1
        self.assertIsNone(protocol.decode(bytes(packet), key=UDP_KEY))
        packet = bytearray(protocol.pack_move(1, 7, 5, -5, key=UDP_KEY))
        packet[-1] ^= 1
        self.assertIsNone(protocol.decode(bytes(packet), key=UDP_KEY))

    def test_v2_encoder_signs_into_reused_buffer(self):
        buffer = bytearray(protocol.PACKET_SIZE)
        protocol.encode_move_into(buffer, 1, 7, 5, -5, key=UDP_KEY)
        expected = protocol.pack_move(1, 7, 5, -5, key=UDP_KEY)
        self.assertEqual(bytes(buffer), expected)


class SequenceTests(unittest.TestCase):
    def test_plain_increase(self):
        self.assertTrue(protocol.is_newer(11, 10))
        self.assertFalse(protocol.is_newer(10, 10))
        self.assertFalse(protocol.is_newer(9, 10))

    def test_wraparound(self):
        self.assertTrue(protocol.is_newer(0, 65535))
        self.assertTrue(protocol.is_newer(3, 65530))
        self.assertFalse(protocol.is_newer(65530, 3))

    def test_first_packet(self):
        self.assertTrue(protocol.is_newer(0, -1))
        self.assertTrue(protocol.is_newer(1234, -1))

    def test_gap_beyond_half_range_counts_as_stale(self):
        self.assertFalse(protocol.is_newer(0x8000, 0))


if __name__ == "__main__":
    unittest.main()
