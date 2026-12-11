"""M4 scroll injection: SCROLL datagrams become one wheel call with the right signs.

The receiver runs with dry_run=False, but inject.wheel/move are patched, so nothing
touches the physical cursor or the Windows settings.
"""

from __future__ import annotations

import unittest
from unittest import mock

from padserver import config, protocol, udp_receiver

SESSION = 0x0A0B0C0D
PEER = "192.168.1.42"


class ScrollInjectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.receiver = udp_receiver.UdpReceiver(
            port=0, host="127.0.0.1", dry_run=False,
            protocol_version=config.LEGACY_PROTO_VERSION,
        )
        self.receiver.set_peer(SESSION, PEER, version=config.LEGACY_PROTO_VERSION)

    def absorb(self, data: bytes) -> None:
        self.receiver._absorb(data, PEER, None, None)

    def test_scroll_packet_calls_wheel_with_vertical_and_horizontal(self):
        with mock.patch.object(udp_receiver.inject, "wheel") as wheel, \
                mock.patch.object(udp_receiver.inject, "move") as move:
            self.absorb(protocol.pack_scroll(
                1, SESSION, 120, -120, version=config.LEGACY_PROTO_VERSION
            ))
            self.receiver._flush()

        # dx = +120 (wheel right), dy = -120 (wheel down).
        wheel.assert_called_once_with(-120, 120)
        move.assert_not_called()
        self.assertEqual(self.receiver.stats.scrolls, 1)

    def test_scroll_packets_are_summed_into_one_wheel_call(self):
        with mock.patch.object(udp_receiver.inject, "wheel") as wheel:
            self.absorb(protocol.pack_scroll(
                1, SESSION, 10, -20, version=config.LEGACY_PROTO_VERSION
            ))
            self.absorb(protocol.pack_scroll(
                2, SESSION, 5, -30, version=config.LEGACY_PROTO_VERSION
            ))
            self.receiver._flush()

        wheel.assert_called_once_with(-50, 15)
        self.assertEqual(self.receiver.stats.scrolls, 2)

    def test_no_wheel_call_for_a_zero_scroll(self):
        with mock.patch.object(udp_receiver.inject, "wheel") as wheel:
            self.absorb(protocol.pack_scroll(
                1, SESSION, 0, 0, version=config.LEGACY_PROTO_VERSION
            ))
            self.receiver._flush()

        wheel.assert_not_called()
        self.assertEqual(self.receiver.stats.scrolls, 1)

    def test_move_and_scroll_in_the_same_flush_stay_separate(self):
        with mock.patch.object(udp_receiver.inject, "wheel") as wheel, \
                mock.patch.object(udp_receiver.inject, "move") as move:
            self.absorb(protocol.pack_move(
                1, SESSION, 4, -3, version=config.LEGACY_PROTO_VERSION
            ))
            self.absorb(protocol.pack_scroll(
                2, SESSION, 0, 120, version=config.LEGACY_PROTO_VERSION
            ))
            self.receiver._flush()

        move.assert_called_once_with(4, -3)
        wheel.assert_called_once_with(120, 0)


if __name__ == "__main__":
    unittest.main()
