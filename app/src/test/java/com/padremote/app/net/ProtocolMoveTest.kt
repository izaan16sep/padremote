package com.padremote.app.net

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.nio.ByteBuffer
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

/**
 * MOVE (and PING) encoding against the vectors shared with the Python tests (C-05).
 * The vectors are copied from server/tests/vectors.json as Kotlin constants because
 * `org.json` is a stub in JVM unit tests.
 */
class ProtocolMoveTest {

    private data class Case(
        val name: String,
        val seq: Int,
        val session: Int,
        val dx: Int,
        val dy: Int,
        val hex: String,
    )

    private val moves = listOf(
        Case("move", 1, 168496141, 100, -50, "010101000d0c0b0a6400ceff"),
        Case("move_negative_edges", 65535, 0xDEADBEEF.toInt(), -1, -32768, "0101ffffefbeaddeffff0080"),
        Case("move_positive_edges", 0, 1, 32767, 1, "0101000001000000ff7f0100"),
    )

    @Test
    fun encodes_the_shared_vectors_byte_for_byte() {
        for (case in moves) {
            assertEquals(
                case.name,
                case.hex,
                encode(case.seq, case.session, case.dx, case.dy),
            )
        }

        @Test
        fun v2_appends_four_bytes_of_hmac_sha256() {
            val key = ByteArray(32) { it.toByte() }
            val buffer = ByteBuffer.allocate(Protocol.PACKET_SIZE)
            Protocol.encodeMove(buffer, 1, 7, 5, -5)
            Protocol.appendMac(buffer, hmac(key), ByteArray(32))
            val packet = ByteArray(buffer.remaining())
            buffer.get(packet)
            assertEquals(Protocol.PACKET_SIZE, packet.size)
            assertEquals("02010100070000000500fbfff1a8af1c", hex(packet))
        }

        @Test
        fun v2_pong_requires_a_valid_mac() {
            val key = ByteArray(32) { it.toByte() }
            val buffer = ByteBuffer.allocate(Protocol.PACKET_SIZE)
            buffer.order(java.nio.ByteOrder.LITTLE_ENDIAN)
            buffer.put(Protocol.PROTO_VERSION.toByte())
            buffer.put(Protocol.TYPE_PONG.toByte())
            buffer.putShort(3.toShort())
            buffer.putInt(7)
            buffer.putInt(4242)
            buffer.flip()
            val mac = hmac(key)
            Protocol.appendMac(buffer, mac, ByteArray(32))
            val packet = ByteArray(buffer.remaining())
            buffer.get(packet)
            assertEquals(
                4242L,
                Protocol.decodePong(packet, packet.size, 7, mac, ByteArray(32)) ?: -1L,
            )
            packet[packet.lastIndex] = (packet.last().toInt() xor 1).toByte()
            assertNull(Protocol.decodePong(packet, packet.size, 7, mac, ByteArray(32)))
        }
    }

    @Test
    fun scroll_vector_matches_the_server() {
        // server/tests/vectors.json: type 2, seq 4660, session 1, dx 120, dy -120.
        val buffer = ByteBuffer.allocate(Protocol.PACKET_SIZE)
        Protocol.encodeScroll(buffer, 4660, 1, 120, -120, Protocol.LEGACY_VERSION)
        val bytes = ByteArray(buffer.remaining())
        buffer.get(bytes)
        assertEquals("0102341201000000780088ff", hex(bytes))
    }

    @Test
    fun scroll_clamps_out_of_range_deltas() {
        val buffer = ByteBuffer.allocate(Protocol.PACKET_SIZE)
        Protocol.encodeScroll(buffer, 0, 0, 40000, -40000, Protocol.LEGACY_VERSION)
        assertEquals(32767, buffer.getShort(8).toInt())
        assertEquals(-32768, buffer.getShort(10).toInt())
    }

    @Test
    fun header_is_little_endian() {
        val buffer = ByteBuffer.allocate(Protocol.PACKET_SIZE)
        Protocol.encodeMove(
            buffer, 0x0201, 0x04030201, 1, 2, Protocol.LEGACY_VERSION,
        )
        val header = ByteArray(8)
        buffer.duplicate().get(header)
        assertEquals("0101010201020304", hex(header))
    }

    @Test
    fun packet_is_always_twelve_bytes() {
        val buffer = ByteBuffer.allocate(Protocol.PACKET_SIZE)
        Protocol.encodeMove(buffer, 1, 1, 5, 5, Protocol.LEGACY_VERSION)
        assertEquals(Protocol.BASE_PACKET_SIZE, buffer.remaining())
        assertEquals(12, Protocol.BASE_PACKET_SIZE)
    }

    @Test
    fun clamps_out_of_range_deltas_instead_of_wrapping() {
        // C-08: 40000 must never become -25536 (which would fling the cursor backwards).
        val buffer = ByteBuffer.allocate(Protocol.PACKET_SIZE)
        Protocol.encodeMove(buffer, 0, 0, 40000, -40000, Protocol.LEGACY_VERSION)
        assertEquals(32767, buffer.getShort(8).toInt())
        assertEquals(-32768, buffer.getShort(10).toInt())
    }

    @Test
    fun ping_vector_matches_the_server() {
        val buffer = ByteBuffer.allocate(Protocol.PACKET_SIZE)
        Protocol.encodePing(buffer, 7, 16909060, 266L, Protocol.LEGACY_VERSION)
        val bytes = ByteArray(buffer.remaining())
        buffer.get(bytes)
        assertEquals("01030700040302010a010000", hex(bytes))
    }

    private fun encode(seq: Int, session: Int, dx: Int, dy: Int): String {
        val buffer = ByteBuffer.allocate(Protocol.PACKET_SIZE)
        Protocol.encodeMove(buffer, seq, session, dx, dy, Protocol.LEGACY_VERSION)
        val bytes = ByteArray(buffer.remaining())
        buffer.get(bytes)
        return hex(bytes)
    }

    private fun hex(bytes: ByteArray): String =
        bytes.joinToString("") { "%02x".format(it.toInt() and 0xFF) }

    private fun hmac(key: ByteArray): Mac =
        Mac.getInstance("HmacSHA256").apply {
            init(SecretKeySpec(key, "HmacSHA256"))
        }
}
