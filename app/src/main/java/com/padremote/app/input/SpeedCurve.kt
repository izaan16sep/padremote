package com.padremote.app.input

import kotlin.math.hypot

/**
 * The pointer acceleration curve (Section 5.3). Pure maths on dp and milliseconds:
 * no Android imports, so it runs in a plain JVM unit test (C-05).
 */
object SpeedCurve {

    /** Finger speed for one tick, in dp per ms. */
    fun speed(dxDp: Float, dyDp: Float, dtMs: Float): Float {
        if (dtMs <= 0f) return 0f
        return hypot(dxDp, dyDp) / dtMs
    }

    /** vS = smooth * v + (1 - smooth) * previous. Smooths the estimate only, never the position. */
    fun smooth(previous: Float, v: Float, smooth: Float): Float {
        return smooth * v + (1f - smooth) * previous
    }

    /** Hermite smoothstep, clamped to 0..1. */
    fun smoothstep(edge0: Float, edge1: Float, x: Float): Float {
        if (edge1 <= edge0) return if (x <= edge0) 0f else 1f
        val t = ((x - edge0) / (edge1 - edge0)).coerceIn(0f, 1f)
        return t * t * (3f - 2f * t)
    }

    /** gain = speedBase * (1 + accelA * t). SPEED_BASE is only the user's preference (rule 14). */
    fun gain(speedBase: Float, accelA: Float, smoothedSpeed: Float, v0: Float, v1: Float): Float {
        return speedBase * (1f + accelA * smoothstep(v0, v1, smoothedSpeed))
    }
}
