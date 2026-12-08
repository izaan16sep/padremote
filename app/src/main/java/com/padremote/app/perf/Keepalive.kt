package com.padremote.app.perf

import com.padremote.app.Tunables

/**
 * Keepalive interval selection (C-13): foreground uses the tunable PING interval,
 * background or screen off uses BG_KEEPALIVE_MS so the radio stays awake.
 * Pure, so the JVM test can check both cases without a phone.
 */
object Keepalive {
    fun intervalMs(foreground: Boolean, foregroundMs: Long): Long =
        if (foreground) foregroundMs else Tunables.BG_KEEPALIVE_MS
}
