package com.padremote.app.net

import org.junit.Assert.assertEquals
import org.junit.Test

/** C-12: RTT comes from the echoed 32-bit stamp, so it must be wrap-safe. */
class RttMathTest {

    @Test
    fun plainRoundTrip() {
        assertEquals(15, RttMath.rttMs(1000L, 985L))
        assertEquals(0, RttMath.rttMs(1234L, 1234L))
    }

    @Test
    fun masksHighBitsOfTheFullClock() {
        // elapsedRealtime is 64-bit; only the low 32 bits are on the wire.
        assertEquals(15, RttMath.rttMs(0x1_0000_0000L + 1000L, 985L))
        assertEquals(10, RttMath.rttMs(0x1_0000_0064L, 0x5AL))
    }

    @Test
    fun wrapsWhenTheLow32BitsRollOver() {
        // now low32 = 5, echoed = 0xFFFFFFF0: the PONG took 21 ms across the wrap.
        assertEquals(21, RttMath.rttMs(5L, 0xFFFF_FFF0L))
        // now low32 = 20, echoed = 0xFFFFFFF0: 36 ms across the wrap.
        assertEquals(36, RttMath.rttMs(0x1_0000_0014L, 0xFFFF_FFF0L))
    }

    @Test
    fun latePongFromBeforeWrapIsNotIgnored() {
        // A slow PONG may arrive after newer pings were sent; its own stamp still wins.
        assertEquals(9, RttMath.rttMs(0x2_0000_0005L, 0xFFFF_FFFCL))
    }
}
