from __future__ import annotations

import socket
import unittest
from types import SimpleNamespace

from padserver.network_info import lan_mac_addresses


class NetworkInfoTests(unittest.TestCase):
    def test_reports_only_unicast_macs_for_private_lan_interfaces(self):
        fake_psutil = SimpleNamespace(net_if_addrs=lambda: {
            "lan": [
                SimpleNamespace(family=socket.AF_INET, address="192.168.1.20"),
                SimpleNamespace(family="AF_LINK", address="aa-bb-cc-dd-ee-ff"),
            ],
            "public": [
                SimpleNamespace(family=socket.AF_INET, address="8.8.8.8"),
                SimpleNamespace(family="AF_LINK", address="11:22:33:44:55:66"),
            ],
            "multicast": [
                SimpleNamespace(family=socket.AF_INET, address="10.0.0.4"),
                SimpleNamespace(family="AF_LINK", address="01:22:33:44:55:66"),
            ],
        })
        self.assertEqual(
            lan_mac_addresses(fake_psutil),
            ["AA:BB:CC:DD:EE:FF"],
        )


if __name__ == "__main__":
    unittest.main()
