package com.padremote.app.net

import java.nio.ByteBuffer
import java.nio.ByteOrder
import javax.crypto.Mac

/**
 * UDP wire format, PLAN.md Section 4.1. V2 adds a 4-byte HMAC to this 12-byte base.
 * Legacy v1 remains available only through the server's explicit --legacy mode.
 */
object Protocol {
    const val PROTO_VERSION = 2
    const val LEGACY_VERSION = 1

    const val TYPE_MOVE = 0x01
    const val TYPE_SCROLL = 0x02
    const val TYPE_PING = 0x03
    const val TYPE_PONG = 0x04

    const val HEADER_SIZE = 8
    const val BASE_PACKET_SIZE = 12
    const val MAC_SIZE = 4
    const val PACKET_SIZE = BASE_PACKET_SIZE + MAC_SIZE

    /** Writes one 12-byte PING into [buffer] and flips it, ready to send. */
    fun encodePing(
        buffer: ByteBuffer,
        seq: Int,
        session: Int,
        tMs: Long,
        version: Int = PROTO_VERSION,
    ) {
        buffer.clear()
        buffer.order(ByteOrder.LITTLE_ENDIAN)
        buffer.put(version.toByte())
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
    fun encodeMove(
        buffer: ByteBuffer,
        seq: Int,
        session: Int,
        dx: Int,
        dy: Int,
        version: Int = PROTO_VERSION,
    ) {
        buffer.clear()
        buffer.order(ByteOrder.LITTLE_ENDIAN)
        buffer.put(version.toByte())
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
    fun encodeScroll(
        buffer: ByteBuffer,
        seq: Int,
        session: Int,
        dx: Int,
        dy: Int,
        version: Int = PROTO_VERSION,
    ) {
        buffer.clear()
        buffer.order(ByteOrder.LITTLE_ENDIAN)
        buffer.put(version.toByte())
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
    fun decodePong(
        data: ByteArray,
        length: Int,
        session: Int,
        mac: Mac,
        macBuffer: ByteArray,
    ): Long? {
        if (length != PACKET_SIZE) return null
        if (!verifyMac(data, mac, macBuffer)) return null
        val buffer = ByteBuffer.wrap(data, 0, length).order(ByteOrder.LITTLE_ENDIAN)
        val version = buffer.get().toInt() and 0xFF
        val type = buffer.get().toInt() and 0xFF
        if (version != PROTO_VERSION || type != TYPE_PONG) return null
        buffer.getShort()                        // seq, not needed for RTT
        if (buffer.getInt() != session) return null
        return buffer.getInt().toLong() and 0xFFFFFFFFL
    }

    /** Appends the first four HMAC-SHA256 bytes to an already encoded v2 base packet. */
    fun appendMac(buffer: ByteBuffer, mac: Mac, macBuffer: ByteArray) {
        require(
            buffer.position() == 0
                && buffer.remaining() == BASE_PACKET_SIZE
                && buffer.capacity() >= PACKET_SIZE
        )
        val bytes = buffer.array()
        mac.reset()
        mac.update(bytes, 0, BASE_PACKET_SIZE)
        mac.doFinal(macBuffer, 0)
        buffer.limit(buffer.capacity())
        buffer.position(BASE_PACKET_SIZE)
        buffer.put(macBuffer, 0, MAC_SIZE)
        buffer.flip()
    }

    private fun verifyMac(data: ByteArray, mac: Mac, macBuffer: ByteArray): Boolean {
        mac.reset()
        mac.update(data, 0, BASE_PACKET_SIZE)
        mac.doFinal(macBuffer, 0)
        var mismatch = 0
        for (index in 0 until MAC_SIZE) {
            mismatch = mismatch or ((macBuffer[index].toInt() xor data[BASE_PACKET_SIZE + index].toInt()) and 0xFF)
        }
        return mismatch == 0
    }
}
