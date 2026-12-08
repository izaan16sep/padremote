package com.padremote.app.net

/**
 * Stateless RTT (C-12). The PING carries the low 32 bits of the phone clock and the
 * PONG echoes them (Section 4.1), so no "one ping outstanding" state is needed: each
 * PONG is matched to the stamp it carries, and several pings may be in flight.
 *
 * Pure JVM code (no android.* imports) so it is unit-tested on the JVM.
 */
object RttMath {
    private const val MASK_32 = 0xFFFFFFFFL

    /**
     * RTT in milliseconds for a PONG that echoed [echoedMs], read at [nowMs].
     * Wrap-safe: the subtraction is done in 32-bit clock space before widening.
     */
    fun rttMs(nowMs: Long, echoedMs: Long): Int {
        val delta = ((nowMs and MASK_32) - (echoedMs and MASK_32)) and MASK_32
        return if (delta > Int.MAX_VALUE.toLong()) Int.MAX_VALUE else delta.toInt()
    }
}
