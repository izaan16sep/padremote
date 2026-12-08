package com.padremote.app.input

import com.padremote.app.Tunables
import kotlin.math.abs
import kotlin.math.roundToInt

/**
 * Turns a dp delta into integer logical pixels with an error-feedback remainder (C-08,
 * Appendix A). Drift-free: the sent total stays within half a pixel per axis of the
 * intended total while moving, because the discarded error is carried to the next tick.
 *
 * Order of operations: delta * gain * PC_PX_PER_DP + remainder, round, keep the new
 * remainder. The remainder is a Float in logical pixels and is taken from the
 * **clamped** integer, so a clamped tick can never wrap the cursor backwards.
 */
class PointerAccumulator(
    private val pxPerDp: Float = Tunables.PC_PX_PER_DP,
    private val maxAxis: Int = Tunables.MAX_AXIS_PX,
    private val stallPx: Float = Tunables.STALL_PX,
) {
    var remX: Float = 0f
        private set
    var remY: Float = 0f
        private set

    /** Finger lift or a new pointer: nothing is carried across it. */
    fun reset() {
        remX = 0f
        remY = 0f
    }

    /**
     * One accumulated tick above [stallPx] is a stalled thread catching up, not a real
     * drag (C-08). The caller must drop it and reset the remainders.
     */
    fun isStalled(rawDxPx: Float, rawDyPx: Float): Boolean {
        return abs(rawDxPx) > stallPx || abs(rawDyPx) > stallPx
    }

    /** Returns true and fills [out] with dx, dy when a non-zero MOVE should be sent. */
    fun step(dxDp: Float, dyDp: Float, gain: Float, out: IntArray): Boolean {
        val fx = dxDp * gain * pxPerDp + remX
        val fy = dyDp * gain * pxPerDp + remY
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
