package com.padremote.app

/**
 * Values the sender thread publishes for the debug overlay (C-09, C-12): RTT last /
 * median / max, send Hz, last dx/dy, session id and whether the Wi-Fi lock is held.
 * Written from the sender thread or the lock, read by Compose.
 */
object DebugStats {
    @Volatile var rttLast: Int = -1
    @Volatile var rttMedian: Int = -1
    @Volatile var rttMax: Int = -1
    @Volatile var sendHz: Int = 0
    @Volatile var lastDx: Int = 0
    @Volatile var lastDy: Int = 0
    @Volatile var lastScrollX: Int = 0
    @Volatile var lastScrollY: Int = 0
    @Volatile var session: Int = 0
    @Volatile var wifiLockHeld: Boolean = false
}
