"""Authenticated UDP wire format (Section 4.1).

V2 appends a 4-byte HMAC-SHA256 to the existing 12-byte little-endian packet.
V1 remains available only when the server is explicitly started with --legacy.
"""

from __future__ import annotations

import hashlib
import hmac
import struct

from . import config

TYPE_MOVE = 0x01
TYPE_SCROLL = 0x02
TYPE_PING = 0x03
TYPE_PONG = 0x04

HEADER_SIZE = 8
BASE_PACKET_SIZE = 12
MAC_SIZE = 4
LEGACY_PACKET_SIZE = BASE_PACKET_SIZE
PACKET_SIZE = BASE_PACKET_SIZE + MAC_SIZE

_HEADER = struct.Struct("<BBHI")
_DELTA = struct.Struct("<hh")
_CLOCK = struct.Struct("<I")
_BODY = struct.Struct("<BBHIhh")
_U16 = 0xFFFF
_U32 = 0xFFFFFFFF


def pack_move(
    seq: int, session: int, dx: int, dy: int, key: bytes | None = None,
    version: int = config.PROTO_VERSION,
) -> bytes:
    return _finish(
        _BODY.pack(version, TYPE_MOVE, seq & _U16, session & _U32, _i16(dx), _i16(dy)),
        key,
        version,
    )


def pack_scroll(
    seq: int, session: int, dx: int, dy: int, key: bytes | None = None,
    version: int = config.PROTO_VERSION,
) -> bytes:
    return _finish(
        _BODY.pack(version, TYPE_SCROLL, seq & _U16, session & _U32, _i16(dx), _i16(dy)),
        key,
        version,
    )


def encode_move_into(
    buffer, seq: int, session: int, dx: int, dy: int, key: bytes | None = None,
    version: int = config.PROTO_VERSION,
) -> None:
    """Pack MOVE into a reusable buffer, including the v2 authenticator."""
    _BODY.pack_into(
        buffer, 0, version, TYPE_MOVE, seq & _U16, session & _U32, _i16(dx), _i16(dy)
    )
    _sign_into(buffer, key, version)


def encode_scroll_into(
    buffer, seq: int, session: int, dx: int, dy: int, key: bytes | None = None,
    version: int = config.PROTO_VERSION,
) -> None:
    _BODY.pack_into(
        buffer, 0, version, TYPE_SCROLL, seq & _U16, session & _U32, _i16(dx), _i16(dy)
    )
    _sign_into(buffer, key, version)


def pack_ping(
    seq: int, session: int, t_ms: int, key: bytes | None = None,
    version: int = config.PROTO_VERSION,
) -> bytes:
    base = _HEADER.pack(version, TYPE_PING, seq & _U16, session & _U32)
    base += _CLOCK.pack(t_ms & _U32)
    return _finish(base, key, version)


def pack_pong(
    seq: int, session: int, t_ms: int, key: bytes | None = None,
    version: int = config.PROTO_VERSION,
) -> bytes:
    base = _HEADER.pack(version, TYPE_PONG, seq & _U16, session & _U32)
    base += _CLOCK.pack(t_ms & _U32)
    return _finish(base, key, version)


def decode(
    data: bytes, key: bytes | None = None, version: int = config.PROTO_VERSION
) -> tuple[int, int, int, int, int] | None:
    """Return (type, seq, session, a, b), or None for malformed/unauthenticated data."""
    if len(data) < HEADER_SIZE:
        return None
    packet_version = data[0]
    if version is not None and packet_version != version:
        return None

    if packet_version == config.LEGACY_PROTO_VERSION:
        if len(data) != LEGACY_PACKET_SIZE:
            return None
    elif packet_version == config.PROTO_VERSION:
        if len(data) != PACKET_SIZE or key is None:
            return None
        base = memoryview(data)[:BASE_PACKET_SIZE]
        if not hmac.compare_digest(_mac(key, base), data[BASE_PACKET_SIZE:]):
            return None
    else:
        return None

    ver, vtype, seq, session = _HEADER.unpack_from(data, 0)
    if ver != packet_version:
        return None
    if vtype in (TYPE_MOVE, TYPE_SCROLL):
        dx, dy = _DELTA.unpack_from(data, HEADER_SIZE)
        return vtype, seq, session, dx, dy
    if vtype in (TYPE_PING, TYPE_PONG):
        (t_ms,) = _CLOCK.unpack_from(data, HEADER_SIZE)
        return vtype, seq, session, t_ms, 0
    return None


def packet_session(data: bytes) -> int | None:
    """Read the session field after a minimal length check, for key lookup."""
    if len(data) not in (LEGACY_PACKET_SIZE, PACKET_SIZE):
        return None
    return _HEADER.unpack_from(data, 0)[3]


def is_newer(seq: int, newest: int) -> bool:
    """Wrap-aware 'seq comes after newest'. False for duplicates and stale packets."""
    if newest < 0:
        return True
    delta = (seq - newest) % config.SEQ_MOD
    return 0 < delta < config.SEQ_HALF


def _finish(base: bytes, key: bytes | None, version: int) -> bytes:
    if version == config.LEGACY_PROTO_VERSION:
        return base
    if version != config.PROTO_VERSION or key is None:
        raise ValueError("protocol v2 packets require a session UDP key")
    return base + _mac(key, base)


def _sign_into(buffer, key: bytes | None, version: int) -> None:
    if version == config.LEGACY_PROTO_VERSION:
        return
    if version != config.PROTO_VERSION or key is None:
        raise ValueError("protocol v2 packets require a session UDP key")
    buffer[BASE_PACKET_SIZE:PACKET_SIZE] = _mac(
        key, memoryview(buffer)[:BASE_PACKET_SIZE]
    )


def _mac(key: bytes, packet: bytes | memoryview) -> bytes:
    digest = hmac.new(key, digestmod=hashlib.sha256)
    digest.update(packet)
    return digest.digest()[:MAC_SIZE]


def _i16(value: int) -> int:
    return max(-32768, min(32767, int(value)))
