package com.padremote.app.net

import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * UDP wire format, PLAN.md Section 4.1. Must stay byte-identical to
 * server/padserver/protocol.py (shared vectors in server/tests/vectors.json).
 * M2 only needs PING/PONG; MOVE and SCROLL arrive with M3.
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
