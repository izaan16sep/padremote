"""Admission rules and stats for the UDP path (Section 4.1)."""

from __future__ import annotations

import unittest

from padserver import udp_receiver as rx

SESSION = 0x0A0B0C0D
PEER = "192.168.1.42"


class FilterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.filter = rx.DatagramFilter()
        self.filter.activate(SESSION, PEER)

    def test_accepts_active_session_and_peer(self):
        self.assertEqual(self.filter.classify(PEER, SESSION, 1), rx.ACCEPT)

    def test_rejects_other_session(self):
        self.assertEqual(self.filter.classify(PEER, SESSION + 1, 1), rx.REJECTED)

    def test_rejects_other_address(self):
        self.assertEqual(self.filter.classify("192.168.1.43", SESSION, 1), rx.REJECTED)

    def test_rejects_everything_before_pairing(self):
        idle = rx.DatagramFilter()
        self.assertEqual(idle.classify(PEER, SESSION, 1), rx.REJECTED)

    def test_drops_duplicates_and_reordering(self):
        self.assertEqual(self.filter.classify(PEER, SESSION, 10), rx.ACCEPT)
        self.assertEqual(self.filter.classify(PEER, SESSION, 10), rx.STALE)
        self.assertEqual(self.filter.classify(PEER, SESSION, 9), rx.STALE)
        self.assertEqual(self.filter.classify(PEER, SESSION, 11), rx.ACCEPT)

    def test_accepts_across_wraparound(self):
        self.assertEqual(self.filter.classify(PEER, SESSION, 65534), rx.ACCEPT)
        self.assertEqual(self.filter.classify(PEER, SESSION, 65535), rx.ACCEPT)
        self.assertEqual(self.filter.classify(PEER, SESSION, 0), rx.ACCEPT)
        self.assertEqual(self.filter.classify(PEER, SESSION, 1), rx.ACCEPT)

    def test_clear_with_matching_session_disables_filter(self):
        self.filter.clear(SESSION)
        self.assertEqual(self.filter.classify(PEER, SESSION, 1), rx.REJECTED)
        self.assertIsNone(self.filter.session)

    def test_clear_with_other_session_keeps_filter(self):
        self.filter.clear(SESSION + 1)
        self.assertEqual(self.filter.classify(PEER, SESSION, 1), rx.ACCEPT)

    def test_reactivate_resets_sequence(self):
        self.filter.classify(PEER, SESSION, 5000)
        self.filter.activate(SESSION, PEER)
        self.assertEqual(self.filter.classify(PEER, SESSION, 1), rx.ACCEPT)


class LossTests(unittest.TestCase):
    def setUp(self) -> None:
        self.filter = rx.DatagramFilter()
        self.filter.activate(SESSION, PEER)

    def test_no_loss_on_a_clean_run(self):
        for seq in range(1, 11):
            self.filter.classify(PEER, SESSION, seq)
        self.assertEqual(self.filter.loss(10), (10, 0))

    def test_reports_a_missing_packet(self):
        for seq in (1, 2, 3, 4, 6, 7):
            self.filter.classify(PEER, SESSION, seq)
        expected, lost = self.filter.loss(6)
        self.assertEqual(expected, 7)
        self.assertEqual(lost, 1)

    def test_loss_across_wrap(self):
        for seq in (65534, 65535, 0, 1):
            self.filter.classify(PEER, SESSION, seq)
        self.assertEqual(self.filter.loss(4), (4, 0))

    def test_no_packets_means_no_loss(self):
        self.assertEqual(self.filter.loss(0), (0, 0))


class JitterTests(unittest.TestCase):
    def test_percentiles_of_known_gaps(self):
        stats = rx.PacketStats()
        for gap in range(1, 101):
            stats.add_gap(float(gap))
        p50, p99 = stats.jitter_percentiles()
        self.assertEqual(p50, 50.0)
        self.assertEqual(p99, 99.0)

    def test_empty_window(self):
        self.assertEqual(rx.PacketStats().jitter_percentiles(), (0.0, 0.0))


if __name__ == "__main__":
    unittest.main()
