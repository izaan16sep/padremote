package com.padremote.app.net

/** Connection state exposed to the UI (PLAN.md Section 9, M7 adds Reconnecting). */
sealed interface ConnState {
    data class Disconnected(val reason: String? = null) : ConnState

    data object Connecting : ConnState

    /**
     * M7: a live session dropped and the app is retrying by itself. The value changes on
     * every failed attempt ([attempt] grows), which is what drives the next backoff step.
     */
    data class Reconnecting(val pcName: String, val attempt: Int) : ConnState

    /** [rttMs] is null until the first UDP PONG arrives. */
    data class Connected(val pcName: String, val rttMs: Int?) : ConnState
}
