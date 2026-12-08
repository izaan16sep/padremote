package com.padremote.app.perf

import com.padremote.app.Tunables
import org.junit.Assert.assertEquals
import org.junit.Test

/** C-13: the PING interval slows down in the background but never stops. */
class KeepaliveTest {

    @Test
    fun foregroundUsesTheTunable() {
        assertEquals(50L, Keepalive.intervalMs(foreground = true, foregroundMs = 50L))
        assertEquals(20L, Keepalive.intervalMs(foreground = true, foregroundMs = 20L))
    }

    @Test
    fun backgroundUsesTheBackgroundTunable() {
        assertEquals(
            Tunables.BG_KEEPALIVE_MS,
            Keepalive.intervalMs(foreground = false, foregroundMs = 50L),
        )
        assertEquals(100L, Tunables.BG_KEEPALIVE_MS)
    }
}
