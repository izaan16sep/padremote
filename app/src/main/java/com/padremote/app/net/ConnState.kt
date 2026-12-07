package com.padremote.app.net

/** Connection state exposed to the UI (PLAN.md Section 9). */
sealed interface ConnState {
    data class Disconnected(val reason: String? = null) : ConnState

    data object Connecting : ConnState

    /** [rttMs] is null until the first UDP PONG arrives. */
    data class Connected(val pcName: String, val rttMs: Int?) : ConnState
}
