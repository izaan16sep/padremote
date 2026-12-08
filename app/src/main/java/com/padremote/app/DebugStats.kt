package com.padremote.app

/**
 * Values the sender thread publishes for the debug overlay (C-09): RTT, send Hz,
 * last dx/dy and the session id. Written from the sender thread, read by Compose.
 */
object DebugStats {
    @Volatile var rttMs: Int = -1
    @Volatile var sendHz: Int = 0
    @Volatile var lastDx: Int = 0
    @Volatile var lastDy: Int = 0
    @Volatile var session: Int = 0
}
