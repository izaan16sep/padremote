"""UDP wire format (Section 4.1).

Little-endian. 8-byte header: ver u8, type u8, seq u16, session u32.
Every defined packet is exactly 12 bytes. Shared test vectors live in tests/vectors.json
so the Kotlin encoder can be checked against the same bytes (Rule 11).
"""

from __future__ import annotations

import struct

from . import config

TYPE_MOVE = 0x01
TYPE_SCROLL = 0x02
TYPE_PING = 0x03
TYPE_PONG = 0x04

HEADER_SIZE = 8
PACKET_SIZE = 12

_HEADER = struct.Struct("<BBHI")
_DELTA = struct.Struct("<hh")
_CLOCK = struct.Struct("<I")
_BODY = struct.Struct("<BBHIhh")  # header + dx/dy, so a packet can be packed into a reused buffer

_U16 = 0xFFFF
_U32 = 0xFFFFFFFF


def pack_move(seq: int, session: int, dx: int, dy: int) -> bytes:
    return _BODY.pack(
        config.PROTO_VERSION, TYPE_MOVE, seq & _U16, session & _U32, _i16(dx), _i16(dy)
    )


def pack_scroll(seq: int, session: int, dx: int, dy: int) -> bytes:
    return _BODY.pack(
        config.PROTO_VERSION, TYPE_SCROLL, seq & _U16, session & _U32, _i16(dx), _i16(dy)
    )


def encode_move_into(buffer, seq: int, session: int, dx: int, dy: int) -> None:
    """Packs MOVE into an existing writable buffer (no allocation per packet)."""
    _BODY.pack_into(
        buffer, 0, config.PROTO_VERSION, TYPE_MOVE, seq & _U16, session & _U32,
        _i16(dx), _i16(dy),
    )


def encode_scroll_into(buffer, seq: int, session: int, dx: int, dy: int) -> None:
    _BODY.pack_into(
        buffer, 0, config.PROTO_VERSION, TYPE_SCROLL, seq & _U16, session & _U32,
        _i16(dx), _i16(dy),
    )


def pack_ping(seq: int, session: int, t_ms: int) -> bytes:
    return _HEADER.pack(
        config.PROTO_VERSION, TYPE_PING, seq & _U16, session & _U32
    ) + _CLOCK.pack(t_ms & _U32)


def pack_pong(seq: int, session: int, t_ms: int) -> bytes:
    return _HEADER.pack(
        config.PROTO_VERSION, TYPE_PONG, seq & _U16, session & _U32
    ) + _CLOCK.pack(t_ms & _U32)


def decode(data: bytes) -> tuple[int, int, int, int, int] | None:
    """Return (type, seq, session, a, b) or None if the datagram is malformed.

    For MOVE/SCROLL a, b are dx, dy. For PING/PONG a is the phone clock in ms, b is 0.
    """
    if len(data) != PACKET_SIZE:
        return None
    ver, vtype, seq, session = _HEADER.unpack_from(data, 0)
    if ver != config.PROTO_VERSION:
        return None
    if vtype in (TYPE_MOVE, TYPE_SCROLL):
        dx, dy = _DELTA.unpack_from(data, HEADER_SIZE)
        return vtype, seq, session, dx, dy
    if vtype in (TYPE_PING, TYPE_PONG):
        (t_ms,) = _CLOCK.unpack_from(data, HEADER_SIZE)
        return vtype, seq, session, t_ms, 0
    return None


def is_newer(seq: int, newest: int) -> bool:
    """Wrap-aware 'seq comes after newest'. False for duplicates and stale packets."""
    if newest < 0:
        return True
    delta = (seq - newest) % config.SEQ_MOD
    return 0 < delta < config.SEQ_HALF


def _i16(value: int) -> int:
    return max(-32768, min(32767, int(value)))
