"""mDNS advertisement of `_padremote._tcp` (Section 4.3, M7).

The phone falls back to NsdManager discovery when its last known IP does not answer.
`zeroconf` is optional: when it is missing the server still starts and says in plain
words what discovery needs.
"""

from __future__ import annotations

import logging
import socket

from . import config

log = logging.getLogger(__name__)


class Discovery:
    def __init__(
        self,
        port: int,
        addresses: list[str],
        name: str | None = None,
        protocol_version: int = config.MDNS_PROTOCOL,
    ) -> None:
        self.port = port
        self.addresses = list(addresses)
        self.name = name or config.PC_NAME
        self.protocol_version = protocol_version
        self._zeroconf = None
        self._info = None
        self.started = False

    def start(self) -> list[str]:
        """Start advertising; returns plain-words notes (empty when all is well)."""
        packed = []
        for ip in self.addresses:
            try:
                packed.append(socket.inet_aton(ip))
            except OSError:
                continue
        if not packed:
            return [
                "Discovery: no private LAN address was found, so the PC was not advertised. "
                "Connect the PC to Wi-Fi or Ethernet and start the server again."
            ]

        try:
            from zeroconf import ServiceInfo, Zeroconf
        except ImportError:
            return [
                "Discovery: zeroconf is not installed, so the phone cannot find this PC "
                "by itself. Install it with: pip install zeroconf. Pair by QR or by IP."
            ]

        try:
            info = ServiceInfo(
                config.MDNS_SERVICE_TYPE,
                f"{_safe_name(self.name)}.{config.MDNS_SERVICE_TYPE}",
                addresses=packed,
                port=self.port,
                properties={
                    "proto": str(self.protocol_version),
                    "pc": config.PC_NAME,
                },
                server=f"{_safe_name(self.name)}.local.",
            )
            zeroconf = Zeroconf()
            try:
                zeroconf.register_service(info)
            except Exception:
                zeroconf.close()
                raise
        except Exception as exc:  # zeroconf refused, a name clash, no network, ...
            log.warning("could not advertise this PC: %s", exc)
            return [f"Discovery: could not advertise this PC ({exc}). Pair by QR or by IP."]

        self._zeroconf = zeroconf
        self._info = info
        self.started = True
        log.info("advertising %s on port %d", config.MDNS_SERVICE_TYPE, self.port)
        return []

    def stop(self) -> None:
        zeroconf, info = self._zeroconf, self._info
        self._zeroconf = self._info = None
        self.started = False
        if zeroconf is None:
            return
        try:
            if info is not None:
                zeroconf.unregister_service(info)
        except Exception:
            pass
        try:
            zeroconf.close()
        except Exception:
            pass


def _safe_name(name: str) -> str:
    """An mDNS instance name: no dots that would split the label, max 63 bytes."""
    cleaned = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in name).strip("-")
    return (cleaned or "PadRemote-PC")[:63]
