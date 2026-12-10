package com.padremote.app.net

import com.padremote.app.Tunables

/**
 * M7 auto-reconnect decisions. Pure Kotlin with no `android.*` imports, so it is
 * unit-tested on the JVM (C-05).
 *
 * Backoff: the first retry waits [Tunables.RECONNECT_MIN_MS] (about 1 s) and every
 * further failure adds a second, capped at [Tunables.RECONNECT_MAX_MS] (5 s). After
 * [Tunables.RECONNECT_DISCOVERY_AFTER] attempts the last known IP has had its chance,
 * so NSD discovery is tried as well.
 */
object ReconnectLogic {
    /** Delay before retry number [attempt] (1 = the first retry after a drop). */
    fun delayMs(attempt: Int): Long {
        val safe = attempt.coerceAtLeast(1)
        val grown = Tunables.RECONNECT_MIN_MS + (safe - 1) * Tunables.RECONNECT_STEP_MS
        return grown.coerceAtMost(Tunables.RECONNECT_MAX_MS)
    }

    fun useDiscovery(attempt: Int): Boolean = attempt >= Tunables.RECONNECT_DISCOVERY_AFTER

    /**
     * Only a paired token can reconnect by itself. A user who tapped Disconnect, or a
     * server that rejected the token (needs pairing), stops the loop.
     */
    fun shouldRetry(hasToken: Boolean, userStopped: Boolean, needsPairing: Boolean): Boolean =
        hasToken && !userStopped && !needsPairing
}
