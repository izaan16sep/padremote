from __future__ import annotations

import ipaddress
import re
import socket


_MAC_RE = re.compile(r"^(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}$")


def lan_mac_addresses(psutil_module=None) -> list[str]:
    if psutil_module is None:
        try:
            import psutil as psutil_module
        except ImportError:
            return []
    try:
        interfaces = psutil_module.net_if_addrs()
    except (OSError, RuntimeError):
        return []
    macs = set()
    for addresses in interfaces.values():
        has_private_ipv4 = False
        link_addresses = []
        for address in addresses:
            value = getattr(address, "address", "")
            family = getattr(address, "family", None)
            if family == socket.AF_INET:
                try:
                    ip = ipaddress.ip_address(value)
                    has_private_ipv4 = has_private_ipv4 or (
                        ip.version == 4 and ip.is_private and not ip.is_loopback
                    )
                except ValueError:
                    pass
            elif isinstance(value, str) and _MAC_RE.fullmatch(value):
                link_addresses.append(value)
        if not has_private_ipv4:
            continue
        for value in link_addresses:
            normalized = value.replace("-", ":").upper()
            octets = bytes.fromhex(normalized.replace(":", ""))
            if octets != b"\x00" * 6 and not octets[0] & 1:
                macs.add(normalized)
    return sorted(macs)
