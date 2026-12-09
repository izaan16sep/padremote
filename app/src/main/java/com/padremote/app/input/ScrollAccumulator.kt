package com.padremote.app.input

import com.padremote.app.Tunables
import kotlin.math.abs
import kotlin.math.roundToInt

/**
 * Two-finger scroll travel (Section 5.4, M4). The view adds dp deltas from the gesture
 * engine; the sender takes them once per tick and converts them to wheel units with the
 * scroll multiplier and natural-scroll sign.
 *
 * The integer step mirrors [PointerAccumulator]: the fractional error is carried to the
 * next tick, and the remainder is taken from the **clamped** integer so a clamped tick can
 * never wrap the wheel backwards. The remainder is in wheel units (1/120 notch), a Float.
 */
class ScrollAccumulator(
    private val maxAxis: Int = Tunables.MAX_SCROLL_UNITS,
    private val stallUnits: Float = Tunables.SCROLL_STALL_UNITS,
) {
    private var dx = 0f
    private var dy = 0f

    var remX = 0f
        private set
    var remY = 0f
        private set

    @Synchronized
    fun add(dxDp: Float, dyDp: Float) {
        dx += dxDp
        dy += dyDp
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

    /** Finger lift or a new gesture: nothing is carried across it. */
    fun reset() {
        remX = 0f
        remY = 0f
    }

    /** One tick above [stallUnits] is a stalled thread catching up, not a real scroll. */
    fun isStalled(ux: Float, uy: Float): Boolean {
        return abs(ux) > stallUnits || abs(uy) > stallUnits
    }

    /** Returns true and fills [out] with dx, dy when a non-zero SCROLL should be sent. */
    fun step(ux: Float, uy: Float, out: IntArray): Boolean {
        val fx = ux + remX
        val fy = uy + remY
        if (!fx.isFinite() || !fy.isFinite()) {
            reset()
            return false
        }
        val ix = fx.roundToInt().coerceIn(-maxAxis, maxAxis)
        val iy = fy.roundToInt().coerceIn(-maxAxis, maxAxis)
        remX = fx - ix
        remY = fy - iy
        if (ix == 0 && iy == 0) return false
        out[0] = ix
        out[1] = iy
        return true
    }
}
