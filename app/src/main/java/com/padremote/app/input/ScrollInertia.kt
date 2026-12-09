package com.padremote.app.input

import com.padremote.app.Tunables
import kotlin.math.hypot

/**
 * Fling decay for two-finger scrolling (Section 5.4, M4). Velocity is in scroll units per
 * sender tick. Each [step] hands out the velocity for this tick and multiplies it by
 * [friction]; it stops once the speed falls below [minUnits]. Any new touch calls [cancel],
 * so inertia never fights a finger.
 *
 * Pure Kotlin (no `android.*`) so the JVM unit tests can step it deterministically. The
 * UI thread calls [start]/[cancel]; only the sender thread calls [step]. A tiny synchronized
 * block per tick is cheaper than a lock-free protocol for two fields.
 */
class ScrollInertia(
    private val friction: Float = Tunables.INERTIA_FRICTION,
    private val minUnits: Float = Tunables.INERTIA_MIN_UNITS,
) {
    @Volatile
    private var vx = 0f

    @Volatile
    private var vy = 0f

    val active: Boolean
        get() = vx != 0f || vy != 0f

    @Synchronized
    fun start(vxUnits: Float, vyUnits: Float) {
        if (!vxUnits.isFinite() || !vyUnits.isFinite()) {
            cancel()
            return
        }
        if (hypot(vxUnits, vyUnits) < minUnits) {
            cancel()
            return
        }
        vx = vxUnits
        vy = vyUnits
    }

    @Synchronized
    fun cancel() {
        vx = 0f
        vy = 0f
    }

    /**
     * Writes this tick's velocity into [out] (x, y), then decays it. Returns true when
     * there was inertia to emit; false once it has stopped.
     */
    @Synchronized
    fun step(out: FloatArray): Boolean {
        if (vx == 0f && vy == 0f) return false
        out[0] = vx
        out[1] = vy
        vx *= friction
        vy *= friction
        if (hypot(vx, vy) < minUnits) {
            vx = 0f
            vy = 0f
        }
        return true
    }
}
