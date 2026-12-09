package com.padremote.app.net

import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * UDP wire format, PLAN.md Section 4.1. Must stay byte-identical to
 * server/padserver/protocol.py (shared vectors in server/tests/vectors.json).
 * M3 adds MOVE; M4 adds SCROLL.
 */
object Protocol {
    const val PROTO_VERSION = 1

    const val TYPE_MOVE = 0x01
    const val TYPE_SCROLL = 0x02
    const val TYPE_PING = 0x03
    const val TYPE_PONG = 0x04

    const val HEADER_SIZE = 8
    const val PACKET_SIZE = 12

    /** Writes one 12-byte PING into [buffer] and flips it, ready to send. */
    fun encodePing(buffer: ByteBuffer, seq: Int, session: Int, tMs: Long) {
        buffer.clear()
        buffer.order(ByteOrder.LITTLE_ENDIAN)
        buffer.put(PROTO_VERSION.toByte())
        buffer.put(TYPE_PING.toByte())
        buffer.putShort((seq and 0xFFFF).toShort())
        buffer.putInt(session)
        buffer.putInt((tMs and 0xFFFFFFFFL).toInt())
        buffer.flip()
    }

    /**
     * Writes one 12-byte MOVE into [buffer] and flips it. Deltas are **logical** pixels
     * (C-04). Each axis is clamped to the i16 field, never wrapped (C-08): 40000 must
     * become 32767, and a two's-complement wrap would fling the cursor backwards.
     */
    fun encodeMove(buffer: ByteBuffer, seq: Int, session: Int, dx: Int, dy: Int) {
        buffer.clear()
        buffer.order(ByteOrder.LITTLE_ENDIAN)
        buffer.put(PROTO_VERSION.toByte())
        buffer.put(TYPE_MOVE.toByte())
        buffer.putShort((seq and 0xFFFF).toShort())
        buffer.putInt(session)
        buffer.putShort(clampAxis(dx).toShort())
        buffer.putShort(clampAxis(dy).toShort())
        buffer.flip()
    }

    /** i16 field capacity. The accumulator caps at +/-32767 (C-08); the wire also accepts -32768. */
    fun clampAxis(value: Int): Int = value.coerceIn(-32768, 32767)

    /**
     * Writes one 12-byte SCROLL into [buffer] and flips it. Deltas are wheel units
     * (1/120 notch, Section 4.1): positive dy = scroll up, positive dx = scroll right.
     */
    fun encodeScroll(buffer: ByteBuffer, seq: Int, session: Int, dx: Int, dy: Int) {
        buffer.clear()
        buffer.order(ByteOrder.LITTLE_ENDIAN)
        buffer.put(PROTO_VERSION.toByte())
        buffer.put(TYPE_SCROLL.toByte())
        buffer.putShort((seq and 0xFFFF).toShort())
        buffer.putInt(session)
        buffer.putShort(clampAxis(dx).toShort())
        buffer.putShort(clampAxis(dy).toShort())
        buffer.flip()
    }

    /**
     * Phone clock from a PONG addressed to our [session], or null if the datagram
     * is not a valid PONG for this connection.
     */
    fun decodePong(data: ByteArray, length: Int, session: Int): Long? {
        if (length != PACKET_SIZE) return null
        val buffer = ByteBuffer.wrap(data, 0, length).order(ByteOrder.LITTLE_ENDIAN)
        val version = buffer.get().toInt() and 0xFF
        val type = buffer.get().toInt() and 0xFF
        if (version != PROTO_VERSION || type != TYPE_PONG) return null
        buffer.getShort()                        // seq, not needed for RTT
        if (buffer.getInt() != session) return null
        return buffer.getInt().toLong() and 0xFFFFFFFFL
    }
}
