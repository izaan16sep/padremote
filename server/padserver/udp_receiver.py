"""UDP pointer hot path (Section 4.1, Section 5.6).

Blocking recvfrom on its own thread, no queue, no buffering: everything already
waiting is summed into a single SendInput call so a Wi-Fi hiccup catches up in one step.
"""

from __future__ import annotations

import logging
import select
import socket
import threading
import time
from array import array

from . import config, inject, protocol

log = logging.getLogger(__name__)

ACCEPT = 0
STALE = 1
REJECTED = 2

WSAEMSGSIZE = 10040


class DatagramFilter:
    """Admission rules: active session, authenticated peer address, non-stale seq."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._session: int | None = None
        self._ip: str | None = None
        self._key: bytes | None = None
        self._version = config.PROTO_VERSION
        self._newest = -1
        self._newest_ext = -1
        self._first_ext = -1
        self._epoch = 0

    def activate(
        self, session: int, ip: str, key: bytes | None = None,
        version: int = config.PROTO_VERSION,
    ) -> None:
        with self._lock:
            self._session = session
            self._ip = _norm_ip(ip)
            self._key = key
            self._version = version
            self._newest = -1
            self._newest_ext = -1
            self._first_ext = -1
            self._epoch = 0

    def clear(self, session: int | None = None) -> None:
        with self._lock:
            if session is None or session == self._session:
                self._session = None
                self._ip = None
                self._key = None

    @property
    def session(self) -> int | None:
        with self._lock:
            return self._session

    def credentials(self, ip: str, session: int) -> tuple[bytes | None, int] | None:
        with self._lock:
            if self._session != session or self._ip != _norm_ip(ip):
                return None
            return self._key, self._version

    def classify(self, ip: str, session: int, seq: int) -> int:
        with self._lock:
            if self._session is None or session != self._session:
                return REJECTED
            if self._ip != _norm_ip(ip):
                return REJECTED
            if not protocol.is_newer(seq, self._newest):
                return STALE
            if self._newest >= 0 and seq < self._newest:
                self._epoch += config.SEQ_MOD
            self._newest = seq
            ext = self._epoch + seq
            if self._first_ext < 0:
                self._first_ext = ext
            self._newest_ext = ext
            return ACCEPT

    def loss(self, accepted: int) -> tuple[int, int]:
        """(expected, lost) over the current session, wrap-safe."""
        with self._lock:
            if self._first_ext < 0:
                return 0, 0
            expected = self._newest_ext - self._first_ext + 1
        return expected, max(0, expected - accepted)


class PacketStats:
    """Counters plus a fixed window of inter-arrival gaps for the jitter percentile."""

    __slots__ = (
        "received",
        "invalid",
        "stale",
        "rejected",
        "moves",
        "scrolls",
        "pings",
        "send_calls",
        "inject_failed",
        "_gaps",
        "_written",
    )

    def __init__(self) -> None:
        self.received = 0
        self.invalid = 0
        self.stale = 0
        self.rejected = 0
        self.moves = 0
        self.scrolls = 0
        self.pings = 0
        self.send_calls = 0
        self.inject_failed = 0
        self._gaps = array("d", [0.0] * config.JITTER_WINDOW)
        self._written = 0

    def add_gap(self, gap_ms: float) -> None:
        index = self._written % config.JITTER_WINDOW
        self._gaps[index] = gap_ms
        self._written += 1

    def jitter_percentiles(self) -> tuple[float, float]:
        count = min(self._written, config.JITTER_WINDOW)
        if count == 0:
            return 0.0, 0.0
        source = self._gaps if self._written >= config.JITTER_WINDOW else self._gaps[:count]
        ordered = sorted(source)
        return _pct(ordered, 0.50), _pct(ordered, 0.99)


class UdpReceiver(threading.Thread):
    def __init__(
        self,
        port: int = config.UDP_PORT,
        host: str = "0.0.0.0",
        dry_run: bool = False,
        protocol_version: int = config.PROTO_VERSION,
    ) -> None:
        super().__init__(name="udp-rx", daemon=True)
        self.port = port
        self.host = host
        self.dry_run = dry_run
        self.protocol_version = protocol_version
        self.filters = DatagramFilter()
        self.stats = PacketStats()
        self.ready = threading.Event()
        self.bound_port = 0
        self._stop_event = threading.Event()
        self._sock: socket.socket | None = None
        self._dx = 0
        self._dy = 0
        self._wv = 0
        self._wh = 0
        self._last_rx = 0.0

    # --- control surface used by the TCP side ---
    def set_peer(
        self, session: int, ip: str, key: bytes | None = None,
        version: int | None = None,
    ) -> None:
        self.filters.activate(
            session, ip, key,
            self.protocol_version if version is None else version,
        )

    def clear_peer(self, session: int | None = None) -> None:
        self.filters.clear(session)

    def stop(self) -> None:
        self._stop_event.set()
        sock = self._sock
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    # --- hot path ---
    def run(self) -> None:
        sock: socket.socket | None = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, config.SO_RCVBUF_BYTES)
            sock.bind((self.host, self.port))
            self._sock = sock
            self.bound_port = sock.getsockname()[1]
            self.ready.set()
            log.info("UDP listening on %s:%d", self.host, self.bound_port)

            while not self._stop_event.is_set():
                try:
                    data, addr = sock.recvfrom(config.MAX_DATAGRAM)
                except OSError as exc:
                    if self._stop_event.is_set():
                        break
                    if getattr(exc, "winerror", None) == WSAEMSGSIZE:
                        self.stats.invalid += 1
                        continue
                    log.warning("UDP receive failed: %s", exc)
                    continue

                self._dx = self._dy = self._wv = self._wh = 0
                self._absorb(data, addr[0], sock, addr)
                for _ in range(config.DRAIN_MAX - 1):
                    if not select.select((sock,), (), (), 0)[0]:
                        break
                    try:
                        data, addr = sock.recvfrom(config.MAX_DATAGRAM)
                    except OSError:
                        break
                    self._absorb(data, addr[0], sock, addr)
                self._flush()
        except OSError as exc:
            log.error("UDP receiver could not run: %s", exc)
        finally:
            self.ready.set()
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
            self._sock = None
            log.info("UDP receiver stopped")

    def _absorb(self, data: bytes, ip: str, sock: socket.socket, addr) -> None:
        session = protocol.packet_session(data)
        if session is None:
            self.stats.invalid += 1
            return
        credentials = self.filters.credentials(ip, session)
        if credentials is None:
            self.stats.rejected += 1
            return
        key, version = credentials
        packet = protocol.decode(data, key=key, version=version)
        if packet is None:
            self.stats.invalid += 1
            return

        vtype, seq, session, a, b = packet
        verdict = self.filters.classify(ip, session, seq)
        if verdict == REJECTED:
            self.stats.rejected += 1
            return
        if verdict == STALE:
            self.stats.stale += 1
            return

        now = time.perf_counter()
        if self._last_rx:
            self.stats.add_gap((now - self._last_rx) * 1000.0)
        self._last_rx = now
        self.stats.received += 1

        if vtype == protocol.TYPE_MOVE:
            self.stats.moves += 1
            self._dx += a
            self._dy += b
        elif vtype == protocol.TYPE_SCROLL:
            self.stats.scrolls += 1
            self._wv += b          # positive dy = wheel up
            self._wh += a          # positive dx = wheel right
        elif vtype == protocol.TYPE_PING:
            self.stats.pings += 1
            try:
                sock.sendto(
                    protocol.pack_pong(seq, session, a, key=key, version=version), addr
                )
            except OSError:
                pass

    def _flush(self) -> None:
        dx, dy = self._dx, self._dy
        if dx or dy:
            if self.dry_run:
                self.stats.send_calls += 1
            elif inject.move(dx, dy):
                self.stats.send_calls += 1
            else:
                self.stats.inject_failed += 1

        wv, wh = self._wv, self._wh
        if wv or wh:
            if self.dry_run:
                self.stats.send_calls += 1
            elif inject.wheel(wv, wh):
                self.stats.send_calls += 1
            else:
                self.stats.inject_failed += 1

    def loss(self) -> tuple[int, int]:
        return self.filters.loss(self.stats.received)


def _pct(ordered: list[float], fraction: float) -> float:
    index = int((len(ordered) - 1) * fraction)
    return ordered[index]


def _norm_ip(ip: str) -> str:
    return ip[7:] if ip.startswith("::ffff:") else ip
