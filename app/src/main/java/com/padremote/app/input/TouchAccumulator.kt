package com.padremote.app.input

/**
 * Raw finger travel shared by the touch view (writes, UI thread) and the sender thread
 * (reads). A tiny synchronized block, no allocation per event (Section 5.1, rule 5).
 */
class TouchAccumulator {
    private var dx = 0f
    private var dy = 0f

    @Volatile
    private var liftPending = false

    /** True while a finger is on the pad. The sender never parks for long while this is set. */
    @Volatile
    var isDown = false
        private set

    /** Called by the view on finger-down, before it wakes the sender thread. */
    fun markDown() {
        isDown = true
    }

    @Synchronized
    fun add(dxPx: Float, dyPx: Float) {
        dx += dxPx
        dy += dyPx
    }

    @Synchronized
    fun takeAndZero(out: FloatArray) {
        out[0] = dx
        out[1] = dy
        dx = 0f
        dy = 0f
    }

    @Synchronized
    fun clear() {
        dx = 0f
        dy = 0f
    }

    /** Called by the view on lift so the sender can reset the curve and remainder (C-08). */
    fun markLift() {
        isDown = false
        liftPending = true
    }

    fun consumeLift(): Boolean {
        val value = liftPending
        liftPending = false
        return value
    }
}
