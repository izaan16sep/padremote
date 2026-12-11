from __future__ import annotations

import socket
import re


def parse_mac(value: str) -> bytes:
    if not isinstance(value, str):
        raise ValueError("MAC address must be text")
    parts = value.replace("-", ":").split(":")
    if len(parts) != 6 or any(not re.fullmatch(r"[0-9a-fA-F]{2}", part) for part in parts):
        raise ValueError("MAC address must contain 6 octets")
    result = bytes(int(part, 16) for part in parts)
    if len(result) != 6:
        raise ValueError("invalid MAC address")
    return result


def magic_packet(mac: str) -> bytes:
    address = parse_mac(mac)
    return b"\xff" * 6 + address * 16


def wake(mac: str, broadcast: str = "255.255.255.255", port: int = 9) -> bool:
    try:
        packet = magic_packet(mac)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.sendto(packet, (broadcast, port))
        return True
    except (OSError, ValueError):
        return False
