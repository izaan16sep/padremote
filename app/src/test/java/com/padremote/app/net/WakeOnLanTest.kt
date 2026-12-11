package com.padremote.app.net

import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class WakeOnLanTest {
    @Test
    fun magicPacketContainsSixSyncBytesAndSixteenMacCopies() {
        val packet = WakeOnLan.magicPacket("aa:bb:cc:dd:ee:ff")

        assertEquals(102, packet.size)
        assertEquals(ByteArray(6) { 0xFF.toByte() }.toList(), packet.take(6))
        repeat(16) { index ->
            assertEquals(
                listOf(0xAA, 0xBB, 0xCC, 0xDD, 0xEE, 0xFF)
                    .map { it.toByte() },
                packet.slice(6 + index * 6 until 12 + index * 6),
            )
        }
    }

    @Test
    fun malformedMacIsRejected() {
        assertThrows(IllegalArgumentException::class.java) {
            WakeOnLan.magicPacket("not-a-mac")
        }
    }
}
