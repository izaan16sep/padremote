package com.padremote.app.net

import com.padremote.app.Tunables
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** M7: the auto-reconnect backoff and stop rules (pure Kotlin, C-05). */
class ReconnectLogicTest {
    @Test
    fun backoff_starts_at_one_second_and_grows_to_five() {
        assertEquals(1000L, ReconnectLogic.delayMs(1))
        assertEquals(2000L, ReconnectLogic.delayMs(2))
        assertEquals(3000L, ReconnectLogic.delayMs(3))
        assertEquals(4000L, ReconnectLogic.delayMs(4))
        assertEquals(5000L, ReconnectLogic.delayMs(5))
    }

    @Test
    fun backoff_stays_at_the_cap() {
        assertEquals(Tunables.RECONNECT_MAX_MS, ReconnectLogic.delayMs(6))
        assertEquals(Tunables.RECONNECT_MAX_MS, ReconnectLogic.delayMs(60))
    }

    @Test
    fun nonsense_attempts_still_wait_one_second() {
        assertEquals(Tunables.RECONNECT_MIN_MS, ReconnectLogic.delayMs(0))
        assertEquals(Tunables.RECONNECT_MIN_MS, ReconnectLogic.delayMs(-4))
    }

    @Test
    fun the_last_ip_is_tried_before_discovery() {
        assertFalse(ReconnectLogic.useDiscovery(1))
        assertFalse(ReconnectLogic.useDiscovery(2))
        assertTrue(ReconnectLogic.useDiscovery(3))
        assertTrue(ReconnectLogic.useDiscovery(8))
    }

    @Test
    fun only_a_token_retries_and_only_until_the_user_or_the_pc_stops_it() {
        assertTrue(ReconnectLogic.shouldRetry(hasToken = true, userStopped = false, needsPairing = false))
        assertFalse(ReconnectLogic.shouldRetry(hasToken = false, userStopped = false, needsPairing = false))
        assertFalse(ReconnectLogic.shouldRetry(hasToken = true, userStopped = true, needsPairing = false))
        assertFalse(ReconnectLogic.shouldRetry(hasToken = true, userStopped = false, needsPairing = true))
    }
}
